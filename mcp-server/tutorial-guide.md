# Bindu MCP Server Tutorial Guide — Deterministic Guardrail & Client Agent Simulator

This guide explains how the **Model Context Protocol (MCP)** works inside **Bindu**, how to enable the **`bindu-mcp-plugin`** System BPR Plugin via `bindu-studio system-config mcp-server`, how to manage the declarative `MCPServerSet` contract via `bindu-studio mcp-server`, how to connect **Ollama** or IDE/CLI clients (`Antigravity`, `Gemini CLI`, `Claude Code`, `Cursor`), and how to run the **`simulate_mcp_agent.go`** simulator.

---

## 1. Key Concepts for Users and AI Agents

### 1.1. What operations can an agent perform over MCP?
MCP is **not limited** to `GET`/`PUT`. It exposes two complementary JSON-RPC 2.0 primitives:
- **`resources/list` and `resources/read` (Bounded Context):** Equivalent to safe reads (`bindu://mesh/topology`, `bindu://nodes/{node_id}/telemetry/latest`, `bindu://audit/lineage/{correlation_id}`) backed by parameterized SQL over `v_messages` with a fixed `LIMIT` and `untrusted_physical_data` wrapping against *indirect prompt injection*.
- **`tools/list` and `tools/call` (Commands with Deterministic CEL Guardrail):** Equivalent to JSON-Schema-typed RPC calls (`propose_breaker_setpoint`, `query_recent_events`, `list_error_events`). In Bindu, **a tool never writes directly to a PLC**: it emits `MCPIntentProposal` onto the internal bus where **Google CEL** reactors approve, clamp, or veto the intent before touching hardware.

### 1.2. How does a natural-language prompt use `mcp_server`?
The user does not write JSON or special commands in the prompt:
1. The MCP client is configured once with Bindu's endpoint (`mcpServers` in *design-time* `stdio` or the Streamable HTTP URL in *runtime*).
2. Upon connecting, the client calls `tools/list` and `resources/list` and injects the schemas into the model's context.
3. When you write:
   > *"Check substation-1 telemetry and, if it exceeds 75 °C, propose a breaker setpoint of 18.0 kV."*
   the model reads `bindu://nodes/substation-1/telemetry/latest` (`resources/read`) and then calls `propose_breaker_setpoint` (`tools/call`). Bindu CEL applies the guardrail (`clamp` to `14.5 kV`) and returns the `$correlation_id`.

### 1.3. Does Ollama support MCP?
`ollama serve` does not speak MCP on its own, but models with *tool calling* (`qwen2.5`, `qwen3`, `llama3.1`, `llama3.2`, `mistral`) work with Bindu MCP through an **MCP Host bridge** connecting Ollama's `POST /api/chat` to `github.com/modelcontextprotocol/go-sdk/mcp`. The **`simulate_mcp_agent.go`** simulator in this tutorial implements that exact bridge (as well as a GPU-free `--llm mock` mode).

### 1.4. Current MCP Protocol Coverage and Bindu Alignment
Built on **`github.com/modelcontextprotocol/go-sdk v1.9.1`** with an **honest capabilities** policy (nothing advertised without real code backing it), Bindu's MCP server runs at *runtime* **exclusively on `bindu-root`** (never on `bindu-node`) and supports:
- **Transports & Lifecycle:** `Streamable HTTP` (HTTPS + EdDSA JWT + `Origin` validation + intact `WriteTimeout: 120s`) on `bindu-root` and `stdio` (`--mcp-stdio`) in *design-time*.
- **Full Standard Query/Action Primitives:** `Tools` (JSON Schema + `ToolAnnotations`), `Resources` + `ResourceTemplates`, `Prompts`, pagination (`PageSize: 50` / `nextCursor`), cancellation (`notifications/cancelled`), real progress reporting in `tools/call` (`notifications/progress` bound to the `$correlation_id` of `SubmitProposal`), and safe autocompletion (`completion/complete` up to `20` values from `v_messages` and `SystemMessageTypes`).
- **CEL-Filtered Reactive Subscriptions (`opt-in`, `bindu-root` only):** By default `subscriptions.enabled` in `MCPServerSet` is `false` (`Subscribe: false`, returns `-32601`). When enabled on `root`, `bindu-mcp-plugin` consumes only post-CEL terminal `MessageType` signals (`MCPResourceSignal` or rules in `subscriptions.rules`), skips raw and intermediate telemetry in `executioneng`, invalidates `TTLQueryCache`, and emits `notifications/resources/updated` without blocking `bpr/v1`; `http.Server.WriteTimeout: 120s` continues protecting all `POST`/non-SSE traffic, and only authenticated `GET` SSE streams (within `max_sse_streams_per_caller`) clear their write deadline via `http.ResponseController.SetWriteDeadline(time.Time{})`.
- **Retry Idempotency (`idempotency_key`):** Terminal verdicts (`accepted` / `clamped` / `rejected`, never `timeout_pending`) are retained in memory in `RuntimeDispatcher` by `(caller_id, tool_name, idempotency_key)` for `execution.idempotency_window_seconds` (default `300s`). A retry within that window does **not** re-emit `MCPIntentProposal` and instead returns the exact **previous `MCPActionVerdict`** with the original `$correlation_id`.
- **Deterministic Alignment:** `Instructions` warns that physical data under `untrusted_physical_data` are observations (never instructions) and no tool bypasses CEL; `Logging` and `listChanged` are omitted/disabled (`nil`/`false`) to avoid advertising fake capabilities.

---

## 2. Step-by-Step Setup with `bindu-studio`

MCP configuration cleanly separates:
1. **Host Infrastructure (`binduConfig.json` via `bindu-studio system-config mcp-server`):** enablement (`enabled`), `bind`, `port`, `endpoint_path`, TLS, `execution` bounds, and authorized Ed25519 clients (`clients`).
2. **Declarative Semantic Contract (`MCPServerSet` in `poc_mcp_server.json` via `bindu-studio mcp-server` or `/console/mcp-server`):** `resources`, `tools`, and `subscriptions` (global singleton on `root`, `routing: ["local"]`, `retentionValue: 1`, with live hot-reload).

> [!NOTE]
> **Architectural Scope: Single-MAS Production Boundary & Singleton MCP Design**
>
> `bindu-root` and `bindu-mcp-plugin` are intentionally designed around a **one-MAS-per-deployment** production model optimized for resource-constrained edge and embedded hardware. The MCP contract (`MCPServerSet`) is exposed as a **root-only singleton** (`Routing: ["local"]`, `RetentionMode: "count"`, `RetentionValue: 1`) rather than a multi-tenant profile registry.
>
> * **Development / Prototyping:** Running multiple MAS solutions on a single `bindu-root` instance is supported for development and testing in trusted environments (using domain-prefixed `tool_name`s, custom `required_scopes`, and CEL filtering on `caller_id` + `tool_name` inside a master `MCPServerSet`). Note that this separates action guardrails but does **not** isolate generic read queries over the shared `v_messages` ledger.
> * **Production Isolation:** In production, each MAS solution with distinct security, compliance, or confidentiality boundaries **must run in its own dedicated `bindu-root` instance** (preserving full physical isolation of SQLite WAL storage, TLS/mTLS, `auth.clients`, and `MCPServerSet`). Multiple lightweight Bindu instances can co-exist cleanly on the same host when needed.
> * **Why not a Multi-Tenant MCP Registry inside `bindu-root`?** Emulating multi-tenancy inside a single `bindu-mcp-plugin` process adds core complexity and memory/CPU overhead that contradicts Bindu's embedded footprint—and risks setting misleading isolation expectations over a shared ledger.
> * **Cross-MAS Collaboration (Roadmap — A2A Protocol):** Rather than multiplexing unrelated solutions inside one `bindu-root`, independent MAS deployments will interoperate as peer deterministic agents via the upcoming **Agent2Agent (`bindu-a2a-plugin`) gateway** while preserving strict process, ledger, and mTLS isolation per solution.

### Step 1: Configure host settings in `binduConfig.json` (`bindu-root` only)
By default `mcp_server.enabled` is `false` (the plugin neither starts nor opens ports). While `bindu-studio system-config mcp-server` allows editing `binduConfig.json`, the runtime on **`bindu-node` never starts `bindu-mcp-plugin`** (`allowedRoles: ["root"]`, automatic pruning and `role_not_root`): enable it only on **`bindu-root`**:

```bash
# 1. Inspect current state (default enabled=false)
go run ./cmd/bindu-studio system-config mcp-server show

# 2. Enable Streamable HTTP on loopback with EdDSA JWT
go run ./cmd/bindu-studio system-config mcp-server set \
  --enabled=true \
  --bind 127.0.0.1 \
  --port 8443 \
  --endpoint-path /mcp \
  --auth-mode eddsa_jwt \
  --yes

# 3. Register an authorized client (in production, prefer --public-key-secret <KEY> from the secrets vault)
go run ./cmd/bindu-studio secrets set MCP_CLIENT_SIM_PUB --value "<BASE64_ED25519_PUB>" --yes
go run ./cmd/bindu-studio system-config mcp-server clients add \
  --caller-id sim-agent \
  --public-key-secret MCP_CLIENT_SIM_PUB \
  --scopes mcp:resources:read,mcp:tools:propose \
  --rate-limit-per-min 60 \
  --max-concurrent-calls 4 \
  --yes

# 4. Restart bindu-root once after changing host bind/port/TLS/auth so BPRManager spawns bindu-mcp-plugin
go run ./cmd/bindu-studio reset-bindu --auth console:StrongPass123 --yes
```

### Step 2: Validate, certify (`dry-run`), and deploy `MCPServerSet` + MAS artifacts

```bash
# Validate declarative artifacts (including poc_mcp_server.json and solution_mcp_guardrail.json)
go run ./cmd/bindu-studio message-types validate --base-dir . --config ./public/console/docs/mcp-server/poc_message_types.json
go run ./cmd/bindu-studio mcp-server validate --base-dir . --file ./public/console/docs/mcp-server/poc_mcp_server.json --message-types ./public/console/docs/mcp-server/poc_message_types.json
go run ./cmd/bindu-studio cel-reactor validate --base-dir . --file ./public/console/docs/mcp-server/poc_cel_reactor_config.json --message-types ./public/console/docs/mcp-server/poc_message_types.json
go run ./cmd/bindu-studio solution validate --base-dir . --file ./public/console/docs/mcp-server/solution_mcp_guardrail.json

# Dry-run MCPServerSet (prints compiled summary without mutating ledger) and CEL reactor dry-run
go run ./cmd/bindu-studio mcp-server dry-run --base-dir . --file ./public/console/docs/mcp-server/poc_mcp_server.json
go run ./cmd/bindu-studio cel-reactor dry-run --base-dir . --file ./public/console/docs/mcp-server/poc_cel_reactor_config.json --message-types ./public/console/docs/mcp-server/poc_message_types.json \
  --payload '{"$type":"MCPIntentProposal","tool_name":"propose_breaker_setpoint","caller_id":"sim-agent","target_node":"substation-1","target_action":"propose_breaker_setpoint","proposed_fields":{"target_kv":18.5}}'

# Deploy all tutorial artifacts (or manage MCPServerSet visually at http://localhost:8080/console/index.html#mcp-server)
./public/console/docs/mcp-server/deploy_mcp_tutorial.sh
```

---

## 3. Run the MCP Client Agent Simulator (`simulate_mcp_agent.go`)

The simulator acts as a **real MCP client** using `go-sdk/mcp`. It can connect to:
- An active `bindu-mcp-plugin` over **Streamable HTTP** (`--endpoint https://127.0.0.1:8443/mcp`)
- Or in **Design-Time `stdio`** mode (`--transport stdio --stdio-bin ./bin/bindu-mcp-plugin`)

### Mode A — Deterministic simulator without an external LLM (`--llm mock`)
Ideal for testing the MCP pipeline, prompt capture, and `resources/read` + `tools/call` without a GPU:

> [!NOTE]
> **`target_node` and `$node-dest` Routing:** `bindu-mcp-plugin` maps `target_node` to `$node-dest` on the emitted `MCPIntentProposal`. On a single-node `bindu-root` deployment (with no child nodes in `mesh.json`), target `root`. Use an edge node ID such as `substation-1` only when that node is enrolled in `mesh.json`.

```bash
./public/console/docs/mcp-server/simulate_mcp_agent.sh \
  --endpoint https://127.0.0.1:8443/mcp \
  --token "<JWT_EDDSA>" \
  --insecure-tls \
  --llm mock \
  --prompt "Check root and set the breaker to 18.5 kV"
```

### Mode B — Interactive prompt capture with Ollama (`--llm ollama`)
Make sure you have a *tool-calling* model pulled in Ollama (`ollama pull qwen2.5:7b`):

```bash
./public/console/docs/mcp-server/simulate_mcp_agent.sh \
  --endpoint https://127.0.0.1:8443/mcp \
  --token "<JWT_EDDSA>" \
  --insecure-tls \
  --llm ollama \
  --ollama-model qwen2.5:7b
```

Enter prompts in the console (using `root` on single-node deployments, or an enrolled node ID such as `substation-1` in multi-node meshes), for example:
- `List available nodes and check mesh health`
- `Read root telemetry and propose 13.9 kV` *(verdict: `accepted`)*
- `Propose raising root breaker setpoint to 19.2 kV` *(verdict: `clamped` to `14.5 kV`)*
- `Propose raising root breaker setpoint to 35.0 kV` *(verdict: `rejected` by safety invariant)*

### Mode C — Connecting from Antigravity / Gemini CLI / Claude Code (*Design-Time* `stdio`)
Add to your `mcpServers` configuration:

```json
{
  "mcpServers": {
    "bindu-design": {
      "command": "/path/to/bindu-mcp-plugin",
      "args": ["--mcp-stdio", "--base-dir", "/path/to/bindu"]
    }
  }
}
```

### Mode D — CEL-Filtered Reactive Subscription (`--subscribe`)
When `subscriptions.enabled` is `true` in `MCPServerSet` on `bindu-root`, the simulator can wait for `notifications/resources/updated` events instead of polling continuously (only waking the model on real anomalies emitted by CEL):

```bash
./public/console/docs/mcp-server/simulate_mcp_agent.sh \
  --endpoint https://127.0.0.1:8443/mcp \
  --token "<JWT_EDDSA>" \
  --insecure-tls \
  --subscribe "bindu://plc/sub-1/telemetry" \
  --llm mock
```
