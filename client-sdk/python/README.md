# Bindu Web Backend-for-Frontend (BFF) & Service SDK for Python

Zero-dependency **Python (>= 3.9)** Leaf Client SDK for integrating public web applications (FastAPI, Flask, Django, stdlib HTTP), backend microservices, and AI agents with Bindu over **MQTTS (TLS)** and **HTTPS SQL Query**.

---

## Structure

```text
python/
├── pyproject.toml
├── bindu_client/
│   ├── __init__.py
│   ├── client.py                  # BinduClient (thread-safe sync) + AsyncBinduClient (asyncio)
│   └── mqtt_wire.py               # Zero-dependency MQTT 3.1.1 wire codec
├── examples/
│   └── bff_server_example.py      # Ready-to-run HTTP BFF server isolating WebCaseReply per request
├── tests/
│   └── test_bindu_client.py       # Unit + real TLS/mTLS integration test suite (unittest)
└── README.md
```

No `pip install` of third-party packages is required—you can either `pip install -e .` or copy `bindu_client/` directly into your project.

---

## Quick Start (Synchronous / Flask / Django / Scripts)

```python
import os
from bindu_client import BinduClient

bindu = BinduClient(
    host="127.0.0.1",
    port=8883,  # or 1885 depending on your Bindu installation
    ca_cert_path="./ca.crt",
    username="web-trybindu",
    password=os.environ["BINDU_WEB_PASSWORD"],
    producer="web-trybindu",
    group="defaultGroup",
    query_url="https://127.0.0.1:8444/api/v1/messages/sql",
)

bindu.connect()

# Isolated request/reply for a single web visitor
reply = bindu.request_reply(
    "WebCase",
    {"text": "Cold room temperature rising at night"},
    "WebCaseReply",
    correlation_field="case_id",
    timeout=45.0,
)

print(reply["fields"])
bindu.disconnect()
```

Or using a context manager:

```python
with BinduClient(host="127.0.0.1", port=8883, ca_cert_path="./ca.crt", username="web-trybindu", password="...") as bindu:
    bindu.publish_event("WebCase", {"text": "Sensor check"})
```

---

## Quick Start (`asyncio` / FastAPI)

```python
from bindu_client import AsyncBinduClient

async with AsyncBinduClient(
    host="127.0.0.1",
    port=8883,
    ca_cert_path="./ca.crt",
    username="web-trybindu",
    password="...",
    query_url="https://127.0.0.1:8444/api/v1/messages/sql",
) as bindu:
    reply = await bindu.request_reply(
        "WebCase",
        {"text": "Cold room temperature rising at night"},
        "WebCaseReply",
        correlation_field="case_id",
        timeout=45.0,
    )
    rows = await bindu.query_sql('SELECT "$id", "$when", fields FROM v_messages WHERE "$type"=? LIMIT 5', ["WebCase"])
```

Run the included BFF example:
```bash
BINDU_CA_PATH=./ca.crt BINDU_PASS="..." python3 examples/bff_server_example.py
```

---

## API Reference

### `BinduClient(**options)`
| Parameter | Type | Default | Description |
|---|---|---|---|
| `host` | `str` | `'127.0.0.1'` | Bindu Root or Node hostname or IP |
| `port` | `int` | `8883` | MQTTS port (`8883` standard, `1885` in some setups) |
| `ca_cert` | `bytes \| str \| Path \| None` | `None` | Cluster CA PEM content or path for TLS verification |
| `ca_cert_path` | `str \| Path \| None` | `None` | Path to cluster CA PEM file (`ca.crt`) |
| `username` | `str` | `''` | Bindu `application` (or `admin`) username |
| `password` | `str` | `''` | Account password |
| `producer` | `str \| None` | `web-bff-<hex>` | Default `$producer` stamped on outbound SEPN envelopes |
| `client_id` | `str \| None` | `producer` | MQTT client identifier |
| `group` | `str` | `'defaultGroup'` | Default `$group` stamped on outbound SEPN envelopes |
| `keep_alive_sec` | `int` | `30` | MQTT `PINGREQ` keepalive interval in seconds |
| `connect_timeout_sec` | `float` | `15.0` | TCP/TLS + `CONNACK` timeout in seconds |
| `reconnect_sec` | `float` | `2.0` | Delay before automatic reconnect on unexpected socket drop |
| `auto_reconnect` | `bool` | `True` | Automatically reconnect and re-subscribe on disconnect |
| `verify_tls` | `bool` | `True` | Verify TLS server certificate against CA |
| `tls_server_hostname` | `str \| None` | `None` | Optional SNI / hostname override for TLS verification |
| `client_cert` / `client_key` | `bytes \| str \| Path \| None` | `None` | Optional client certificate & private key for mTLS |
| `query_url` | `str` | `''` | Optional `https://.../api/v1/messages/sql` endpoint for `query_sql` |

### `client.connect()` / `client.disconnect()`
Establishes (or cleanly closes) the TLS MQTT 3.1.1 connection. On unexpected drop when `auto_reconnect=True`, all registered topic subscriptions are automatically re-subscribed upon reconnection.

### `client.publish_event(message_type, fields=None, *, qos=1, topic='bindu/in', ack_timeout=10.0, **envelope_opts)`
Builds a canonical SEPN envelope (`$id`, `$type`, `$producer`, `$when`, `$group`, optional `$correlation_id`, `$causation_id`, `$where` / `location`) and publishes it to `bindu/in` (QoS 1 by default, awaiting `PUBACK`).

### `client.subscribe(topic, handler, *, qos=1, ack_timeout=10.0)`
Validates Bindu's strict **3-level topic contract** (`$type/$group/$producer`, forbidding `#`) and registers `handler(envelope, topic)` on a dedicated non-blocking callback dispatcher. Returns an `unsubscribe()` callable.

### `client.request_reply(message_type, fields=None, reply_type='', *, reply_topic=None, correlation_id=None, correlation_field=None, timeout=45.0, match=None, cancel_event=None, **envelope_opts)`
Executes a correlated request/reply transaction over MQTTS:
1. Ensures a single shared subscription to `f"{reply_type}/+/+"` (or `reply_topic`).
2. Assigns a unique `correlation_id` (and populates `fields[correlation_field]` if specified).
3. Publishes `message_type` to `bindu/in`.
4. Resolves with the matching reply envelope (`$correlation_id == correlation_id`, `fields[correlation_field] == correlation_id`, or custom `match(envelope, topic)`).
5. Cleans up waiters on completion, `timeout`, `disconnect()`, or `cancel_event`.

### `client.query_sql(sql, args=None, *, timeout=30.0)`
Executes a parameterized read-only SQL query against Bindu's `/api/v1/messages/sql` endpoint over HTTPS with `ca_cert` verification and Basic Auth.

### `client.on(event, listener)` / `client.off(event, listener=None)`
Subscribes to client lifecycle and stream events: `'connected'`, `'disconnected'`, `'reconnecting'`, `'message'`, and `'error'`.

### `AsyncBinduClient(**options)`
Asyncio wrapper exposing `await connect()`, `await disconnect()`, `await publish_event(...)`, `await subscribe(...)` (accepts both `async def` and sync handlers), `await unsubscribe(...)`, `await request_reply(...)` (cancels cleanly on `asyncio.CancelledError`), and `await query_sql(...)`.

---

## Running the Test Suite

Requires Python `>= 3.9` and `openssl` (for ephemeral test CA/server/client certificates):

```bash
cd public/console/docs/client-sdk/python
python3 -m unittest discover -s tests -v
```
