# Bindu Leaf Client SDK (`client-sdk`)

Zero-dependency Leaf Client SDKs for **Node.js (>= 18)** and **Python (>= 3.9)** to integrate public web applications (Backend-for-Frontend), backend microservices, edge services, and AI agents with Bindu over **MQTTS (TLS)** and **HTTPS SQL Query**.

---

## Structure

```text
client-sdk/
├── nodejs/                        # Zero-dependency Node.js (>= 18) SDK
│   ├── BinduClient.js             # Canonical Node.js Leaf Client (MQTTS + REST SQL)
│   ├── mqtt_wire.js               # Zero-dependency MQTT 3.1.1 wire codec
│   ├── examples/
│   │   └── bff-server-example.js  # Ready-to-run HTTP BFF server
│   ├── test/
│   │   └── bindu_client.test.js   # Unit + real TLS integration tests (node --test)
│   └── README.md
├── python/                        # Zero-dependency Python (>= 3.9) SDK
│   ├── pyproject.toml
│   ├── bindu_client/
│   │   ├── client.py              # BinduClient (sync/thread-safe) + AsyncBinduClient (asyncio)
│   │   └── mqtt_wire.py           # Zero-dependency MQTT 3.1.1 wire codec
│   ├── examples/
│   │   └── bff_server_example.py  # Ready-to-run ThreadingHTTPServer BFF example
│   ├── tests/
│   │   └── test_bindu_client.py   # Unit + real TLS integration tests (unittest)
│   └── README.md
└── README.md                      # This multi-language overview
```

---

## Why a Server-Side BFF Leaf Client?

When building a **public multi-user web application** (such as an intake portal where anonymous visitors submit cases and receive AI-assisted replies), connecting end-user browsers directly to the Bindu MQTT broker introduces two risks:
1. **Credential Exposure:** MQTT credentials would be embedded in browser JavaScript.
2. **Cross-User Reply Visibility:** Bindu's MQTT broker authorizes subscriptions by **`MessageType` category** (not per `case_id`), so any browser client subscribed to `WebCaseReply/+/+` could see replies belonging to other visitors.

Running **`BinduClient`** inside your **Node.js** or **Python** backend solves both without any broker or `authhook` changes:

```mermaid
flowchart LR
    B1["Visitor A Browser"] -- "HTTPS POST /api/case" --> BFF["Backend Server (Node.js or Python BinduClient)"]
    B2["Visitor B Browser"] -- "HTTPS POST /api/case" --> BFF
    BFF -- "Single MQTTS (TLS) Connection\nUser: web-trybindu (application)\nbindu/in + WebCaseReply/+/+" --> Root["Bindu Root (Port 8883 / 1885)"]
```

- **Zero changes to Bindu Core:** The broker keeps its standard category-based ACLs and 3-level topic contract (`$type/$group/$producer`).
- **Strict per-visitor isolation:** `requestReply()` / `request_reply()` tags each request with a unique `$correlation_id` (and optional `fields.case_id`) and resolves **only** the matching reply to the HTTP session that originated it.
- **Zero third-party dependencies:** Both SDKs rely exclusively on language standard libraries (`tls`/`https`/`crypto` in Node.js; `ssl`/`socket`/`urllib` in Python).

---

## Choosing a Language Runtime

| Runtime | Entrypoint | Sync / Async | Guide |
|---|---|---|---|
| **Node.js (>= 18)** | `BinduClient` (`nodejs/index.js`) | Promise / `async-await` | [`nodejs/README.md`](./nodejs/README.md) |
| **Python (>= 3.9)** | `BinduClient` & `AsyncBinduClient` (`python/bindu_client`) | Thread-safe sync + `asyncio` adapter | [`python/README.md`](./python/README.md) |

---

## Running Both Test Suites

Requires `openssl` (for ephemeral test CA/server/client certificates):

```bash
# Node.js (>= 18)
cd public/console/docs/client-sdk/nodejs
npm test

# Python (>= 3.9)
cd public/console/docs/client-sdk/python
python3 -m unittest discover -s tests -v
```
