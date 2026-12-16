# Bindu Web Backend-for-Frontend (BFF) SDK for Node.js

Zero-dependency **Node.js (>= 18)** Leaf Client SDK for integrating public web applications, REST gateways, and Node.js backend services with Bindu over **MQTTS (TLS)** and **HTTPS SQL Query**.

---

## Why a Node.js BFF Client (`BinduClient.js`)?

When building a **public multi-user web application** (for example, an open diagnostic/intake form where anonymous visitors submit cases and receive AI-assisted replies), connecting end-user browsers directly to the Bindu MQTT broker introduces two risks:
1. **Credential Exposure:** MQTT credentials would be embedded in browser JavaScript.
2. **Cross-User Reply Visibility:** Bindu's MQTT broker authorizes subscriptions by **`MessageType` category** (not per `case_id`), so any browser client subscribed to `WebCaseReply/+/+` could see replies belonging to other visitors.

Using **`BinduClient.js` inside your Node.js backend** solves both without any broker or `authhook` changes:

```mermaid
flowchart LR
    B1["Visitor A Browser"] -- "HTTPS POST /api/case" --> BFF["Node.js Backend (BinduClient.js)"]
    B2["Visitor B Browser"] -- "HTTPS POST /api/case" --> BFF
    BFF -- "Single MQTTS (TLS) Connection\nUser: web-trybindu (application)\nbindu/in + WebCaseReply/+/+" --> Root["Bindu Root (Port 8883 / 1885)"]
```

- **Zero changes to Bindu Core:** The broker keeps its standard category-based ACLs and 3-level topic contract (`$type/$group/$producer`).
- **Strict per-visitor isolation:** `bindu.requestReply(...)` tags each request with a unique `$correlation_id` (and optional `fields.case_id`) and resolves **only** the matching `WebCaseReply` to the HTTP session that originated it.
- **Zero external npm dependencies:** Implemented on top of Node.js built-in `tls`, `https`, and `crypto` modules—ideal for air-gapped or minimal production deployments.

---

## Structure

```text
web-client-sdk/
├── package.json
├── index.js
├── BinduClient.js                 # Canonical Node.js Leaf Client (MQTTS + REST SQL)
├── mqtt_wire.js                   # Zero-dependency MQTT 3.1.1 wire codec
├── examples/
│   └── bff-server-example.js      # Ready-to-run HTTP BFF server isolating WebCaseReply per request
├── test/
│   └── bindu_client.test.js       # Unit + real TLS integration test suite (node --test)
└── README.md
```

---

## Quick Start

```js
const fs = require('fs');
const { BinduClient } = require('./index');

const bindu = new BinduClient({
  host: '127.0.0.1',
  port: 8883, // or 1885 depending on your Bindu installation
  caCert: fs.readFileSync('./ca.crt'),
  username: 'web-trybindu',
  password: process.env.BINDU_WEB_PASSWORD,
  producer: 'web-trybindu',
  group: 'defaultGroup',
  queryUrl: 'https://127.0.0.1:8444/api/v1/messages/sql',
});

await bindu.connect();

// Isolated request/reply for a single web visitor
const reply = await bindu.requestReply(
  'WebCase',
  { text: 'Cold room temperature rising at night' },
  'WebCaseReply',
  { correlationField: 'case_id', timeoutMs: 45000 }
);

console.log(reply.fields);
```

Run the included BFF example:
```bash
BINDU_CA_PATH=./ca.crt BINDU_PASS="..." node examples/bff-server-example.js
```

---

## API Reference

### `new BinduClient(options)`
| Option | Type | Default | Description |
|---|---|---|---|
| `host` | `string` | `'127.0.0.1'` | Bindu Root hostname or IP |
| `port` | `number` | `8883` | MQTTS port (`8883` standard, `1885` in some setups) |
| `caCert` | `Buffer \| string` | `undefined` | Cluster CA PEM certificate (`ca.crt`) for TLS verification |
| `username` | `string` | `''` | Bindu `application` (or `admin`) username |
| `password` | `string` | `''` | Account password |
| `producer` | `string` | `web-bff-<hex>` | Default `$producer` stamped on outbound SEPN envelopes |
| `group` | `string` | `'defaultGroup'` | Default `$group` stamped on outbound SEPN envelopes |
| `keepAliveSec` | `number` | `30` | MQTT `PINGREQ` keepalive interval in seconds |
| `reconnectMs` | `number` | `2000` | Delay before automatic reconnect on unexpected socket drop |
| `autoReconnect` | `boolean` | `true` | Automatically reconnect and re-subscribe on disconnect |
| `queryUrl` | `string` | `''` | Optional `https://.../api/v1/messages/sql` endpoint for `querySQL` |

### `await client.connect()` / `await client.disconnect()`
Establishes (or cleanly closes) the TLS MQTT 3.1.1 connection. On reconnect, all registered topic subscriptions are automatically re-subscribed.

### `await client.publishEvent(messageType, fields, opts)`
Builds a canonical SEPN envelope (`$id`, `$type`, `$producer`, `$when`, `$group`, optional `$correlation_id`, `$causation_id`, `$where`) and publishes it to `bindu/in` (QoS 1 by default, awaiting `PUBACK`).

### `await client.subscribe(topic, handler, opts)`
Validates Bindu's strict **3-level topic contract** (`$type/$group/$producer`, forbidding `#`) and registers `handler(envelope, topic)`. Returns an async `unsubscribe()` function.

### `await client.requestReply(messageType, fields, replyType, opts)`
Executes a correlated request/reply transaction over MQTTS:
1. Ensures a single shared subscription to `${replyType}/+/+` (or `opts.replyTopic`).
2. Assigns a unique `correlationId` (and populates `fields[opts.correlationField]` if specified).
3. Publishes `messageType` to `bindu/in`.
4. Resolves with the matching reply envelope (`$correlation_id === correlationId`, `fields[correlationField] === correlationId`, or custom `opts.match(envelope, topic)`).
5. Cleans up timers and waiters on `opts.timeoutMs` or `opts.signal` (`AbortSignal`).

### `await client.querySQL(sql, args)`
Executes a parameterized read-only SQL query against Bindu's `/api/v1/messages/sql` endpoint over HTTPS with `caCert` verification and Basic Auth.

---

## Production Server Security Notes

- **Unattended `bindu-root` startup:** Configure `BINDU_MASTER_KEY` in a `root`-owned `systemd` `EnvironmentFile` (`chmod 0600`) so `accessControlConfig.brs` stays encrypted with AES-GCM + PBKDF2-HMAC-SHA256 without interactive passphrase prompts on reboot.
- **Least privilege:** Create a dedicated `application` user (e.g. `web-trybindu`) for the Node.js BFF rather than `admin`.

---

## Running the Test Suite

Requires Node.js `>= 18` and `openssl` (for ephemeral test CA/server certificates):

```bash
cd public/console/docs/web-client-sdk
npm test
# or directly:
node --test test/*.test.js
```
