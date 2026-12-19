#!/usr/bin/env python3
"""Example Zero-Dependency Python Backend-for-Frontend (BFF) for Public Web Apps.

- Keeps ONE authenticated MQTTS connection to Bindu Root using an 'application' user.
- Never exposes Bindu MQTT credentials, ports, or ca.crt to browser visitors.
- Isolates each visitor's WebCaseReply strictly by case_id / $correlation_id.
"""

from __future__ import annotations

import json
import os
import signal
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# Allow running directly from examples/ without prior pip install
SDK_ROOT = Path(__file__).resolve().parent.parent
if str(SDK_ROOT) not in sys.path:
    sys.path.insert(0, str(SDK_ROOT))

from bindu_client import BinduClient, BinduTimeoutError  # noqa: E402

BINDU_HOST = os.environ.get("BINDU_HOST", "127.0.0.1")
BINDU_MQTTS_PORT = int(os.environ.get("BINDU_MQTTS_PORT", "8883"))
BINDU_CA_PATH = os.environ.get("BINDU_CA_PATH", "./ca.crt")
BINDU_USER = os.environ.get("BINDU_USER", "web-trybindu")
BINDU_PASS = os.environ.get("BINDU_PASS", "")
HTTP_PORT = int(os.environ.get("PORT", "3000"))


def make_handler(bindu: BinduClient) -> type[BaseHTTPRequestHandler]:
    class BFFHandler(BaseHTTPRequestHandler):
        def _send_json(self, status: int, body: dict) -> None:
            raw = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self) -> None:  # noqa: N802
            if self.path != "/api/case":
                self._send_json(404, {"error": "Not found"})
                return

            length = int(self.headers.get("Content-Length", "0"))
            raw_body = self.rfile.read(length)
            try:
                body = json.loads(raw_body.decode("utf-8"))
            except Exception:
                self._send_json(400, {"error": "Invalid JSON body"})
                return

            try:
                # Each HTTP request gets an isolated correlation_id/case_id.
                # Only the reply matching this request's case_id is returned to this visitor.
                reply = bindu.request_reply(
                    "WebCase",
                    {"text": str(body.get("text", "")), "source": "public-web"},
                    "WebCaseReply",
                    correlation_field="case_id",
                    timeout=45.0,
                )
                self._send_json(
                    200,
                    {
                        "case_id": reply.get("$correlation_id") or (reply.get("fields") or {}).get("case_id"),
                        "reply": reply.get("fields"),
                    },
                )
            except BinduTimeoutError as exc:
                self._send_json(504, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001
                self._send_json(502, {"error": str(exc)})

        def do_GET(self) -> None:  # noqa: N802
            self._send_json(404, {"error": "Not found"})

    return BFFHandler


def main() -> None:
    bindu = BinduClient(
        host=BINDU_HOST,
        port=BINDU_MQTTS_PORT,
        ca_cert_path=BINDU_CA_PATH,
        username=BINDU_USER,
        password=BINDU_PASS,
        producer=BINDU_USER,
        group="defaultGroup",
    )
    bindu.on("error", lambda err: print(f"[bindu] error: {err}", file=sys.stderr))
    bindu.connect()
    print(f"[bindu] connected over MQTTS to {BINDU_HOST}:{BINDU_MQTTS_PORT}")

    server = ThreadingHTTPServer(("127.0.0.1", HTTP_PORT), make_handler(bindu))
    print(f"[bff] listening on http://127.0.0.1:{HTTP_PORT}")

    def shutdown(_signum: int, _frame: object) -> None:
        server.shutdown()
        bindu.disconnect()
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    try:
        server.serve_forever()
    finally:
        server.server_close()
        bindu.disconnect()


if __name__ == "__main__":
    main()
