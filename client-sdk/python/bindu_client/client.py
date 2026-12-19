"""Sovereign Python Leaf Client SDK (Backend-for-Frontend & Services) for Bindu.

Connects over MQTTS (TLS) using a single authenticated application account,
publishes canonical SEPN envelopes to 'bindu/in', isolates replies per
request/session via $correlation_id, and queries /api/v1/messages/sql over HTTPS.
"""

from __future__ import annotations

import asyncio
import base64
from concurrent.futures import Future, ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from datetime import datetime, timezone
import inspect
import json
import os
from pathlib import Path
import secrets
import select
import socket
import ssl
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Callable

from .mqtt_wire import (
    PacketStreamParser,
    PacketType,
    encode_connect,
    encode_disconnect,
    encode_pingreq,
    encode_puback,
    encode_publish,
    encode_subscribe,
    encode_unsubscribe,
)


class BinduProtocolError(Exception):
    """Error raised for Bindu MQTT/SEPN/SQL protocol or contract violations."""

    def __init__(self, message: str, code: str) -> None:
        super().__init__(message)
        self.code = code


class BinduTimeoutError(TimeoutError):
    """Error raised when a Bindu operation exceeds its timeout."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.code = "ETIMEDOUT"


def validate_subscribe_topic(topic: str) -> list[str]:
    """Validates Bindu's 3-level MQTT subscription contract: $type/$group/$producer.

    Wildcard '#' is forbidden; '+' is permitted at any level.
    """
    if not isinstance(topic, str) or topic.strip() == "":
        raise BinduProtocolError("Subscription topic must be a non-empty string", "WRONG_SUB_TOPIC")
    if "#" in topic:
        raise BinduProtocolError(
            "Wildcard '#' is not supported by Bindu. Use '+' per level.",
            "WRONG_SUB_TOPIC",
        )
    parts = topic.split("/")
    if len(parts) != 3:
        raise BinduProtocolError(
            f"Topic must have exactly 3 levels ($type/$group/$producer), got {len(parts)}: {topic}",
            "WRONG_SUB_TOPIC",
        )
    if any(p.strip() == "" for p in parts):
        raise BinduProtocolError(
            'Topic levels must not be empty. Use "+" as wildcard.',
            "WRONG_SUB_TOPIC",
        )
    return parts


def topic_matches(pattern: str, topic: str) -> bool:
    """Matches a concrete topic against a 3-level Bindu subscription pattern (supporting '+')."""
    p_parts = pattern.split("/")
    t_parts = topic.split("/")
    if len(p_parts) != 3 or len(t_parts) != 3:
        return False
    return all(p == "+" or p == t for p, t in zip(p_parts, t_parts))


def _resolve_pem_bytes(value: bytes | str | Path | None) -> bytes | None:
    if value is None:
        return None
    if isinstance(value, bytes):
        return value
    if isinstance(value, Path):
        return value.read_bytes()
    if isinstance(value, str):
        if "\n" in value or "-----BEGIN" in value:
            return value.encode("utf-8")
        path = Path(value)
        if path.is_file():
            return path.read_bytes()
        raise FileNotFoundError(f"PEM certificate/key file not found: {value}")
    raise TypeError(f"Unsupported PEM value type: {type(value).__name__}")


def _build_ssl_context(
    ca_cert: bytes | str | Path | None = None,
    verify_tls: bool = True,
    client_cert: bytes | str | Path | None = None,
    client_key: bytes | str | Path | None = None,
) -> ssl.SSLContext:
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if not verify_tls:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    else:
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.check_hostname = True
        ca_bytes = _resolve_pem_bytes(ca_cert)
        if ca_bytes is not None:
            ctx.load_verify_locations(cadata=ca_bytes.decode("utf-8"))
        else:
            ctx.load_default_certs()

    if client_cert is not None:
        cert_bytes = _resolve_pem_bytes(client_cert)
        key_bytes = _resolve_pem_bytes(client_key) if client_key is not None else None
        with tempfile.NamedTemporaryFile("wb", delete=False) as cert_tmp:
            cert_tmp.write(cert_bytes or b"")
            cert_path = cert_tmp.name
        key_path = None
        try:
            if key_bytes is not None:
                with tempfile.NamedTemporaryFile("wb", delete=False) as key_tmp:
                    key_tmp.write(key_bytes)
                    key_path = key_tmp.name
            ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
        finally:
            for p in (cert_path, key_path):
                if p and os.path.exists(p):
                    os.unlink(p)

    return ctx


class BinduClient:
    """Sovereign Python Leaf Client for Bindu (MQTTS + HTTPS SQL Query).

    Thread-safe client designed for Backend-for-Frontend (BFF) web servers,
    backend microservices, and AI agents.
    """

    def __init__(
        self,
        *,
        host: str = "127.0.0.1",
        port: int = 8883,
        ca_cert: bytes | str | Path | None = None,
        ca_cert_path: str | Path | None = None,
        username: str = "",
        password: str = "",
        producer: str | None = None,
        client_id: str | None = None,
        group: str = "defaultGroup",
        keep_alive_sec: int = 30,
        connect_timeout_sec: float = 15.0,
        reconnect_sec: float = 2.0,
        auto_reconnect: bool = True,
        verify_tls: bool = True,
        tls_server_hostname: str | None = None,
        client_cert: bytes | str | Path | None = None,
        client_key: bytes | str | Path | None = None,
        query_url: str = "",
    ) -> None:
        self.host = host
        self.port = int(port)
        self.ca_cert = ca_cert if ca_cert is not None else ca_cert_path
        self.username = username
        self.password = password
        self.producer = producer or client_id or f"web-bff-{secrets.token_hex(4)}"
        self.client_id = client_id or self.producer
        self.default_group = group
        self.keep_alive_sec = int(keep_alive_sec)
        self.connect_timeout_sec = float(connect_timeout_sec)
        self.reconnect_sec = float(reconnect_sec)
        self.auto_reconnect = bool(auto_reconnect)
        self.verify_tls = bool(verify_tls)
        self.tls_server_hostname = tls_server_hostname
        self.client_cert = client_cert
        self.client_key = client_key
        self.query_url = query_url

        self._lock = threading.RLock()
        self._write_lock = threading.Lock()
        self._connect_lock = threading.Lock()

        self._socket: ssl.SSLSocket | None = None
        self._wake_r: socket.socket | None = None
        self._wake_w: socket.socket | None = None
        self._outbox = bytearray()
        self._parser: PacketStreamParser | None = None
        self._connected = False
        self._closing = False
        self._next_packet_id = 1

        self._reader_thread: threading.Thread | None = None
        self._ping_thread: threading.Thread | None = None
        self._reconnect_thread: threading.Thread | None = None
        self._stop_threads = threading.Event()
        self._stop_reconnect = threading.Event()
        self._callback_executor: ThreadPoolExecutor | None = None
        self._callback_thread_id: int | None = None

        self._connack_future: Future[dict[str, Any]] | None = None
        self._pending_pubacks: dict[int, Future[None]] = {}
        self._pending_subacks: dict[int, Future[list[int]]] = {}
        self._pending_unsubacks: dict[int, Future[None]] = {}
        self._inflight_subscribes: dict[str, Future[list[int]]] = {}
        self._broker_subscribed: set[str] = set()
        self._subscriptions: dict[str, list[Callable[[dict[str, Any], str], Any]]] = {}
        self._correlation_waiters: dict[str, dict[str, Any]] = {}
        self._event_listeners: dict[str, list[Callable[..., Any]]] = {}

    @property
    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    def __enter__(self) -> "BinduClient":
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.disconnect()

    def on(self, event: str, listener: Callable[..., Any]) -> Callable[[], None]:
        """Registers an event listener ('connected', 'disconnected', 'reconnecting', 'message', 'error')."""
        if not callable(listener):
            raise TypeError("Event listener must be callable")
        with self._lock:
            listeners = self._event_listeners.setdefault(event, [])
            if listener not in listeners:
                listeners.append(listener)
        return lambda: self.off(event, listener)

    def off(self, event: str, listener: Callable[..., Any] | None = None) -> None:
        """Removes a registered event listener (or all listeners for the event)."""
        with self._lock:
            if listener is None:
                self._event_listeners.pop(event, None)
            else:
                listeners = self._event_listeners.get(event)
                if listeners and listener in listeners:
                    listeners.remove(listener)
                    if not listeners:
                        self._event_listeners.pop(event, None)

    def _emit_sync(self, event: str, *args: Any) -> None:
        with self._lock:
            listeners = list(self._event_listeners.get(event, ()))
        for listener in listeners:
            try:
                listener(*args)
            except Exception as exc:  # noqa: BLE001
                if event != "error":
                    self._emit_async("error", exc)

    def _emit_async(self, event: str, *args: Any) -> Future[None] | None:
        with self._lock:
            executor = self._callback_executor
        if executor is None:
            return None
        try:
            return executor.submit(self._emit_sync, event, *args)
        except RuntimeError:
            return None

    def _ensure_callback_executor(self) -> ThreadPoolExecutor:
        with self._lock:
            if self._callback_executor is None:
                self._callback_executor = ThreadPoolExecutor(
                    max_workers=1,
                    thread_name_prefix="bindu-cb",
                )
                fut = self._callback_executor.submit(threading.get_ident)
                self._callback_thread_id = fut.result(timeout=5.0)
            return self._callback_executor

    def _alloc_packet_id(self) -> int:
        with self._lock:
            pid = self._next_packet_id
            self._next_packet_id = (self._next_packet_id % 65535) + 1
            return pid

    def _send_raw(self, data: bytes) -> None:
        with self._write_lock:
            if self._socket is None or self._closing:
                raise BinduProtocolError("Not connected to Bindu MQTT broker", "NOT_CONNECTED")
            self._outbox.extend(data)
            wake_w = self._wake_w
        if wake_w is not None:
            try:
                wake_w.send(b"\x01")
            except OSError:
                pass

    def _wake_io(self) -> None:
        with self._write_lock:
            wake_w = self._wake_w
        if wake_w is not None:
            try:
                wake_w.send(b"\x01")
            except OSError:
                pass

    def connect(self) -> None:
        """Connects to the Bindu MQTTS broker and returns once CONNACK is accepted."""
        with self._connect_lock:
            with self._lock:
                if self._connected:
                    return
                self._closing = False
                self._stop_reconnect.set()

            self._ensure_callback_executor()
            self._connect_once()

    def _connect_once(self) -> None:
        ssl_ctx = _build_ssl_context(
            ca_cert=self.ca_cert,
            verify_tls=self.verify_tls,
            client_cert=self.client_cert,
            client_key=self.client_key,
        )

        raw_sock = socket.create_connection((self.host, self.port), timeout=self.connect_timeout_sec)
        try:
            tls_sock = ssl_ctx.wrap_socket(
                raw_sock,
                server_hostname=self.tls_server_hostname or self.host,
            )
        except Exception:
            try:
                raw_sock.close()
            except OSError:
                pass
            raise

        tls_sock.setblocking(False)
        wake_r, wake_w = socket.socketpair()
        wake_r.setblocking(False)
        wake_w.setblocking(False)
        connack_future: Future[dict[str, Any]] = Future()

        connect_pkt = encode_connect(
            client_id=self.client_id,
            username=self.username,
            password=self.password,
            keep_alive=self.keep_alive_sec,
            clean_session=True,
        )

        with self._lock:
            with self._write_lock:
                self._socket = tls_sock
                self._wake_r = wake_r
                self._wake_w = wake_w
                self._outbox = bytearray(connect_pkt)
            self._parser = PacketStreamParser()
            self._connack_future = connack_future
            self._stop_threads = threading.Event()

        reader = threading.Thread(
            target=self._reader_loop,
            args=(tls_sock, wake_r, wake_w, self._parser, self._stop_threads),
            name="bindu-mqtt-io",
            daemon=True,
        )
        with self._lock:
            self._reader_thread = reader
        reader.start()

        try:
            connack = connack_future.result(timeout=self.connect_timeout_sec)
        except FutureTimeoutError as exc:
            self._close_socket_only(tls_sock)
            raise BinduTimeoutError(f"Timed out connecting to {self.host}:{self.port}") from exc
        except Exception:
            self._close_socket_only(tls_sock)
            raise

        rc = connack["return_code"]
        if rc != 0:
            self._close_socket_only(tls_sock)
            raise BinduProtocolError(f"MQTT CONNACK rejected with code {rc}", f"CONNACK_{rc}")

        with self._lock:
            self._connected = True
            self._connack_future = None

        self._start_keepalive()

        try:
            self._resubscribe_all()
        except Exception as exc:  # noqa: BLE001
            self._emit_async("error", exc)

        fut = self._emit_async("connected")
        if fut is not None and threading.get_ident() != self._callback_thread_id:
            try:
                fut.result(timeout=5.0)
            except Exception:  # noqa: BLE001
                pass

    def _close_socket_only(self, sock: ssl.SSLSocket | None) -> None:
        self._stop_threads.set()
        self._wake_io()
        with self._lock:
            reader = self._reader_thread
            if self._socket is sock:
                self._connected = False
        if reader is not None and reader.is_alive() and threading.current_thread() is not reader:
            reader.join(timeout=2.0)

    def _start_keepalive(self) -> None:
        if self.keep_alive_sec <= 0:
            return
        interval = max(0.5, self.keep_alive_sec / 2.0)
        stop_ev = self._stop_threads

        def ping_loop() -> None:
            while not stop_ev.wait(interval):
                if not self.is_connected:
                    break
                try:
                    self._send_raw(encode_pingreq())
                except Exception:  # noqa: BLE001
                    break

        t = threading.Thread(target=ping_loop, name="bindu-mqtt-keepalive", daemon=True)
        with self._lock:
            self._ping_thread = t
        t.start()

    def _flush_outbox(self, sock: ssl.SSLSocket) -> bool:
        """Flushes queued outbound bytes on the I/O thread. Returns True if more write readiness is needed."""
        while True:
            with self._write_lock:
                if not self._outbox:
                    return False
                chunk = bytes(self._outbox)
            try:
                sent = sock.send(chunk)
            except (ssl.SSLWantWriteError, BlockingIOError):
                return True
            except ssl.SSLWantReadError:
                return False
            if sent <= 0:
                return True
            with self._write_lock:
                del self._outbox[:sent]

    def _reader_loop(
        self,
        sock: ssl.SSLSocket,
        wake_r: socket.socket,
        wake_w: socket.socket,
        parser: PacketStreamParser,
        stop_ev: threading.Event,
    ) -> None:
        close_err: Exception | None = None
        want_write = False
        try:
            while not stop_ev.is_set():
                try:
                    want_write = self._flush_outbox(sock)
                except OSError as exc:
                    close_err = exc
                    break

                # Drain any decrypted bytes OpenSSL already buffered before blocking in select()
                eof_seen = False
                while not stop_ev.is_set():
                    try:
                        chunk = sock.recv(65536)
                    except (ssl.SSLWantReadError, BlockingIOError):
                        break
                    except ssl.SSLWantWriteError:
                        want_write = True
                        break
                    except OSError as exc:
                        close_err = exc
                        eof_seen = True
                        break

                    if not chunk:
                        eof_seen = True
                        break

                    try:
                        packets = parser.push(chunk)
                    except Exception as exc:  # noqa: BLE001
                        self._emit_async("error", exc)
                        close_err = exc
                        eof_seen = True
                        break

                    for pkt in packets:
                        self._handle_packet(pkt)

                if eof_seen or stop_ev.is_set():
                    break

                try:
                    want_write = self._flush_outbox(sock) or want_write
                except OSError as exc:
                    close_err = exc
                    break

                if sock.pending() > 0:
                    continue

                rlist = [sock, wake_r]
                wlist = [sock] if want_write else []
                try:
                    readable, _, _ = select.select(rlist, wlist, [], 0.25)
                except OSError as exc:
                    close_err = exc
                    break

                if wake_r in readable:
                    try:
                        while wake_r.recv(4096):
                            pass
                    except BlockingIOError:
                        pass
                    except OSError:
                        pass
        finally:
            if self._closing:
                try:
                    self._flush_outbox(sock)
                except OSError:
                    pass
            self._on_reader_exit(sock, wake_r, wake_w, close_err)

    def _on_reader_exit(
        self,
        sock: ssl.SSLSocket,
        wake_r: socket.socket,
        wake_w: socket.socket,
        close_err: Exception | None,
    ) -> None:
        stop_ev = self._stop_threads
        stop_ev.set()
        for s in (sock, wake_r, wake_w):
            try:
                s.close()
            except OSError:
                pass

        with self._lock:
            with self._write_lock:
                if self._socket is sock:
                    self._socket = None
                if self._wake_r is wake_r:
                    self._wake_r = None
                if self._wake_w is wake_w:
                    self._wake_w = None
                self._outbox.clear()
            was_connected = self._connected
            self._connected = False
            self._broker_subscribed.clear()
            closing = self._closing
            connack_fut = self._connack_future
            self._connack_future = None

        if connack_fut is not None and not connack_fut.done():
            msg = f"Connection closed before CONNACK: {close_err}" if close_err else "Connection closed before CONNACK"
            connack_fut.set_exception(BinduProtocolError(msg, "CONNECTION_CLOSED"))

        self._reject_in_flight_acks(BinduProtocolError("MQTT connection closed", "CONNECTION_CLOSED"))

        if was_connected:
            self._emit_async("disconnected")

        if was_connected and not closing and self.auto_reconnect:
            self._schedule_reconnect()

    def _schedule_reconnect(self) -> None:
        with self._lock:
            if self._closing:
                return
            if self._reconnect_thread is not None and self._reconnect_thread.is_alive():
                return
            self._stop_reconnect = threading.Event()
            stop_reconn = self._stop_reconnect
            t = threading.Thread(
                target=self._reconnect_loop,
                args=(stop_reconn,),
                name="bindu-mqtt-reconnect",
                daemon=True,
            )
            self._reconnect_thread = t

        self._emit_async("reconnecting")
        t.start()

    def _reconnect_loop(self, stop_reconn: threading.Event) -> None:
        while not stop_reconn.is_set():
            if stop_reconn.wait(self.reconnect_sec):
                return
            with self._lock:
                if self._closing or self._connected:
                    return
            try:
                with self._connect_lock:
                    with self._lock:
                        if self._closing or self._connected:
                            return
                    self._connect_once()
                return
            except Exception as exc:  # noqa: BLE001
                self._emit_async("error", exc)
                if not self.auto_reconnect:
                    return

    def _reject_in_flight_acks(self, err: Exception) -> None:
        with self._lock:
            pubacks = list(self._pending_pubacks.values())
            self._pending_pubacks.clear()
            subacks = list(self._pending_subacks.values())
            self._pending_subacks.clear()
            unsubacks = list(self._pending_unsubacks.values())
            self._pending_unsubacks.clear()

        for fut in (*pubacks, *subacks, *unsubacks):
            if not fut.done():
                fut.set_exception(err)

    def _handle_packet(self, pkt: dict[str, Any]) -> None:
        ptype = pkt["type"]
        if ptype == PacketType.CONNACK:
            with self._lock:
                fut = self._connack_future
            if fut is not None and not fut.done():
                fut.set_result(pkt)
            return

        if ptype == PacketType.PUBACK:
            with self._lock:
                fut = self._pending_pubacks.pop(pkt["packet_id"], None)
            if fut is not None and not fut.done():
                fut.set_result(None)
            return

        if ptype == PacketType.SUBACK:
            with self._lock:
                fut = self._pending_subacks.pop(pkt["packet_id"], None)
            if fut is not None and not fut.done():
                if any(g == 0x80 for g in pkt["granted"]):
                    fut.set_exception(
                        BinduProtocolError("Subscription rejected by broker ACL (0x80)", "ACL_DENIED")
                    )
                else:
                    fut.set_result(pkt["granted"])
            return

        if ptype == PacketType.UNSUBACK:
            with self._lock:
                fut = self._pending_unsubacks.pop(pkt["packet_id"], None)
            if fut is not None and not fut.done():
                fut.set_result(None)
            return

        if ptype == PacketType.PUBLISH:
            if pkt["qos"] == 1 and self.is_connected:
                try:
                    self._send_raw(encode_puback(pkt["packet_id"]))
                except Exception:  # noqa: BLE001
                    pass
            self._dispatch_publish(pkt["topic"], pkt["payload"])
            return

    def _dispatch_publish(self, topic: str, payload_bytes: bytes) -> None:
        try:
            envelope = json.loads(payload_bytes.decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            self._emit_async(
                "error",
                BinduProtocolError(f"Invalid JSON payload on topic {topic}: {exc}", "INVALID_JSON"),
            )
            return

        self._emit_async("message", topic, envelope)

        msg_type = envelope.get("$type") or topic.split("/")[0]
        corr_id = envelope.get("$correlation_id")

        with self._lock:
            waiters = list(self._correlation_waiters.items())
            matched_keys: list[str] = []
            matched_futures: list[Future[dict[str, Any]]] = []
            for key, waiter in waiters:
                if waiter["reply_type"] and waiter["reply_type"] != msg_type:
                    continue
                match_fn = waiter["match"]
                try:
                    is_match = match_fn(envelope, topic) if match_fn else bool(corr_id and corr_id == key)
                except Exception:  # noqa: BLE001
                    is_match = False
                if is_match:
                    matched_keys.append(key)
                    matched_futures.append(waiter["future"])
            for key in matched_keys:
                self._correlation_waiters.pop(key, None)

            sub_handlers: list[Callable[[dict[str, Any], str], Any]] = []
            for pattern, handlers in self._subscriptions.items():
                if topic_matches(pattern, topic):
                    sub_handlers.extend(handlers)

        for fut in matched_futures:
            if not fut.done():
                fut.set_result(envelope)

        if sub_handlers:
            executor = self._ensure_callback_executor()
            for handler in sub_handlers:
                try:
                    executor.submit(self._invoke_handler, handler, envelope, topic)
                except RuntimeError:
                    break

    def _invoke_handler(
        self,
        handler: Callable[[dict[str, Any], str], Any],
        envelope: dict[str, Any],
        topic: str,
    ) -> None:
        try:
            handler(envelope, topic)
        except Exception as exc:  # noqa: BLE001
            self._emit_sync("error", exc)

    def _resubscribe_all(self) -> None:
        with self._lock:
            topics = list(self._subscriptions.keys())
        for topic in topics:
            self._send_subscribe(topic, 1)

    def _send_subscribe(self, topic: str, qos: int = 1, ack_timeout: float = 10.0) -> list[int]:
        if not self.is_connected:
            raise BinduProtocolError("Not connected to Bindu MQTT broker", "NOT_CONNECTED")
        packet_id = self._alloc_packet_id()
        fut: Future[list[int]] = Future()
        with self._lock:
            self._pending_subacks[packet_id] = fut
        try:
            self._send_raw(encode_subscribe(packet_id, [(topic, qos)]))
            granted = fut.result(timeout=ack_timeout)
            with self._lock:
                self._broker_subscribed.add(topic)
            return granted
        except FutureTimeoutError as exc:
            with self._lock:
                self._pending_subacks.pop(packet_id, None)
            raise BinduTimeoutError(f"SUBACK timeout for {topic}") from exc
        except Exception:
            with self._lock:
                self._pending_subacks.pop(packet_id, None)
            raise

    def build_envelope(
        self,
        message_type: str,
        fields: dict[str, Any] | None = None,
        *,
        id: str | None = None,
        producer: str | None = None,
        when: str | None = None,
        group: str | None = None,
        correlation_id: str | None = None,
        causation_id: str | None = None,
        where: dict[str, Any] | None = None,
        location: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Builds a canonical Bindu SEPN envelope."""
        if not isinstance(message_type, str) or message_type == "":
            raise BinduProtocolError("message_type is required", "INVALID_ENVELOPE")

        now_iso = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        envelope: dict[str, Any] = {
            "$id": id or str(uuid.uuid4()),
            "$type": message_type,
            "$producer": producer or self.producer,
            "$when": when or now_iso,
            "$group": group or self.default_group,
            "fields": dict(fields) if fields is not None else {},
        }
        if correlation_id:
            envelope["$correlation_id"] = correlation_id
        if causation_id:
            envelope["$causation_id"] = causation_id
        if where is not None:
            envelope["$where"] = dict(where)
        elif location is not None:
            lat = location.get("lat")
            lon = location.get("lon")
            if (
                isinstance(lat, (int, float))
                and not isinstance(lat, bool)
                and isinstance(lon, (int, float))
                and not isinstance(lon, bool)
            ):
                alt = location.get("alt", 0)
                envelope["$where"] = {
                    "lat": lat,
                    "lon": lon,
                    "alt": 0 if alt is None else alt,
                }
        return envelope

    def publish_event(
        self,
        message_type: str,
        fields: dict[str, Any] | None = None,
        *,
        qos: int = 1,
        topic: str = "bindu/in",
        ack_timeout: float = 10.0,
        id: str | None = None,
        producer: str | None = None,
        when: str | None = None,
        group: str | None = None,
        correlation_id: str | None = None,
        causation_id: str | None = None,
        where: dict[str, Any] | None = None,
        location: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Publishes a canonical SEPN event to 'bindu/in' (QoS 1 by default)."""
        if not self.is_connected:
            raise BinduProtocolError("Not connected to Bindu MQTT broker", "NOT_CONNECTED")

        envelope = self.build_envelope(
            message_type,
            fields,
            id=id,
            producer=producer,
            when=when,
            group=group,
            correlation_id=correlation_id,
            causation_id=causation_id,
            where=where,
            location=location,
        )
        payload = json.dumps(envelope, separators=(",", ":"))

        if qos == 0:
            self._send_raw(encode_publish(topic=topic, payload=payload, qos=0))
            return {
                "id": envelope["$id"],
                "correlation_id": envelope.get("$correlation_id"),
                "envelope": envelope,
            }

        packet_id = self._alloc_packet_id()
        fut: Future[None] = Future()
        with self._lock:
            self._pending_pubacks[packet_id] = fut

        try:
            self._send_raw(encode_publish(topic=topic, payload=payload, qos=1, packet_id=packet_id))
            fut.result(timeout=ack_timeout)
        except FutureTimeoutError as exc:
            with self._lock:
                self._pending_pubacks.pop(packet_id, None)
            raise BinduTimeoutError(f"PUBACK timeout for {message_type} ({envelope['$id']})") from exc
        except Exception:
            with self._lock:
                self._pending_pubacks.pop(packet_id, None)
            raise

        return {
            "id": envelope["$id"],
            "correlation_id": envelope.get("$correlation_id"),
            "envelope": envelope,
        }

    def subscribe(
        self,
        topic: str,
        handler: Callable[[dict[str, Any], str], Any],
        *,
        qos: int = 1,
        ack_timeout: float = 10.0,
    ) -> Callable[[], None]:
        """Subscribes to a 3-level Bindu topic ($type/$group/$producer).

        Returns a callable that unsubscribes this handler.
        """
        validate_subscribe_topic(topic)
        if not callable(handler):
            raise BinduProtocolError("Subscription handler must be a function", "INVALID_HANDLER")

        with self._lock:
            handlers = self._subscriptions.get(topic)
            needs_broker_sub = handlers is None
            if handlers is None:
                handlers = []
                self._subscriptions[topic] = handlers
            if handler not in handlers:
                handlers.append(handler)

        if needs_broker_sub and self.is_connected:
            try:
                self._send_subscribe(topic, qos, ack_timeout=ack_timeout)
            except Exception:
                with self._lock:
                    cur = self._subscriptions.get(topic)
                    if cur is not None:
                        if handler in cur:
                            cur.remove(handler)
                        if not cur:
                            self._subscriptions.pop(topic, None)
                raise

        return lambda: self.unsubscribe(topic, handler, ack_timeout=ack_timeout)

    def unsubscribe(
        self,
        topic: str,
        handler: Callable[[dict[str, Any], str], Any] | None = None,
        *,
        ack_timeout: float = 10.0,
    ) -> None:
        """Unsubscribes a specific handler (or all handlers) from a topic."""
        should_unsub_broker = False
        with self._lock:
            handlers = self._subscriptions.get(topic)
            if handlers is None:
                return
            if handler is not None:
                if handler in handlers:
                    handlers.remove(handler)
            else:
                handlers.clear()
            if not handlers:
                self._subscriptions.pop(topic, None)
                self._broker_subscribed.discard(topic)
                should_unsub_broker = True

        if should_unsub_broker and self.is_connected:
            packet_id = self._alloc_packet_id()
            fut: Future[None] = Future()
            with self._lock:
                self._pending_unsubacks[packet_id] = fut
            try:
                self._send_raw(encode_unsubscribe(packet_id, [topic]))
                fut.result(timeout=ack_timeout)
            except FutureTimeoutError as exc:
                with self._lock:
                    self._pending_unsubacks.pop(packet_id, None)
                raise BinduTimeoutError(f"UNSUBACK timeout for {topic}") from exc
            except Exception:
                with self._lock:
                    self._pending_unsubacks.pop(packet_id, None)
                raise

    def _ensure_shared_subscription(self, reply_topic: str) -> None:
        with self._lock:
            created = reply_topic not in self._subscriptions
            if created:
                self._subscriptions[reply_topic] = []
            if not self.is_connected:
                return
            if reply_topic in self._broker_subscribed:
                return
            inflight = self._inflight_subscribes.get(reply_topic)
            is_owner = inflight is None
            if is_owner:
                inflight = Future()
                self._inflight_subscribes[reply_topic] = inflight

        if is_owner:
            try:
                granted = self._send_subscribe(reply_topic, 1)
                inflight.set_result(granted)
            except Exception as exc:
                with self._lock:
                    if created and self._subscriptions.get(reply_topic) == []:
                        self._subscriptions.pop(reply_topic, None)
                inflight.set_exception(exc)
                raise
            finally:
                with self._lock:
                    if self._inflight_subscribes.get(reply_topic) is inflight:
                        self._inflight_subscribes.pop(reply_topic, None)
        else:
            inflight.result()

    def _cancel_correlation_waiter(self, correlation_id: str) -> None:
        with self._lock:
            waiter = self._correlation_waiters.pop(correlation_id, None)
        if waiter is not None:
            fut = waiter["future"]
            if not fut.done():
                fut.set_exception(BinduProtocolError("request_reply aborted by caller", "ABORTED"))

    def request_reply(
        self,
        message_type: str,
        fields: dict[str, Any] | None = None,
        reply_type: str = "",
        *,
        reply_topic: str | None = None,
        correlation_id: str | None = None,
        correlation_field: str | None = None,
        timeout: float = 45.0,
        match: Callable[[dict[str, Any], str], bool] | None = None,
        cancel_event: threading.Event | None = None,
        qos: int = 1,
        topic: str = "bindu/in",
        ack_timeout: float = 10.0,
        id: str | None = None,
        producer: str | None = None,
        when: str | None = None,
        group: str | None = None,
        causation_id: str | None = None,
        where: dict[str, Any] | None = None,
        location: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Backend-for-Frontend request/reply pattern over MQTTS.

        1. Ensures a single shared subscription to '<reply_type>/+/+' (or reply_topic).
        2. Publishes the request event with a unique correlation_id.
        3. Resolves ONLY with the reply matching that correlation_id (or custom match predicate).
        """
        if not reply_type or not isinstance(reply_type, str):
            raise BinduProtocolError("reply_type is required for request_reply", "INVALID_ARGUMENT")

        resolved_reply_topic = reply_topic or f"{reply_type}/+/+"
        validate_subscribe_topic(resolved_reply_topic)

        cid = correlation_id or str(uuid.uuid4())
        out_fields = dict(fields) if fields is not None else {}
        if correlation_field and correlation_field not in out_fields:
            out_fields[correlation_field] = cid

        if cancel_event is not None and cancel_event.is_set():
            raise BinduProtocolError("request_reply aborted by caller", "ABORTED")

        self._ensure_shared_subscription(resolved_reply_topic)

        def default_match(env: dict[str, Any], _topic: str) -> bool:
            if env.get("$correlation_id") == cid:
                return True
            if correlation_field and isinstance(env.get("fields"), dict):
                if env["fields"].get(correlation_field) == cid:
                    return True
            return False

        reply_future: Future[dict[str, Any]] = Future()
        with self._lock:
            self._correlation_waiters[cid] = {
                "reply_type": reply_type,
                "match": match or default_match,
                "future": reply_future,
            }

        try:
            self.publish_event(
                message_type,
                out_fields,
                qos=qos,
                topic=topic,
                ack_timeout=ack_timeout,
                id=id,
                producer=producer,
                when=when,
                group=group,
                correlation_id=cid,
                causation_id=causation_id,
                where=where,
                location=location,
            )
        except Exception:
            with self._lock:
                self._correlation_waiters.pop(cid, None)
            raise

        if cancel_event is None:
            try:
                return reply_future.result(timeout=timeout)
            except FutureTimeoutError as exc:
                with self._lock:
                    self._correlation_waiters.pop(cid, None)
                raise BinduTimeoutError(
                    f"Timed out waiting for {reply_type} (correlation_id={cid})"
                ) from exc

        done_event = threading.Event()
        reply_future.add_done_callback(lambda _f: done_event.set())
        end_time = time.monotonic() + timeout
        while not done_event.is_set():
            if cancel_event.is_set():
                with self._lock:
                    self._correlation_waiters.pop(cid, None)
                raise BinduProtocolError("request_reply aborted by caller", "ABORTED")
            remaining = end_time - time.monotonic()
            if remaining <= 0:
                with self._lock:
                    self._correlation_waiters.pop(cid, None)
                raise BinduTimeoutError(
                    f"Timed out waiting for {reply_type} (correlation_id={cid})"
                )
            done_event.wait(timeout=min(0.05, remaining))
        return reply_future.result()

    def query_sql(
        self,
        sql: str,
        args: list[Any] | None = None,
        *,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        """Executes a read-only SQL query against Bindu's REST Query API (/api/v1/messages/sql)."""
        if not self.query_url:
            raise BinduProtocolError("query_url is not configured", "NO_QUERY_URL")

        parsed = urllib.parse.urlparse(self.query_url)
        is_https = parsed.scheme == "https"
        payload = json.dumps({"sql": sql, "args": [] if args is None else list(args)}).encode("utf-8")
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Content-Length": str(len(payload)),
        }
        if self.username:
            creds = f"{self.username}:{self.password}".encode("utf-8")
            headers["Authorization"] = f"Basic {base64.b64encode(creds).decode('ascii')}"

        req = urllib.request.Request(self.query_url, data=payload, headers=headers, method="POST")
        ssl_ctx = (
            _build_ssl_context(
                ca_cert=self.ca_cert,
                verify_tls=self.verify_tls,
                client_cert=self.client_cert,
                client_key=self.client_key,
            )
            if is_https
            else None
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            raise BinduProtocolError(f"SQL query failed HTTP {exc.code}: {raw}", "SQL_HTTP_ERROR") from exc

        try:
            return json.loads(raw)
        except Exception as exc:
            raise BinduProtocolError(f"Invalid JSON from SQL query API: {exc}", "INVALID_JSON") from exc

    def disconnect(self) -> None:
        """Cleanly disconnects from the MQTT broker and cancels reconnect/waiters."""
        with self._lock:
            self._closing = True
            self._stop_reconnect.set()
            sock = self._socket
            was_connected = self._connected
            self._connected = False
            waiters = list(self._correlation_waiters.values())
            self._correlation_waiters.clear()
            reader = self._reader_thread
            executor = self._callback_executor
            cb_tid = self._callback_thread_id
            self._reader_thread = None
            self._ping_thread = None
            self._reconnect_thread = None
            self._callback_executor = None
            self._callback_thread_id = None

        if sock is not None and was_connected:
            with self._write_lock:
                self._outbox.extend(encode_disconnect())
            self._wake_io()
            # Brief yield so the I/O thread can flush DISCONNECT before closing
            if reader is not None and reader.is_alive() and threading.current_thread() is not reader:
                time.sleep(0.01)

        self._stop_threads.set()
        self._wake_io()

        for waiter in waiters:
            fut = waiter["future"]
            if not fut.done():
                fut.set_exception(BinduProtocolError("Client disconnected", "DISCONNECTED"))

        self._reject_in_flight_acks(BinduProtocolError("Client disconnected", "DISCONNECTED"))

        if reader is not None and reader.is_alive() and threading.current_thread() is not reader:
            reader.join(timeout=2.0)

        if executor is not None:
            in_cb = threading.get_ident() == cb_tid
            executor.shutdown(wait=not in_cb)


class AsyncBinduClient:
    """Asyncio adapter over BinduClient for FastAPI, Starlette, and async Python agents.

    Shares one persistent, thread-safe MQTTS connection across concurrent async tasks.
    """

    def __init__(self, **kwargs: Any) -> None:
        self._sync = BinduClient(**kwargs)
        self._handler_wrappers: dict[Callable[..., Any], Callable[[dict[str, Any], str], Any]] = {}

    @property
    def sync_client(self) -> BinduClient:
        return self._sync

    @property
    def is_connected(self) -> bool:
        return self._sync.is_connected

    async def __aenter__(self) -> "AsyncBinduClient":
        await self.connect()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        await self.disconnect()

    def on(self, event: str, listener: Callable[..., Any]) -> Callable[[], None]:
        return self._sync.on(event, listener)

    def off(self, event: str, listener: Callable[..., Any] | None = None) -> None:
        self._sync.off(event, listener)

    def build_envelope(self, message_type: str, fields: dict[str, Any] | None = None, **kwargs: Any) -> dict[str, Any]:
        return self._sync.build_envelope(message_type, fields, **kwargs)

    async def connect(self) -> None:
        await asyncio.to_thread(self._sync.connect)

    async def disconnect(self) -> None:
        await asyncio.to_thread(self._sync.disconnect)

    async def publish_event(
        self,
        message_type: str,
        fields: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self._sync.publish_event, message_type, fields, **kwargs)

    async def subscribe(
        self,
        topic: str,
        handler: Callable[[dict[str, Any], str], Any],
        *,
        qos: int = 1,
        ack_timeout: float = 10.0,
    ) -> Callable[[], Any]:
        loop = asyncio.get_running_loop()
        if inspect.iscoroutinefunction(handler):

            def wrapped(env: dict[str, Any], t: str) -> None:
                asyncio.run_coroutine_threadsafe(handler(env, t), loop)

            self._handler_wrappers[handler] = wrapped
            target_handler: Callable[[dict[str, Any], str], Any] = wrapped
        else:
            target_handler = handler

        sync_unsub = await asyncio.to_thread(
            self._sync.subscribe,
            topic,
            target_handler,
            qos=qos,
            ack_timeout=ack_timeout,
        )

        async def async_unsub() -> None:
            await asyncio.to_thread(sync_unsub)

        return async_unsub

    async def unsubscribe(
        self,
        topic: str,
        handler: Callable[[dict[str, Any], str], Any] | None = None,
        *,
        ack_timeout: float = 10.0,
    ) -> None:
        target = self._handler_wrappers.get(handler, handler) if handler is not None else None
        await asyncio.to_thread(self._sync.unsubscribe, topic, target, ack_timeout=ack_timeout)

    async def request_reply(
        self,
        message_type: str,
        fields: dict[str, Any] | None = None,
        reply_type: str = "",
        **kwargs: Any,
    ) -> dict[str, Any]:
        cancel_event = kwargs.pop("cancel_event", None) or threading.Event()
        try:
            return await asyncio.to_thread(
                self._sync.request_reply,
                message_type,
                fields,
                reply_type,
                cancel_event=cancel_event,
                **kwargs,
            )
        except asyncio.CancelledError:
            cancel_event.set()
            raise

    async def query_sql(
        self,
        sql: str,
        args: list[Any] | None = None,
        *,
        timeout: float = 30.0,
    ) -> dict[str, Any]:
        return await asyncio.to_thread(self._sync.query_sql, sql, args, timeout=timeout)
