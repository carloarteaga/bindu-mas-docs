# System BPR Plugin: MCP Server (`bindu-mcp-plugin`) User Guide 🤖🛡️

Bindu isolates external AI protocol handling from core Go routines using **System BPR (Binary Process Reactor) Plugins**. **`bindu-mcp-plugin`** exposes Bindu's deterministic edge substrate to external AI models, coding assistants, and local SLMs via the **Model Context Protocol (MCP)** — enforcing *"AI Proposes, Math Acts"* through Google CEL guardrails and immutable SQLite WAL lineage (`$correlation_id`).

---

## 1. Overview & Architecture

### 1.1 Self-Provisioning & Conditional Activation
Like [`bindu-email-plugin`](./system_email_bpr_user_guide.md), `bindu-mcp-plugin` is a **root-only System BPR Plugin**:
* Packaged automatically inside `plugins.d/bpr/bindu-mcp-plugin/1.0.0/` for `root` distributions (any stale copy on `node` runtimes is automatically pruned).
* Conditionally launched **only on `root`** when `mcp_server.enabled` is `true` in `binduConfig.json`. When `mcp_server` is omitted or `enabled: false` (default), `bindu-root` skips spawning the process and opens zero MCP HTTP ports.
* Monitored natively via `MessageState` (`fields.system_plugins`) and the built-in `system_hardware_monitor` CEL watchdog.

### 1.2 Dual Operation Modes (*Runtime* vs. *Design-Time*)

| Mode | Invocation | Transport | Purpose |
|---|---|---|---|
| **Runtime (System BPR)** | Spawned automatically by `bindu-root` (`BINDU_PLUGIN_TOKEN` present) | **Streamable HTTP** over HTTPS (`mcp_server.bind:port/endpoint_path`), southbound `bpr/v1` (`stdin/stdout`) + `ctx.QueryReadOnly` | Exposes bounded `v_messages` **Resources** and CEL-guarded **Tools** (`MCPIntentProposal` -> `CELReactor` -> `MCPActionVerdict` / `ErrorEvent`). |
| **Design-Time (`stdio`)** | Launched by Antigravity, Gemini CLI, Claude Code, or Cursor with `--mcp-stdio` | **MCP `stdio`** (JSON-RPC 2.0 on `stdin/stdout`, logs strictly to `stderr`) | Exposes Studio validators (`validate_message_types`, `cel_reactor_validate`, `cel_reactor_dry_run`, `semantic_reactor_dry_run`, `solution_validate`) and read-only [`BINDU.md`](./BINDU.md). |

### 1.3 Zero Direct Database & Zero Direct Actuator Boundary
* `bindu-mcp-plugin` **never** opens SQLite files directly on disk (`data/`) and **never** writes directly to PLCs, Modbus TCP, or UHF RFID readers.
* **Resources** query `v_messages` strictly via Bindu's authenticated REST SQL API (`ctx.QueryReadOnly`) with parameterized queries, `LIMIT` caps (`<= 100`), short-TTL in-memory caching, and `untrusted_physical_data` wrapping against indirect prompt injection.
* **Tools** emit `MCPIntentProposal` through BPR `ctx.Emit`, returning only after a correlated `MCPActionVerdict` (`accepted`, `clamped`, `rejected`) or `ErrorEvent` arrives with matching `$correlation_id`.
* **Root-Only Runtime Boundary:** `bindu-mcp-plugin` never runs on edge `bindu-node` instances (`allowedRoles: ["root"]`, enforced in `bprplugins` and `runtime_helpers.go`).

> [!NOTE]
> **Architectural Scope: Single-MAS Production Boundary & Singleton MCP Design**
>
> `bindu-root` and `bindu-mcp-plugin` are intentionally designed around a **one-MAS-per-deployment** production model optimized for resource-constrained edge and embedded hardware. The MCP contract (`MCPServerSet`) is exposed as a **root-only singleton** (`Routing: ["local"]`, `RetentionMode: "count"`, `RetentionValue: 1`) rather than a multi-tenant profile registry.
>
> * **Development / Prototyping:** Running multiple MAS solutions on a single `bindu-root` instance is supported for development and testing in trusted environments (using domain-prefixed `tool_name`s, custom `required_scopes`, and CEL filtering on `caller_id` + `tool_name` inside a master `MCPServerSet`). Note that this separates action guardrails but does **not** isolate generic read queries over the shared `v_messages` ledger.
> * **Production Isolation:** In production, each MAS solution with distinct security, compliance, or confidentiality boundaries **must run in its own dedicated `bindu-root` instance** (preserving full physical isolation of SQLite WAL storage, TLS/mTLS, `auth.clients`, and `MCPServerSet`). Multiple lightweight Bindu instances can co-exist cleanly on the same host when needed.
> * **Why not a Multi-Tenant MCP Registry inside `bindu-root`?** Emulating multi-tenancy inside a single `bindu-mcp-plugin` process adds core complexity and memory/CPU overhead that contradicts Bindu's embedded footprint—and risks setting misleading isolation expectations over a shared ledger.
> * **Cross-MAS Collaboration (Roadmap — A2A Protocol):** Rather than multiplexing unrelated solutions inside one `bindu-root`, independent MAS deployments will interoperate as peer deterministic agents via the upcoming **Agent2Agent (`bindu-a2a-plugin`) gateway** while preserving strict process, ledger, and mTLS isolation per solution.

---

## 2. MCP Protocol Support Matrix & Alignment with Bindu

Built on the official **`github.com/modelcontextprotocol/go-sdk v1.9.1`** (supporting protocol revisions `2024-11-05` through `2026-07-28`), `bindu-mcp-plugin` strictly follows a **"no fake capabilities"** policy: `initialize` only advertises primitives backed by deterministic code in each mode.

### 2.1 Supported Standard Server Profile

| MCP Feature | Status | Behavior & Bindu Alignment |
|---|---|---|
| **Transports & Lifecycle** (`initialize`, `ping`, `server/discover`) | **Supported (100%)** | **Streamable HTTP** (`ModeRuntime`, `bindu-root` only) with TLS/mTLS, EdDSA JWT, `Origin` allowlist, `MaxRequestBodyBytes`, `PropagateRequestCancellation: true`, and `http.Server` `WriteTimeout: 120s` (selectively cleared per-request via `http.NewResponseController(w).SetWriteDeadline(time.Time{})` only on authenticated `GET` SSE streams within `max_sse_streams_per_caller`, keeping `120s` active on `POST` and rejected traffic); plus **`stdio`** (`--mcp-stdio`, `ModeDesign`). |
| **`Instructions` & Honest Capabilities** | **Supported (100%)** | Sends model `Instructions` explaining CEL admission guardrails and `untrusted_physical_data`; omits `Logging` (`nil`) and `Tools` when disabled; sets `ListChanged: false` and advertises `Subscribe: true` strictly in `ModeRuntime`/`ModeAll` when `mcp_server.subscriptions.enabled=true` on `root`. |
| **Tools** (`tools/list`, `tools/call`, JSON Schema, `ToolAnnotations`) | **Supported (100%)** | Read-only SQL query tools, CEL-guarded proposal tools (`MCPIntentProposal` -> `MCPActionVerdict` / `ErrorEvent`), and offline `bindu-studio` validators (`ModeDesign`). |
| **Resources & Templates** (`resources/list`, `resources/templates/list`, `resources/read`) | **Supported (Bounded Read)** | Read-only parameterized queries over `v_messages` via `ctx.QueryReadOnly` with `LIMIT <= 100`, `TTLQueryCache`, secret redaction, and `untrusted_physical_data` wrapping. |
| **Prompts** (`prompts/list`, `prompts/get`) | **Supported (100%)** | Structured triage/authoring prompts: `diagnose_node_incident`, `audit_rfid_discrepancy`, and (design-time) `author_cel_guardrail`. |
| **Pagination** (`PageSize: 50`, `nextCursor`) | **Supported (100%)** | Cursor-based pagination across `tools/list`, `resources/list`, `resources/templates/list`, and `prompts/list`. |
| **Progress Notifications** (`notifications/progress`) | **Supported (100%)** | Emits real milestones when the client supplies a `progressToken`: `0.25` (`MCPIntentProposal` emitted with `$correlation_id`), `0.75` (if reconciling `v_messages` on timeout), and `1.0` (verdict/status resolved). |
| **Cancellation** (`notifications/cancelled`) | **Supported (100%)** | Propagates cancellation into `SubmitProposal` (`<-ctx.Done()`) and HTTP request handlers (`PropagateRequestCancellation: true`). |
| **Resource Subscriptions** (`resources/subscribe`, `resources/unsubscribe`, `subscriptions/listen`, `notifications/resources/updated`) | **Supported (Opt-In `root`-Only)** | Disabled by default (`Subscribe: false`, returns `-32601`). When enabled on `root` (`mcp_server.subscriptions.enabled: true`), `bindu-mcp-plugin` consumes **only** terminal post-CEL `MessageType` signals (`MCPResourceSignal` and whitelisted `subscriptions.rules`), coalesces notifications non-blockingly, invalidates `TTLQueryCache`, enforces per-session/SSE-stream quotas, and preserves `http.Server.WriteTimeout: 120s` for `POST`/non-SSE traffic. Never advertised or enabled in `--mcp-stdio` or on `bindu-node`. |
| **Autocompletion** (`completion/complete`) | **Supported (100%)** | Scope-checked (`mcp:resources:read`), SQL-safe (`ValidateSafeIdentifier`), capped at `20` values (`Total`, `HasMore`) for prompt arguments and URI template parameters (`node_id`, `reader_id`, `device_id`, `correlation_id`, `window_minutes`, `input_type`, `output_type`). Disabled templates return empty results. |

### 2.2 Intentionally Disabled / Excluded Capabilities

To avoid misleading strict MCP clients (Claude, Gemini CLI, Antigravity, Cursor, Ollama hosts) or compromising Bindu's edge reliability:
* **Dynamic `listChanged` (`notifications/*/list_changed`):** Set to `false` because exposed tools, resources, and prompts are fixed per startup configuration.
* **`logging/setLevel` / `notifications/message`:** Capability intentionally omitted (`nil`; also deprecated toward MCP `2026-07-28` SEP-2577). Operational faults emit native Bindu `ErrorEvent` records.
* **Client-Initiated Primitives (`sampling/createMessage`, `elicitation/create`, `roots/list`):** Not used; Bindu's deterministic edge kernel never requests LLM inference back from an external client.

### 2.3 How MCP Aligns with Bindu's Architecture
1. **Bounded Context Compilation (`Resources` + `completion/complete`):** Exposes filtered `v_messages` state, causal lineage, and active node/device identifiers within strict row/byte budgets instead of raw DB dumps.
2. **Cognitive Admission Control ("AI Proposes, Math Acts"):** Every mutating `tools/call` becomes an `MCPIntentProposal` evaluated in sub-microsecond CEL memory, producing an immutable `$correlation_id` proof trail and deterministic `accepted` / `clamped` / `rejected` verdict.
3. **BPR Process Isolation & Edge Safety:** Isolating HTTP/TLS/JSON-RPC inside a `root`-only BPR child process keeps `bindu-root` routing/storage deterministic and leaves `bindu-node` completely free of northbound MCP ports.

---

## 3. System Message Contracts (`MCPIntentProposal` & `MCPActionVerdict`)

#### `MCPIntentProposal` (Ingress Intent Emitted by `bindu-mcp-plugin`)
* **`tool_name`** (`string`, required): Whitelisted MCP tool identifier (e.g. `propose_breaker_setpoint`).
* **`caller_id`** (`string`, required): Authenticated external MCP client ID.
* **`target_node`** (`string`, optional): Target gateway node ID registered in `mesh.json` (sets `$node-dest`; use `"root"` on single-node deployments without child nodes).
* **`target_action`** (`string`, required): Semantic action evaluated by downstream CEL reactors.
* **`idempotency_key`** (`string`, optional): Caller deduplication key preventing duplicate execution on LLM retries. Retained in-memory in `RuntimeDispatcher` (keyed by `caller_id::tool_name::idempotency_key`, bounded to `2048` entries) for `mcp_server.execution.idempotency_window_seconds` (default `300s`; `0` disables caching). Only terminal verdicts (`status != "timeout_pending"`) are cached: retries within the window do **not** re-emit `MCPIntentProposal` and instead replay the **previously audited `MCPActionVerdict`** with the original `$correlation_id` (not an error; cache resets if `bindu-mcp-plugin` restarts).
* **`proposed_fields`** (`json`, required): Schema-validated arguments proposed by the AI model.

#### `MCPActionVerdict` (Deterministic Egress Verdict Consumed by `bindu-mcp-plugin`)
* **`tool_name`** (`string`, required): Originating MCP tool name.
* **`status`** (`string`, required, enum `accepted | clamped | rejected`): Deterministic outcome from CEL.
* **`reason`** (`string`, optional): Human-readable guardrail explanation.
* **`reactor_id`** (`string`, optional): CEL reactor identifier that issued the verdict.
* **`applied_fields`** (`json`, optional): Final accepted or clamped values applied downstream.

#### `MCPResourceSignal` (Terminal CEL Anomaly Signal Consumed by `bindu-mcp-plugin` on `root`)
* **`resource_uri`** (`string`, required): Subscribed MCP resource URI affected by this signal.
* **`trigger_type`** (`string`, optional): Terminal CEL trigger identifier (e.g. `GridAnomalyTrigger`).
* **`severity`** (`string`, optional, enum `info | warning | critical`): Deterministic alert severity.
* **`correlation_id`** (`string`, optional): Causal `$correlation_id` linking back to `v_messages`.
* **`summary`** (`string`, optional): Bounded sanitized reason for waking the MCP host.

---

## 4. Exposed MCP Primitives

### 4.1 Resources & Resource Templates (Read-Only Bounded Context)
* `bindu://mesh/topology` — Active node presence records (`NodePresence`, `ParentPresence`).
* `bindu://mesh/health` — Bounded `MessageState` heartbeats across mesh nodes.
* `bindu://schemas/message-types` — Registered Bindu `MessageType` definitions.
* `bindu://nodes/{node_id}/telemetry/latest` — Recent `v_messages` rows for `node_id`.
* `bindu://rfid/{reader_id}/proximity` — Filtered UHF RFID proximity records for `reader_id`.
* `bindu://plc/{device_id}/telemetry` — Bounded PLC/substation telemetry for `device_id`.
* `bindu://audit/lineage/{correlation_id}` — Full causal chain (`$id`, `$causation_id`, `$trace`, `$trace_timing`).
* `bindu://docs/BINDU.md` *(design-time `stdio` only)* — Read-only MAS Creator Handbook.

### 4.2 Tools & Prompts
* **Runtime Query & Observability Tools (`readOnlyHint: true`, require `mcp:resources:read` scope):**
  * Ledger queries: `query_recent_events`, `list_error_events`, `explain_correlation`.
  * Unified profiling, benchmark, doctor & compliance:
    - `get_reactor_profile` — Unified `pkg/profiling` telemetry across `cel` (worker/active shards, `$producer` skew & collapse risk, filtered gate rates, P50/P95), `semantic-ai`, and `rest`.
    - `run_doctor_benchmark` — Full `pkg/benchmark` DAG latency, fan-out, CEL mailbox bottlenecks, `AIContextSummary`, and counterfactual `what_if_cel` simulation.
    - `get_solution_doctor` — Fleet solution health across mesh nodes, schemas, CEL/AI/REST reactors, BPR plugins, and dashboards.
    - `run_advisor` — Deterministic advisor by `domain` (`reactors`, `storage`, `all`), including `$producer` sharding and profiling rules (also available offline in `--mcp-stdio` design mode).
    - `run_iso_audit` — Automated technical checks (`ISO-42001-A.6.2.8` lineage/retention over `v_messages` without opening raw `.db` files, plus `ISO27001-A.8.24` vault & `ISO27001-A.8.15` ledger checks; also available in design mode).
  * When `BINDU_ROOT_URL` (or `BINDU_QUERY_API_URL`) and Studio/Query auth are configured for `bindu-mcp-plugin`, `get_reactor_profile`, `run_doctor_benchmark`, and `run_advisor` automatically enrich ledger telemetry with live `/api/v1/debug/execution` metrics. All runtime outputs remain wrapped inside `untrusted_physical_data` with secret redaction.
* **Runtime Proposal Tools (`readOnlyHint: false`):** Configured declaratively in `MCPServerSet` (`fields.tools.exposed_tools[]`, require declared `required_scopes`).
* **Design-Time Studio Tools (`--mcp-stdio`):** `validate_message_types`, `cel_reactor_validate`, `cel_reactor_dry_run`, `semantic_reactor_dry_run`, `solution_validate`.
* **Prompts:** `diagnose_node_incident`, `audit_rfid_discrepancy`, and *(design-time)* `author_cel_guardrail`.
* **Autocompletion (`completion/complete`) & Progress (`notifications/progress`):** Prompt arguments and template variables (`{node_id}`, `{reader_id}`, `{device_id}`, `{correlation_id}`) support prefix completion (`<= 20` values), and proposal `tools/call` requests with a `progressToken` stream real `$correlation_id` execution milestones.

---

## 5. Host Infrastructure (`binduConfig.json`) vs. Declarative `MCPServerSet` Artifact

Bindu separates node-level network/auth infrastructure from the hot-reloadable semantic contract:
- **Host Infrastructure (`binduConfig.json` via `bindu-studio system-config mcp-server`)**: `enabled`, `bind`, `port`, `endpoint_path`, `tls`, `auth.clients` (Ed25519 keys in vault), and `execution` bounds.
- **Declarative Semantic Contract (`MCPServerSet` via `bindu-studio mcp-server` and Console UI `/console/mcp-server`)**: `resources`, `tools`, and `subscriptions` (`Routing: ["local"]`, `RetentionMode: "count"`, `RetentionValue: 1`, `$producer: "root"`). Applying an `MCPServerSet` hot-reloads `bindu-mcp-plugin` without restarting `bindu-root`.

### 5.1 Host Configuration (`binduConfig.json`)

```bash
# 1. Inspect effective defaults (enabled=false by default)
bindu-studio system-config mcp-server show

# 2. Enable Streamable HTTP endpoint on loopback with EdDSA JWT authentication
bindu-studio system-config mcp-server set \
  --enabled=true \
  --bind 127.0.0.1 \
  --port 8443 \
  --endpoint-path /mcp \
  --auth-mode eddsa_jwt \
  --yes

# 3. Authorize an external MCP client (store public key in vault via secrets set)
bindu-studio secrets set MCP_CLIENT_OPS_PUB --value "<BASE64_ED25519_PUB>" --yes
bindu-studio system-config mcp-server clients add \
  --caller-id agent-ops-01 \
  --public-key-secret MCP_CLIENT_OPS_PUB \
  --scopes mcp:resources:read,mcp:tools:propose \
  --rate-limit-per-min 60 \
  --max-concurrent-calls 4 \
  --yes

# 4. Restart bindu-root once when changing host bind/port/TLS/auth so BPRManager spawns bindu-mcp-plugin
bindu-studio reset-bindu --auth console:StrongPass123 --yes
```

### 5.2 Semantic Contract (`MCPServerSet` CLI & Console `/console/mcp-server`)

```bash
# Validate, dry-run, and merge declarative MCPServerSet (resources, tools, subscriptions)
bindu-studio mcp-server validate --file ./public/console/docs/mcp-server/poc_mcp_server.json
bindu-studio mcp-server dry-run --file ./public/console/docs/mcp-server/poc_mcp_server.json
bindu-studio mcp-server merge --file ./public/console/docs/mcp-server/poc_mcp_server.json --yes --auth console:StrongPass123

# Inspect active singleton contract or export/reset
bindu-studio mcp-server show --auth console:StrongPass123
bindu-studio mcp-server export --out-path ./mcp-server-backup.json --auth console:StrongPass123
```

You can also inspect host status and edit/apply `MCPServerSet` visually in the Web Console at `http://localhost:8080/console/index.html#mcp-server`.

> [!IMPORTANT]
> **Root-Only Enforcement (`allowedRoles: ["root"]`) & CLI Behavior:**
> * `bindu-studio system-config mcp-server` validates schema/security fields (`binduConfig.json`) cleanly so `root` configurations can be authored and validated with `bindu-studio system-config validate`.
> * Running these CLI commands on a `bindu-node` host will **never** start an MCP listener: `bindu-node` distributions exclude/prune `bindu-mcp-plugin` (`syncSystemBPRPluginsAt`), and even if `mcp_server.enabled: true` is present in `binduConfig.json`, `bindu-node` runtime enforces `allowedRoles: ["root"]` (`bpr.system_plugin.skipped` with `reason=role_not_root` and `bpr.plugin.role_disallowed`) and refuses to spawn or register the plugin.
>
> **Security & Ollama Integration:**
> * Never reuse the internal mesh CA (`runtime/tls/ca.crt`) as `tls.client_ca_file` for external MCP clients; use a dedicated external CA when enabling `client_auth=require_and_verify`.
> * Local SLMs in **Ollama** (`qwen2.5`, `qwen3`, `llama3.1`, `mistral`) connect via a lightweight MCP Host bridge translating `/api/chat` `tool_calls` into `tools/call` — see the executable simulator in [`mcp-server/simulate_mcp_agent.go`](./mcp-server/simulate_mcp_agent.go).

---

## 6. Error Events & Triage

| Error Code | Severity | Cause | Remediation |
|---|---|---|---|
| `MCP_CONFIG_READ_FAILED` | `error` | `binduConfig.json` missing or unreadable by `bindu-mcp-plugin`. | Verify `config/binduConfig.json` permissions and `BINDU_CONFIG_PATH`. |
| `MCP_CONFIG_INVALID` | `error` | `mcp_server` failed semantic/security validation (e.g. non-loopback bind without TLS/auth). | Run `bindu-studio system-config validate` and inspect `bindu-studio system-config mcp-server show`. |
| `MCP_TLS_INIT_FAILED` | `error` | Custom TLS cert/key or `client_ca_file` unreadable/invalid. | Check paths in `mcp_server.tls.*` or switch to `--tls-mode auto`. |
| `MCP_LISTEN_FAILED` | `error` | Port `mcp_server.port` already in use or bind address unavailable. | Change port via `bindu-studio system-config mcp-server set --port <PORT> --yes`. |
| `MCP_SERVER_INIT_FAILED` | `error` | Unresolved `secret:<KEY>` or invalid Ed25519 key in `mcp_server.auth.clients`. | Verify vault entry via `bindu-studio secrets get <KEY>` and `bindu-studio system-config mcp-server clients list`. |
| `MCP_HTTP_SERVE_FAILED` | `error` | Runtime Streamable HTTP listener terminated unexpectedly. | Inspect `bindu-root` logs and restart service (`bindu-studio reset-bindu`). |

---

## 7. Next Steps & Interactive Tutorial
Proceed to the [MCP Server Deterministic Guardrail Tutorial](./mcp-server/tutorial-guide.md) (and [Architectural Plan](./mcp-server/tutorial-plan.md)) to deploy the substation CEL safety guardrail and run the prompt-capturing MCP Agent Simulator (`simulate_mcp_agent.sh`) with `--llm mock` or `--llm ollama`.
