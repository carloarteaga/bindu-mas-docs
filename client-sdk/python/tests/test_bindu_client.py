"""Comprehensive unit and real-TLS integration test suite for Python BinduClient SDK."""

from __future__ import annotations

import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import select
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest

SDK_ROOT = Path(__file__).resolve().parent.parent
if str(SDK_ROOT) not in sys.path:
    sys.path.insert(0, str(SDK_ROOT))

from bindu_client import (  # noqa: E402
    AsyncBinduClient,
    BinduClient,
    BinduProtocolError,
    BinduTimeoutError,
    topic_matches,
    validate_subscribe_topic,
)
from bindu_client.mqtt_wire import (  # noqa: E402
    PacketStreamParser,
    PacketType,
    build_packet,
    encode_connect,
    encode_disconnect,
    encode_pingreq,
    encode_puback,
    encode_publish,
    encode_remaining_length,
    encode_subscribe,
    encode_unsubscribe,
    encode_utf8_string,
)


def generate_test_certs(directory: Path, *, with_client_cert: bool = False) -> dict[str, Path]:
    """Generates ephemeral CA + localhost/127.0.0.1 server certs (and optional client cert)."""
    ca_key = directory / "ca.key"
    ca_crt = directory / "ca.crt"
    srv_key = directory / "srv.key"
    srv_csr = directory / "srv.csr"
    srv_crt = directory / "srv.crt"
    ext_cfg = directory / "ext.cnf"

    ext_cfg.write_text("subjectAltName=IP:127.0.0.1,DNS:localhost\n", encoding="utf-8")

    def run_openssl(args: list[str]) -> None:
        subprocess.run(
            ["openssl", *args],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    run_openssl(["genrsa", "-out", str(ca_key), "2048"])
    run_openssl(
        [
            "req",
            "-x509",
            "-new",
            "-nodes",
            "-key",
            str(ca_key),
            "-sha256",
            "-days",
            "1",
            "-subj",
            "/CN=BinduTestCA",
            "-out",
            str(ca_crt),
        ]
    )
    run_openssl(["genrsa", "-out", str(srv_key), "2048"])
    run_openssl(["req", "-new", "-key", str(srv_key), "-subj", "/CN=localhost", "-out", str(srv_csr)])
    run_openssl(
        [
            "x509",
            "-req",
            "-in",
            str(srv_csr),
            "-CA",
            str(ca_crt),
            "-CAkey",
            str(ca_key),
            "-CAcreateserial",
            "-out",
            str(srv_crt),
            "-days",
            "1",
            "-sha256",
            "-extfile",
            str(ext_cfg),
        ]
    )

    result: dict[str, Path] = {
        "ca_crt": ca_crt,
        "srv_key": srv_key,
        "srv_crt": srv_crt,
    }

    if with_client_cert:
        cli_key = directory / "cli.key"
        cli_csr = directory / "cli.csr"
        cli_crt = directory / "cli.crt"
        run_openssl(["genrsa", "-out", str(cli_key), "2048"])
        run_openssl(["req", "-new", "-key", str(cli_key), "-subj", "/CN=leaf-client", "-out", str(cli_csr)])
        run_openssl(
            [
                "x509",
                "-req",
                "-in",
                str(cli_csr),
                "-CA",
                str(ca_crt),
                "-CAkey",
                str(ca_key),
                "-CAcreateserial",
                "-out",
                str(cli_crt),
                "-days",
                "1",
                "-sha256",
            ]
        )
        result["cli_key"] = cli_key
        result["cli_crt"] = cli_crt

    return result


class MockTLSBroker:
    """In-process TLS MQTT 3.1.1 mock broker for integration testing."""

    def __init__(
        self,
        certs: dict[str, Path],
        *,
        expected_user: str = "web-trybindu",
        expected_pass: str = "secret-pass",
        reject_sub_topics: set[str] | None = None,
        suppress_puback: bool = False,
        require_client_cert: bool = False,
        on_publish=None,
    ) -> None:
        self.certs = certs
        self.expected_user = expected_user
        self.expected_pass = expected_pass
        self.reject_sub_topics = reject_sub_topics or set()
        self.suppress_puback = suppress_puback
        self.require_client_cert = require_client_cert
        self.on_publish = on_publish

        self.lock = threading.Lock()
        self.sockets: set[ssl.SSLSocket] = set()
        self.sock_locks: dict[ssl.SSLSocket, threading.Lock] = {}
        self.published: list[dict] = []
        self.subscriptions: list[str] = []
        self.unsubscriptions: list[str] = []
        self.inbound_pubacks: list[int] = []
        self.pings = 0
        self.disconnect_packets = 0
        self.client_certs_seen: list[dict | None] = []

        self._stop = threading.Event()
        self._listen_sock: socket.socket | None = None
        self._accept_thread: threading.Thread | None = None
        self.port = 0

        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile=str(certs["srv_crt"]), keyfile=str(certs["srv_key"]))
        if require_client_cert:
            ctx.load_verify_locations(cafile=str(certs["ca_crt"]))
            ctx.verify_mode = ssl.CERT_REQUIRED
        self._ssl_ctx = ctx

    def start(self) -> int:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", 0))
        srv.listen(32)
        srv.settimeout(0.2)
        self._listen_sock = srv
        self.port = srv.getsockname()[1]
        self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._accept_thread.start()
        return self.port

    def _accept_loop(self) -> None:
        assert self._listen_sock is not None
        while not self._stop.is_set():
            try:
                raw, _ = self._listen_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            threading.Thread(target=self._handle_conn, args=(raw,), daemon=True).start()

    def _handle_conn(self, raw: socket.socket) -> None:
        try:
            tls_sock = self._ssl_ctx.wrap_socket(raw, server_side=True)
        except Exception:
            try:
                raw.close()
            except OSError:
                pass
            return

        sock_lock = threading.Lock()
        tls_sock.setblocking(False)
        with self.lock:
            self.sockets.add(tls_sock)
            self.sock_locks[tls_sock] = sock_lock
            if self.require_client_cert:
                self.client_certs_seen.append(tls_sock.getpeercert())

        buf = bytearray()
        try:
            while not self._stop.is_set():
                if tls_sock.pending() == 0:
                    try:
                        readable, _, _ = select.select([tls_sock], [], [], 0.02)
                    except OSError:
                        break
                    if not readable:
                        continue

                chunks: list[bytes] = []
                eof = False
                with sock_lock:
                    while True:
                        try:
                            chunk = tls_sock.recv(65536)
                        except (ssl.SSLWantReadError, BlockingIOError):
                            break
                        except OSError:
                            eof = True
                            break
                        if not chunk:
                            eof = True
                            break
                        chunks.append(chunk)
                if chunks:
                    buf.extend(b"".join(chunks))
                    while len(buf) >= 2:
                        mult = 1
                        rem = 0
                        idx = 1
                        done = False
                        while idx < len(buf):
                            b = buf[idx]
                            idx += 1
                            rem += (b & 127) * mult
                            if (b & 128) == 0:
                                done = True
                                break
                            mult *= 128
                        if not done or len(buf) < idx + rem:
                            break
                        header = buf[0]
                        ptype = (header >> 4) & 0x0F
                        flags = header & 0x0F
                        body = bytes(buf[idx : idx + rem])
                        del buf[: idx + rem]
                        self._handle_packet(tls_sock, ptype, flags, body)
                if eof:
                    break
        finally:
            with self.lock:
                self.sockets.discard(tls_sock)
                self.sock_locks.pop(tls_sock, None)
            try:
                tls_sock.close()
            except OSError:
                pass

    def _safe_send(self, sock: ssl.SSLSocket, data: bytes) -> None:
        with self.lock:
            sock_lock = self.sock_locks.get(sock)
        if sock_lock is None:
            return
        with sock_lock:
            mv = memoryview(data)
            sent_total = 0
            while sent_total < len(mv):
                try:
                    n = sock.send(mv[sent_total:])
                    if n <= 0:
                        break
                    sent_total += n
                except (ssl.SSLWantWriteError, ssl.SSLWantReadError, BlockingIOError):
                    time.sleep(0.001)
                except OSError:
                    break

    def _handle_packet(self, sock: ssl.SSLSocket, ptype: int, flags: int, body: bytes) -> None:
        if ptype == PacketType.CONNECT:
            proto_len = struct.unpack("!H", body[:2])[0]
            off = 2 + proto_len + 1
            conn_flags = body[off]
            off += 3  # flags + keepalive
            cid_len = struct.unpack("!H", body[off : off + 2])[0]
            off += 2 + cid_len
            user = ""
            password = ""
            if conn_flags & 0x80:
                ulen = struct.unpack("!H", body[off : off + 2])[0]
                off += 2
                user = body[off : off + ulen].decode("utf-8")
                off += ulen
            if conn_flags & 0x40:
                plen = struct.unpack("!H", body[off : off + 2])[0]
                off += 2
                password = body[off : off + plen].decode("utf-8")
            rc = 0 if (user == self.expected_user and password == self.expected_pass) else 4
            self._safe_send(sock, bytes([PacketType.CONNACK << 4, 2, 0, rc]))
            return

        if ptype == PacketType.PUBLISH:
            qos = (flags >> 1) & 0x03
            tlen = struct.unpack("!H", body[:2])[0]
            off = 2
            topic = body[off : off + tlen].decode("utf-8")
            off += tlen
            pid = 0
            if qos > 0:
                pid = struct.unpack("!H", body[off : off + 2])[0]
                off += 2
            payload_str = body[off:].decode("utf-8")
            if qos == 1 and not self.suppress_puback:
                self._safe_send(sock, encode_puback(pid))
            env = json.loads(payload_str)
            with self.lock:
                self.published.append({"topic": topic, "envelope": env, "qos": qos})
            if self.on_publish:
                self.on_publish(topic, env, sock)
            return

        if ptype == PacketType.PUBACK:
            pid = struct.unpack("!H", body[:2])[0]
            with self.lock:
                self.inbound_pubacks.append(pid)
            return

        if ptype == PacketType.SUBSCRIBE:
            pid = struct.unpack("!H", body[:2])[0]
            off = 2
            granted = []
            while off < len(body):
                tlen = struct.unpack("!H", body[off : off + 2])[0]
                off += 2
                topic = body[off : off + tlen].decode("utf-8")
                off += tlen
                req_qos = body[off]
                off += 1
                with self.lock:
                    self.subscriptions.append(topic)
                granted.append(0x80 if topic in self.reject_sub_topics else req_qos)
            pkt = bytes([PacketType.SUBACK << 4, 2 + len(granted)]) + struct.pack("!H", pid) + bytes(granted)
            self._safe_send(sock, pkt)
            return

        if ptype == PacketType.UNSUBSCRIBE:
            pid = struct.unpack("!H", body[:2])[0]
            off = 2
            while off < len(body):
                tlen = struct.unpack("!H", body[off : off + 2])[0]
                off += 2
                topic = body[off : off + tlen].decode("utf-8")
                off += tlen
                with self.lock:
                    self.unsubscriptions.append(topic)
            self._safe_send(sock, bytes([PacketType.UNSUBACK << 4, 2]) + struct.pack("!H", pid))
            return

        if ptype == PacketType.PINGREQ:
            with self.lock:
                self.pings += 1
            self._safe_send(sock, bytes([PacketType.PINGRESP << 4, 0]))
            return

        if ptype == PacketType.DISCONNECT:
            with self.lock:
                self.disconnect_packets += 1

    def send_to_clients(self, topic: str, payload_obj: dict | str, qos: int = 1, packet_id: int = 42) -> None:
        raw_payload = payload_obj if isinstance(payload_obj, str) else json.dumps(payload_obj)
        pkt = encode_publish(topic=topic, payload=raw_payload, qos=qos, packet_id=packet_id)
        with self.lock:
            socks = list(self.sockets)
        for sock in socks:
            self._safe_send(sock, pkt)

    def drop_all_clients(self) -> None:
        with self.lock:
            socks = list(self.sockets)
        for sock in socks:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass

    def stop(self) -> None:
        self._stop.set()
        self.drop_all_clients()
        if self._listen_sock is not None:
            try:
                self._listen_sock.close()
            except OSError:
                pass
        if self._accept_thread is not None:
            self._accept_thread.join(timeout=2.0)


class TestMqttWire(unittest.TestCase):
    def test_multibyte_remaining_length_and_fragmented_chunks(self) -> None:
        big_payload = "x" * 500
        pkt1 = encode_publish(topic="bindu/in", payload=big_payload, qos=1, packet_id=7)
        pkt2 = encode_pingreq()
        pkt3 = encode_disconnect()
        combined = pkt1 + pkt2 + pkt3

        parser = PacketStreamParser()
        decoded = []
        for i in range(0, len(combined), 3):
            decoded.extend(parser.push(combined[i : i + 3]))

        self.assertEqual(len(decoded), 3)
        self.assertEqual(decoded[0]["type"], PacketType.PUBLISH)
        self.assertEqual(decoded[0]["topic"], "bindu/in")
        self.assertEqual(decoded[0]["packet_id"], 7)
        self.assertEqual(decoded[0]["payload"].decode("utf-8"), big_payload)
        self.assertEqual(decoded[1]["type"], PacketType.PINGREQ)
        self.assertEqual(decoded[2]["type"], PacketType.DISCONNECT)

    def test_encode_all_control_packets_and_decode_responses(self) -> None:
        conn = encode_connect(client_id="cid-1", username="u", password="p", keep_alive=15, clean_session=True)
        self.assertEqual((conn[0] >> 4) & 0x0F, PacketType.CONNECT)

        conn_anon = encode_connect(client_id="cid-2", username="", password="", clean_session=False)
        self.assertEqual((conn_anon[0] >> 4) & 0x0F, PacketType.CONNECT)

        sub = encode_subscribe(12, ["a/b/c", ("d/e/f", 0), {"topic": "g/+/i", "qos": 1}])
        self.assertEqual((sub[0] >> 4) & 0x0F, PacketType.SUBSCRIBE)

        unsub = encode_unsubscribe(13, ["a/b/c", "d/e/f"])
        self.assertEqual((unsub[0] >> 4) & 0x0F, PacketType.UNSUBSCRIBE)

        pub0 = encode_publish(topic="bindu/in", payload=b"{}", qos=0, dup=True, retain=True)
        parser = PacketStreamParser()
        parsed = parser.push(pub0)
        self.assertEqual(parsed[0]["qos"], 0)
        self.assertTrue(parsed[0]["dup"])
        self.assertTrue(parsed[0]["retain"])

        # Decode CONNACK, SUBACK, PUBACK, UNSUBACK, PINGRESP
        stream = (
            build_packet(PacketType.CONNACK, 0, bytes([1, 0]))
            + build_packet(PacketType.SUBACK, 0, struct.pack("!H", 12) + bytes([1, 0, 0x80]))
            + encode_puback(44)
            + build_packet(PacketType.UNSUBACK, 0, struct.pack("!H", 13))
            + bytes([PacketType.PINGRESP << 4, 0])
        )
        pkts = parser.push(stream)
        self.assertEqual(len(pkts), 5)
        self.assertTrue(pkts[0]["session_present"])
        self.assertEqual(pkts[1]["granted"], [1, 0, 0x80])
        self.assertEqual(pkts[2]["packet_id"], 44)
        self.assertEqual(pkts[3]["packet_id"], 13)
        self.assertEqual(pkts[4]["type"], PacketType.PINGRESP)

    def test_wire_validation_and_malformed_packets(self) -> None:
        with self.assertRaises(ValueError):
            encode_remaining_length(-1)
        with self.assertRaises(ValueError):
            encode_remaining_length(268_435_456)
        with self.assertRaises(ValueError):
            encode_utf8_string("a" * 65536)
        with self.assertRaises(ValueError):
            encode_publish(topic="t", payload="p", qos=2)

        # Malformed remaining length (5 continuation bytes)
        with self.assertRaises(ValueError):
            PacketStreamParser().push(bytes([PacketType.PUBLISH << 4, 0x80, 0x80, 0x80, 0x80, 0x01]))

        # Malformed CONNACK / SUBACK / PUBACK / PUBLISH
        for bad in (
            build_packet(PacketType.CONNACK, 0, b"\x00"),
            build_packet(PacketType.SUBACK, 0, b"\x00\x01"),
            build_packet(PacketType.PUBACK, 0, b"\x00"),
            build_packet(PacketType.PUBLISH, 0x02, b"\x00\x05ab"),
        ):
            with self.assertRaises(ValueError):
                PacketStreamParser().push(bad)


class TestTopicsAndEnvelopes(unittest.TestCase):
    def test_validate_subscribe_topic_and_topic_matches(self) -> None:
        self.assertEqual(validate_subscribe_topic("WebCaseReply/+/+"), ["WebCaseReply", "+", "+"])
        self.assertEqual(
            validate_subscribe_topic("WebCaseReply/defaultGroup/web-encaje-ia"),
            ["WebCaseReply", "defaultGroup", "web-encaje-ia"],
        )

        for bad in (
            "WebCaseReply/#",
            "WebCaseReply/defaultGroup",
            "WebCaseReply/a/b/c",
            "/defaultGroup/prod",
            "WebCaseReply//prod",
            "",
            "   ",
            None,
        ):
            with self.assertRaises(BinduProtocolError) as ctx:
                validate_subscribe_topic(bad)  # type: ignore[arg-type]
            self.assertEqual(ctx.exception.code, "WRONG_SUB_TOPIC")

        self.assertTrue(topic_matches("WebCaseReply/+/+", "WebCaseReply/defaultGroup/web-encaje-ia"))
        self.assertTrue(topic_matches("WebCaseReply/defaultGroup/+", "WebCaseReply/defaultGroup/p1"))
        self.assertFalse(topic_matches("WebCaseReply/defaultGroup/+", "WebCaseReply/other/web-encaje-ia"))
        self.assertFalse(topic_matches("WebCaseReply/+/+", "WebCaseReply/defaultGroup"))

    def test_build_envelope_fields_and_location(self) -> None:
        client = BinduClient(producer="py-bff-1", group="ops")
        env = client.build_envelope(
            "WebCase",
            {"text": "hello"},
            correlation_id="corr-1",
            causation_id="cause-1",
            location={"lat": 19.4326, "lon": -99.1332},
        )
        self.assertEqual(env["$type"], "WebCase")
        self.assertEqual(env["$producer"], "py-bff-1")
        self.assertEqual(env["$group"], "ops")
        self.assertTrue(env["$when"].endswith("Z"))
        self.assertEqual(env["$correlation_id"], "corr-1")
        self.assertEqual(env["$causation_id"], "cause-1")
        self.assertEqual(env["$where"], {"lat": 19.4326, "lon": -99.1332, "alt": 0})
        self.assertEqual(env["fields"], {"text": "hello"})

        # Explicit $where takes precedence over location; boolean lat/lon ignored
        env2 = client.build_envelope("Ping", where={"lat": 1.0, "lon": 2.0, "alt": 3.0})
        self.assertEqual(env2["$where"], {"lat": 1.0, "lon": 2.0, "alt": 3.0})

        env3 = client.build_envelope("Ping", location={"lat": True, "lon": -99.0})
        self.assertNotIn("$where", env3)

        with self.assertRaises(BinduProtocolError):
            client.build_envelope("")


class TestBinduClientIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir_obj = tempfile.TemporaryDirectory(prefix="bindu-py-sdk-")
        self.tmpdir = Path(self.tmpdir_obj.name)
        self.certs = generate_test_certs(self.tmpdir, with_client_cert=True)

    def tearDown(self) -> None:
        self.tmpdir_obj.cleanup()

    def test_tls_verification_auth_and_mtls(self) -> None:
        with tempfile.TemporaryDirectory(prefix="bindu-wrong-ca-") as wrong_dir:
            wrong_certs = generate_test_certs(Path(wrong_dir))
            broker = MockTLSBroker(self.certs)
            port = broker.start()
            try:
                # Untrusted CA fails TLS handshake
                bad_client = BinduClient(
                    host="127.0.0.1",
                    port=port,
                    ca_cert=wrong_certs["ca_crt"].read_bytes(),
                    username="web-trybindu",
                    password="secret-pass",
                    auto_reconnect=False,
                )
                with self.assertRaises(ssl.SSLError):
                    bad_client.connect()

                # Wrong credentials fail CONNACK
                bad_auth = BinduClient(
                    host="127.0.0.1",
                    port=port,
                    ca_cert=self.certs["ca_crt"],
                    username="web-trybindu",
                    password="wrong-password",
                    auto_reconnect=False,
                )
                with self.assertRaises(BinduProtocolError) as ctx:
                    bad_auth.connect()
                self.assertEqual(ctx.exception.code, "CONNACK_4")

                # PEM string, Path, ca_cert_path, and context manager all work
                events: list[str] = []
                with BinduClient(
                    host="127.0.0.1",
                    port=port,
                    ca_cert=self.certs["ca_crt"].read_text(encoding="utf-8"),
                    username="web-trybindu",
                    password="secret-pass",
                    auto_reconnect=False,
                ) as client:
                    client.on("connected", lambda: events.append("connected"))
                    self.assertTrue(client.is_connected)
                    # Idempotent second connect()
                    client.connect()
                self.assertFalse(client.is_connected)
                self.assertGreaterEqual(broker.disconnect_packets, 1)

                # Reconnect same instance manually after disconnect()
                client.connect()
                self.assertTrue(client.is_connected)
                self.assertEqual(events, ["connected"])
                client.disconnect()
            finally:
                broker.stop()

        # mTLS client certificate test
        mtls_broker = MockTLSBroker(self.certs, require_client_cert=True)
        mtls_port = mtls_broker.start()
        try:
            mtls_client = BinduClient(
                host="127.0.0.1",
                port=mtls_port,
                ca_cert_path=str(self.certs["ca_crt"]),
                client_cert=self.certs["cli_crt"].read_bytes(),
                client_key=self.certs["cli_key"].read_bytes(),
                username="web-trybindu",
                password="secret-pass",
                auto_reconnect=False,
            )
            mtls_client.connect()
            self.assertTrue(mtls_client.is_connected)
            self.assertEqual(len(mtls_broker.client_certs_seen), 1)
            self.assertIsNotNone(mtls_broker.client_certs_seen[0])
            mtls_client.disconnect()
        finally:
            mtls_broker.stop()

    def test_publish_qos1_qos0_and_errors(self) -> None:
        broker = MockTLSBroker(self.certs)
        port = broker.start()
        try:
            client = BinduClient(
                host="127.0.0.1",
                port=port,
                ca_cert=self.certs["ca_crt"],
                username="web-trybindu",
                password="secret-pass",
                producer="web-bff-01",
                group="web",
                auto_reconnect=False,
            )
            with self.assertRaises(BinduProtocolError) as ctx:
                client.publish_event("WebCase", {"text": "offline"})
            self.assertEqual(ctx.exception.code, "NOT_CONNECTED")

            client.connect()
            try:
                res = client.publish_event(
                    "WebCase",
                    {"text": "Cold room alert"},
                    correlation_id="case-99",
                    location={"lat": 40.4168, "lon": -3.7038, "alt": 650},
                )
                res_qos0 = client.publish_event("WebCase", {"text": "fire and forget"}, qos=0)
                self.assertIn("id", res_qos0)

                deadline = time.monotonic() + 2.0
                while len(broker.published) < 2 and time.monotonic() < deadline:
                    time.sleep(0.01)

                self.assertEqual(len(broker.published), 2)
                self.assertEqual(broker.published[0]["topic"], "bindu/in")
                self.assertEqual(broker.published[0]["qos"], 1)
                env = broker.published[0]["envelope"]
                self.assertEqual(env["$id"], res["id"])
                self.assertEqual(env["$type"], "WebCase")
                self.assertEqual(env["$producer"], "web-bff-01")
                self.assertEqual(env["$group"], "web")
                self.assertEqual(env["$correlation_id"], "case-99")
                self.assertEqual(env["$where"], {"lat": 40.4168, "lon": -3.7038, "alt": 650})
                self.assertEqual(env["fields"], {"text": "Cold room alert"})
                self.assertEqual(broker.published[1]["qos"], 0)
            finally:
                client.disconnect()
        finally:
            broker.stop()

        # PUBACK timeout cleans up _pending_pubacks
        silent_broker = MockTLSBroker(self.certs, suppress_puback=True)
        silent_port = silent_broker.start()
        try:
            client = BinduClient(
                host="127.0.0.1",
                port=silent_port,
                ca_cert=self.certs["ca_crt"],
                username="web-trybindu",
                password="secret-pass",
                auto_reconnect=False,
            )
            client.connect()
            try:
                with self.assertRaises(BinduTimeoutError):
                    client.publish_event("WebCase", {"text": "slow"}, ack_timeout=0.1)
                self.assertEqual(len(client._pending_pubacks), 0)
            finally:
                client.disconnect()
        finally:
            silent_broker.stop()

    def test_subscribe_unsubscribe_acl_invalid_json_and_reentrant_publish(self) -> None:
        broker = MockTLSBroker(self.certs, reject_sub_topics={"ForbiddenType/+/+"})
        port = broker.start()
        try:
            client = BinduClient(
                host="127.0.0.1",
                port=port,
                ca_cert=self.certs["ca_crt"],
                username="web-trybindu",
                password="secret-pass",
                auto_reconnect=False,
            )
            errors: list[Exception] = []
            client.on("error", lambda err: errors.append(err))
            client.connect()
            try:
                # ACL rejection cleans up _subscriptions
                with self.assertRaises(BinduProtocolError) as ctx:
                    client.subscribe("ForbiddenType/+/+", lambda _e, _t: None)
                self.assertEqual(ctx.exception.code, "ACL_DENIED")
                self.assertNotIn("ForbiddenType/+/+", client._subscriptions)

                got_a: list[dict] = []
                got_b: list[dict] = []
                done_reentrant = threading.Event()

                def handler_a(env: dict, topic: str) -> None:
                    got_a.append({"env": env, "topic": topic})
                    # Re-entrant publish inside callback must NOT deadlock reader thread
                    if env.get("fields", {}).get("trigger_reply"):
                        client.publish_event("AckEvent", {"seen": env["$id"]})
                        done_reentrant.set()

                def handler_b(env: dict, _topic: str) -> None:
                    got_b.append(env)

                unsub_a = client.subscribe("WebCaseReply/+/+", handler_a)
                client.subscribe("WebCaseReply/+/+", handler_b)
                # Only one broker SUBSCRIBE sent for shared topic
                self.assertEqual(broker.subscriptions.count("WebCaseReply/+/+"), 1)

                # Invalid JSON emits error without killing reader loop
                broker.send_to_clients("WebCaseReply/defaultGroup/ai", "{not-json", qos=1, packet_id=101)
                # Valid QoS 1 message triggers inbound PUBACK + both handlers + reentrant publish
                broker.send_to_clients(
                    "WebCaseReply/defaultGroup/ai",
                    {"$id": "m1", "$type": "WebCaseReply", "fields": {"trigger_reply": True}},
                    qos=1,
                    packet_id=102,
                )

                self.assertTrue(done_reentrant.wait(timeout=3.0))
                self.assertEqual(len(got_a), 1)
                self.assertEqual(len(got_b), 1)
                self.assertIn(101, broker.inbound_pubacks)
                self.assertIn(102, broker.inbound_pubacks)
                self.assertTrue(any(isinstance(e, BinduProtocolError) and e.code == "INVALID_JSON" for e in errors))
                self.assertTrue(any(p["envelope"]["$type"] == "AckEvent" for p in broker.published))

                # Unsubscribe handler_a -> broker UNSUBSCRIBE not sent until handler_b also removed
                unsub_a()
                self.assertEqual(len(broker.unsubscriptions), 0)
                client.unsubscribe("WebCaseReply/+/+")
                self.assertEqual(broker.unsubscriptions, ["WebCaseReply/+/+"])
            finally:
                client.disconnect()
        finally:
            broker.stop()

    def test_keepalive_sends_pingreq(self) -> None:
        broker = MockTLSBroker(self.certs)
        port = broker.start()
        try:
            client = BinduClient(
                host="127.0.0.1",
                port=port,
                ca_cert=self.certs["ca_crt"],
                username="web-trybindu",
                password="secret-pass",
                keep_alive_sec=1,
                auto_reconnect=False,
            )
            client.connect()
            try:
                deadline = time.monotonic() + 2.5
                while broker.pings < 2 and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertGreaterEqual(broker.pings, 2)
            finally:
                client.disconnect()
        finally:
            broker.stop()

    def test_request_reply_isolates_12_concurrent_visitors_out_of_order(self) -> None:
        pending_lock = threading.Lock()
        pending_requests: list[dict] = []

        def on_pub(_topic: str, env: dict, _sock: ssl.SSLSocket) -> None:
            with pending_lock:
                pending_requests.append(env)
                if len(pending_requests) == 12:
                    for i in range(len(pending_requests) - 1, -1, -1):
                        req = pending_requests[i]
                        broker.send_to_clients(
                            "WebCaseReply/defaultGroup/web-encaje-ia",
                            {
                                "$id": f"reply-{i}",
                                "$type": "WebCaseReply",
                                "$producer": "web-encaje-ia",
                                "$group": "defaultGroup",
                                "$when": "2026-12-17T12:00:00Z",
                                "$correlation_id": req["$correlation_id"],
                                "fields": {
                                    "case_id": req["fields"]["case_id"],
                                    "answer_for": req["fields"]["visitor"],
                                },
                            },
                            packet_id=200 + i,
                        )

        broker = MockTLSBroker(self.certs, on_publish=on_pub)
        port = broker.start()
        try:
            client = BinduClient(
                host="127.0.0.1",
                port=port,
                ca_cert=self.certs["ca_crt"],
                username="web-trybindu",
                password="secret-pass",
                auto_reconnect=False,
            )
            client.connect()
            try:
                with ThreadPoolExecutor(max_workers=12) as pool:
                    futures = [
                        (
                            f"visitor-{i}",
                            pool.submit(
                                client.request_reply,
                                "WebCase",
                                {"visitor": f"visitor-{i}"},
                                "WebCaseReply",
                                correlation_field="case_id",
                                timeout=5.0,
                            ),
                        )
                        for i in range(12)
                    ]
                    for expected_visitor, fut in futures:
                        reply = fut.result(timeout=5.0)
                        self.assertEqual(reply["fields"]["answer_for"], expected_visitor)

                # Only ONE shared SUBSCRIBE for WebCaseReply/+/+ across all 12 concurrent visitors
                self.assertEqual(broker.subscriptions.count("WebCaseReply/+/+"), 1)
                self.assertEqual(len(client._correlation_waiters), 0)
            finally:
                client.disconnect()
        finally:
            broker.stop()

    def test_request_reply_timeout_cancel_custom_match_and_disconnect(self) -> None:
        broker = MockTLSBroker(
            self.certs,
            reject_sub_topics={"ForbiddenReply/+/+"},
            on_publish=lambda _t, env, _s: (
                broker.send_to_clients(
                    "CustomReply/ops/agent-1",
                    {
                        "$id": "r-custom",
                        "$type": "CustomReply",
                        "fields": {"ticket": env["fields"].get("ticket")},
                    },
                )
                if env["$type"] == "CustomReq"
                else None
            ),
        )
        port = broker.start()
        try:
            client = BinduClient(
                host="127.0.0.1",
                port=port,
                ca_cert=self.certs["ca_crt"],
                username="web-trybindu",
                password="secret-pass",
                auto_reconnect=False,
            )
            client.connect()
            try:
                # Timeout cleans up waiter
                with self.assertRaises(BinduTimeoutError):
                    client.request_reply("WebCase", {"text": "no reply"}, "WebCaseReply", timeout=0.08)
                self.assertEqual(len(client._correlation_waiters), 0)

                # ACL denied on reply topic
                with self.assertRaises(BinduProtocolError) as ctx:
                    client.request_reply("WebCase", {"text": "x"}, "ForbiddenReply", timeout=1.0)
                self.assertEqual(ctx.exception.code, "ACL_DENIED")

                # Custom match predicate + custom reply_topic
                reply = client.request_reply(
                    "CustomReq",
                    {"ticket": "T-77"},
                    "CustomReply",
                    reply_topic="CustomReply/ops/+",
                    match=lambda env, topic: topic.endswith("/agent-1")
                    and env.get("fields", {}).get("ticket") == "T-77",
                    timeout=2.0,
                )
                self.assertEqual(reply["fields"]["ticket"], "T-77")

                # Pre-set cancel_event aborts immediately
                pre_cancel = threading.Event()
                pre_cancel.set()
                with self.assertRaises(BinduProtocolError) as abort_ctx:
                    client.request_reply("WebCase", {}, "WebCaseReply", cancel_event=pre_cancel)
                self.assertEqual(abort_ctx.exception.code, "ABORTED")

                # Mid-flight cancel_event aborts cleanly
                mid_cancel = threading.Event()
                threading.Timer(0.06, mid_cancel.set).start()
                with self.assertRaises(BinduProtocolError) as mid_ctx:
                    client.request_reply("WebCase", {}, "WebCaseReply", timeout=5.0, cancel_event=mid_cancel)
                self.assertEqual(mid_ctx.exception.code, "ABORTED")
                self.assertEqual(len(client._correlation_waiters), 0)

                # Disconnect mid-flight rejects pending waiter with DISCONNECTED
                threading.Timer(0.06, client.disconnect).start()
                with self.assertRaises(BinduProtocolError) as disc_ctx:
                    client.request_reply("WebCase", {}, "WebCaseReply", timeout=5.0)
                self.assertEqual(disc_ctx.exception.code, "DISCONNECTED")
            finally:
                client.disconnect()
        finally:
            broker.stop()

    def test_auto_reconnect_and_resubscribe(self) -> None:
        broker = MockTLSBroker(self.certs)
        port = broker.start()
        try:
            client = BinduClient(
                host="127.0.0.1",
                port=port,
                ca_cert=self.certs["ca_crt"],
                username="web-trybindu",
                password="secret-pass",
                auto_reconnect=True,
                reconnect_sec=0.05,
            )
            client.on("error", lambda _e: None)

            lifecycle: list[str] = []
            reconnected = threading.Event()
            seen_disconnect = threading.Event()

            def on_disc() -> None:
                lifecycle.append("disconnected")
                seen_disconnect.set()

            def on_conn() -> None:
                lifecycle.append("connected")
                if seen_disconnect.is_set():
                    reconnected.set()

            client.on("disconnected", on_disc)
            client.on("reconnecting", lambda: lifecycle.append("reconnecting"))
            client.on("connected", on_conn)

            client.connect()
            try:
                received: list[dict] = []
                got_msg = threading.Event()

                def on_msg(env: dict, _topic: str) -> None:
                    received.append(env)
                    got_msg.set()

                client.subscribe("WebCaseReply/+/+", on_msg)
                broker.drop_all_clients()

                self.assertTrue(reconnected.wait(timeout=5.0))
                self.assertIn("disconnected", lifecycle)
                self.assertIn("reconnecting", lifecycle)
                self.assertGreaterEqual(broker.subscriptions.count("WebCaseReply/+/+"), 2)

                broker.send_to_clients(
                    "WebCaseReply/defaultGroup/web-encaje-ia",
                    {"$id": "after-reconn", "$type": "WebCaseReply", "fields": {"summary": "recovered"}},
                )
                self.assertTrue(got_msg.wait(timeout=3.0))
                self.assertEqual(received[0]["fields"]["summary"], "recovered")
            finally:
                client.disconnect()
        finally:
            broker.stop()

    def test_query_sql_https_auth_and_errors(self) -> None:
        captured: dict = {}
        response_mode = {"mode": "ok"}

        class SQLHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

            def do_POST(self) -> None:  # noqa: N802
                captured["auth"] = self.headers.get("Authorization", "")
                length = int(self.headers.get("Content-Length", "0"))
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                mode = response_mode["mode"]
                if mode == "http_err":
                    raw = b'{"error":"forbidden"}'
                    self.send_response(403)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                if mode == "bad_json":
                    raw = b"not-json"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
                raw = json.dumps({"success": True, "details": {"rows": [{"cnt": 3}]}}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        srv = ThreadingHTTPServer(("127.0.0.1", 0), SQLHandler)
        ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_ctx.load_cert_chain(certfile=str(self.certs["srv_crt"]), keyfile=str(self.certs["srv_key"]))
        srv.socket = ssl_ctx.wrap_socket(srv.socket, server_side=True)
        sql_port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            no_url_client = BinduClient(ca_cert=self.certs["ca_crt"])
            with self.assertRaises(BinduProtocolError) as no_url_ctx:
                no_url_client.query_sql("SELECT 1")
            self.assertEqual(no_url_ctx.exception.code, "NO_QUERY_URL")

            client = BinduClient(
                ca_cert=self.certs["ca_crt"],
                username="web-trybindu",
                password="secret-pass",
                query_url=f"https://127.0.0.1:{sql_port}/api/v1/messages/sql",
            )
            resp = client.query_sql('SELECT count(*) AS cnt FROM v_messages WHERE "$type"=?', ["WebCase"])
            self.assertTrue(resp["success"])
            self.assertEqual(resp["details"]["rows"][0]["cnt"], 3)
            expected_auth = "Basic " + base64.b64encode(b"web-trybindu:secret-pass").decode("ascii")
            self.assertEqual(captured["auth"], expected_auth)
            self.assertEqual(
                captured["body"],
                {"sql": 'SELECT count(*) AS cnt FROM v_messages WHERE "$type"=?', "args": ["WebCase"]},
            )

            response_mode["mode"] = "http_err"
            with self.assertRaises(BinduProtocolError) as http_ctx:
                client.query_sql("DELETE FROM v_messages")
            self.assertEqual(http_ctx.exception.code, "SQL_HTTP_ERROR")

            response_mode["mode"] = "bad_json"
            with self.assertRaises(BinduProtocolError) as json_ctx:
                client.query_sql("SELECT 1")
            self.assertEqual(json_ctx.exception.code, "INVALID_JSON")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_async_bindu_client_concurrent_request_reply_and_cancel(self) -> None:
        pending_lock = threading.Lock()
        pending: list[dict] = []

        def on_pub(_topic: str, env: dict, _sock: ssl.SSLSocket) -> None:
            if env["$type"] != "WebCase":
                return
            with pending_lock:
                pending.append(env)
                if len(pending) == 5:
                    for i in range(len(pending) - 1, -1, -1):
                        req = pending[i]
                        broker.send_to_clients(
                            "WebCaseReply/defaultGroup/web-encaje-ia",
                            {
                                "$id": f"async-rep-{i}",
                                "$type": "WebCaseReply",
                                "$correlation_id": req["$correlation_id"],
                                "fields": {"visitor": req["fields"]["visitor"], "case_id": req["fields"]["case_id"]},
                            },
                            packet_id=300 + i,
                        )

        broker = MockTLSBroker(self.certs, on_publish=on_pub)
        port = broker.start()
        try:

            async def run_async() -> None:
                async with AsyncBinduClient(
                    host="127.0.0.1",
                    port=port,
                    ca_cert=self.certs["ca_crt"],
                    username="web-trybindu",
                    password="secret-pass",
                    auto_reconnect=False,
                ) as client:
                    seen_async: list[dict] = []
                    got_async = asyncio.Event()

                    async def async_handler(env: dict, _topic: str) -> None:
                        seen_async.append(env)
                        got_async.set()

                    unsub = await client.subscribe("Notify/+/+", async_handler)
                    broker.send_to_clients("Notify/defaultGroup/sys", {"$id": "n1", "$type": "Notify", "fields": {}})
                    await asyncio.wait_for(got_async.wait(), timeout=2.0)
                    self.assertEqual(len(seen_async), 1)
                    await unsub()

                    results = await asyncio.gather(
                        *[
                            client.request_reply(
                                "WebCase",
                                {"visitor": f"v-{i}"},
                                "WebCaseReply",
                                correlation_field="case_id",
                                timeout=5.0,
                            )
                            for i in range(5)
                        ]
                    )
                    for i, rep in enumerate(results):
                        self.assertEqual(rep["fields"]["visitor"], f"v-{i}")

                    # Task cancellation cleans up correlation waiter
                    task = asyncio.create_task(
                        client.request_reply("SlowReq", {}, "SlowReply", timeout=5.0)
                    )
                    await asyncio.sleep(0.05)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                    await asyncio.sleep(0.05)
                    self.assertEqual(len(client.sync_client._correlation_waiters), 0)

            asyncio.run(run_async())
        finally:
            broker.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
