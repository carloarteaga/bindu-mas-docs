# System BPR Plugin: A2A Gateway (`bindu-a2a-plugin`) User Guide 🤝🛡️

Bindu isolates external Agent2Agent (A2A) protocol handling from core Go routines using **System BPR (Binary Process Reactor) Plugins**. **`bindu-a2a-plugin`** exposes a Bindu `root` deployment as an interoperable deterministic A2A agent peer — enforcing *"AI & External Agents Propose, CEL Math Verifies & Acts"* across peer orchestrators (Google ADK, LangGraph, external MAS clusters, or local Ollama hosts) with immutable SQLite WAL lineage (`$correlation_id`).

---

## 1. Overview & Architecture

### 1.1 Self-Provisioning & Root-Only Conditional Activation
Like [`bindu-mcp-plugin`](./system_mcp_bpr_user_guide.md) and [`bindu-email-plugin`](./system_email_bpr_user_guide.md), `bindu-a2a-plugin` is a **root-only System BPR Plugin**:
* Packaged automatically inside `plugins.d/bpr/bindu-a2a-plugin/1.0.0/` for `root` distributions (`allowedRoles: ["root"]`; edge `bindu-node` builds exclude and prune it automatically).
* Conditionally launched **only on `root`** when `a2a_gateway.enabled` is `true` in `binduConfig.json`. When `a2a_gateway` is omitted or `enabled: false` (default), `bindu-root` skips spawning the process and opens zero A2A HTTP ports.
* Even if `a2a_gateway.enabled: true` is manually placed on a `bindu-node` host, `runtime_helpers.go` and `bprplugins/manager.go` enforce `allowedRoles: ["root"]` and refuse to launch it (`reason=role_not_root`).
* Monitored natively via `MessageState` (`$producer = 'bindu-a2a-plugin'`), `ErrorEvent`, and the built-in hardware watchdog.

### 1.2 Complementary Roles: MCP (`bindu-mcp-plugin`) vs. A2A (`bindu-a2a-plugin`)

| Protocol Boundary | System BPR Plugin | Role in Bindu | Key Primitives |
|---|---|---|---|
| **Model Context Protocol (MCP)** | `bindu-mcp-plugin` | **Vertical Agent <-> Tools/Context** — equips models/assistants with bounded `v_messages` Resources and single-call CEL-guarded Tools. | `MCPServerSet`, `MCPIntentProposal`, `MCPActionVerdict`, `MCPResourceSignal` |
| **Agent2Agent Protocol (A2A)** | `bindu-a2a-plugin` | **Horizontal Agent <-> Agent** — enables peer MAS deployments and external orchestrators to discover skills (`AgentCard`), submit asynchronous/multi-turn tasks (`submitted -> working -> input-required | completed | rejected | failed | canceled`), stream SSE status/artifacts, and preserve lineage across clusters. | `A2AGatewaySet`, `A2ATaskRequest`, `A2ATaskVerdict`, `A2ATaskSignal` |

### 1.3 Zero Core DB Lock & Zero Direct Hardware Control
* **`bindu-a2a-plugin` never opens Bindu's core `data/` SQLite database.**
* **Isolated TaskStore (`runtime/data/a2a_gateway_tasks.db`):** A2A task state, history (`state_transition_history`), idempotency indexes `(caller_id, idempotency_key)`, and hourly TTL pruning live exclusively inside `a2agateway.A2ATaskStoreDB` (`execution.task_store_path`), using `ctx.QueryReadOnly` only as a bounded reconciliation fallback for `working` tasks.
* **No Direct Actuator Access:** Every incoming A2A `message/send` or `message/stream` turns into an `A2ATaskRequest` (or whitelisted skill `input_message_type`) via BPR `ctx.Emit`, passes through deterministic CEL evaluation in `bindu-root`, and only reports outcomes from `A2ATaskVerdict`, `A2ATaskSignal`, declared `output_message_types`, or `ErrorEvent`.

---

## 2. A2A Protocol Support Matrix (`a2a-go/v2 v2.9.0`)

Built on the official **`github.com/a2aproject/a2a-go/v2`** Go SDK (`A2A-Version: 1.0` bindings), `bindu-a2a-plugin` enforces Bindu's strict **"no fake capabilities"** policy:

| A2A Capability / Endpoint | Status | Behavior & Bindu Alignment |
|---|---|---|
| **AgentCard Discovery** (`GET /.well-known/agent-card.json` & `GET /.well-known/agent.json`) | **Supported (Fail-Closed)** | Dynamically synthesized from active `A2AGatewaySet.fields.agent_card` + `skills[]` and stored atomically via `atomic.Pointer`. **Fail-closed by default**: requires caller authentication + `a2a:card:read` scope in every `auth.mode` except `none_local_only`. |
| **Dual Bindings** (`JSONRPC` & `HTTP+JSON` REST) | **Supported (100%)** | Simultaneous `a2asrv.NewJSONRPCHandler` (default `endpoint_path: "/a2a"`) and `a2asrv.NewRESTHandler` (default `rest_base_path: "/a2a/v1"`) on the same authenticated TLS listener. |
| **Task Lifecycle** (`message/send`, `tasks/get`, `tasks/cancel`) | **Supported (100%)** | Maps A2A states cleanly to CEL outcomes (`completed` for `completed`/`clamped`, `rejected` for CEL safety veto, `input-required` for multi-turn continuation via `context_id`, `failed`, `canceled`). |
| **SSE Streaming** (`message/stream`, `tasks/subscribe`) | **Supported (Bounded)** | Push-driven `OnEvent` streaming (`A2ATaskSignal` + post-CEL `subscriptions.rules` + terminal `A2ATaskVerdict`), enforcing `max_concurrent_global`, caller `max_sse_streams_per_caller`, and selective per-request `WriteTimeout` clearing via `http.NewResponseController(w).SetWriteDeadline(time.Time{})` (preserving `120s` timeout on `POST`). |
| **Parts & Multimodal Handling** | **MVP Bounded Inline** | Supports `TextPart`, schema-validated `DataPart` (`proposed_fields`, `skill_id`, `target_node`, `idempotency_key`), and bounded `FilePart` in `artifacts.media_mode: "inline_small_only"`. |
| **Extended Agent Card** | **Opt-In** | Controlled by `agent_card.capabilities.extended_agent_card` and served when authenticated. |
| **Push Notification Webhooks** | **Disabled in MVP** | `capabilities.push_notifications` is strictly `false` in MVP; `ValidateAndNormalizeContract` rejects `push_notifications: true` so clients never rely on unimplemented webhooks. |

---

## 3. System Message Contracts (`A2ATaskRequest`, `A2ATaskVerdict`, `A2ATaskSignal`, `A2AGatewaySet`)

### 3.1 `A2ATaskRequest` (Ingress emitted by `bindu-a2a-plugin`)
* `task_id` (`string`, required): A2A task identifier (also tracks `$correlation_id`).
* `context_id` (`string`, optional): Multi-turn conversation/session link preserved across `TASK_STATE_INPUT_REQUIRED`.
* `skill_id` (`string`, required): Whitelisted skill ID declared in `A2AGatewaySet.fields.skills[]`.
* `caller_id` (`string`, required): Authenticated external A2A caller identity.
* `target_node` (`string`, optional): Target mesh node registered in `mesh.json` (defaults to `"root"` when absent).
* `target_action` (`string`, required): Semantic action label passed to CEL reactors.
* `idempotency_key` (`string`, optional): Deduplication key indexed in `a2a_gateway_tasks.db` per `(caller_id, idempotency_key)` within `execution.idempotency_window_seconds`.
* `input_text` (`string`, optional): Sanitized bounded text extracted from `TextPart`.
* `proposed_fields` (`json`, required): Schema-validated payload extracted from `DataPart`.
* `media_refs` (`array`, optional): Validated attachment metadata (`inline_small_only`).

### 3.2 `A2ATaskVerdict` (Egress verdict consumed by `bindu-a2a-plugin`)
* `task_id` (`string`, required): Originating A2A task ID.
* `skill_id` (`string`, required): Originating skill ID.
* `task_state` (`string`, required, enum `working | input_required | completed | clamped | rejected | failed`): Maps deterministically to A2A `TaskState` (`clamped` maps to `TASK_STATE_COMPLETED` with `"verdict": "clamped"` inside the `Artifact` `DataPart`).
* `status_reason` (`string`, optional): Sanitized explanation (never exposes CEL source expressions or internal stack traces).
* `reactor_id` (`string`, optional): CEL/AI reactor ID that produced the verdict.
* `artifact_name` (`string`, optional): Artifact name emitted on completion.
* `applied_fields` (`json`, optional): Accepted or clamped payload wrapped inside `untrusted_physical_data` when `artifacts.untrusted_wrapper=true`.

### 3.3 `A2ATaskSignal` & Dynamic Post-CEL Subscriptions
* `A2ATaskSignal` carries intermediate DAG progress (`task_id`, `phase`, `progress_message`, `partial_artifact`, `correlation_id`) to drive `TaskStatusUpdateEvent` and incremental `TaskArtifactUpdateEvent` chunks over SSE without waiting for completion.
* Additional post-CEL `MessageType`s listed in `A2AGatewaySet.fields.subscriptions.rules[]` (when `subscriptions.enabled=true`) are dynamically bound/unbound on `bindu-a2a-plugin` via `runtime_common.go` (`ConfigurePluginExtraConsumes`).

---

## 4. Dual-Plane Configuration: Host Infrastructure vs. Semantic Contract

Bindu enforces strict separation between **Host Infrastructure** (`binduConfig.json`) and the **Hot-Reloadable Semantic Contract** (`A2AGatewaySet`):

| Plane | Tooling / Storage | Owned Fields | Restart Needed? |
|---|---|---|---|
| **Host Infrastructure** | `binduConfig.json` via `bindu-studio system-config a2a-gateway ...` | `enabled`, `bind`, `port` (`8447`), `endpoint_path` (`/a2a`), `rest_base_path` (`/a2a/v1`), `public_url`, `tls`, `allowed_origins`, `auth` (`eddsa_jwt` / `mtls_or_signed` / `none_local_only`, `clients[]`), `execution` (`task_store_path`, rate/concurrency caps) | Yes (when host bind/TLS/auth changes) |
| **Semantic Contract** | Ledger `v_messages` (`A2AGatewaySet`, singleton `retentionValue: 1`, `routing: ["local"]`) via `bindu-studio a2a-gateway ...` or `/console/a2a-gateway` | `agent_card`, `skills[]`, `artifacts` (`max_payload_bytes`, `include_lineage_meta`, `untrusted_wrapper`, `media_mode`), `subscriptions` | **No** (live hot-reload in `bindu-a2a-plugin`) |

> [!IMPORTANT]
> **Cross-Contamination Blocked:** Both `binduConfigurationSchema.json` (`additionalProperties: false`) and `a2agateway.ParseAndValidateA2AGatewaySet` (`ForbiddenHostKeys`) reject mixed host/semantic fields immediately at validation and ingress time.
>
> **Isolated External PKI:** Never point `a2a_gateway.tls.client_ca_file` at the internal mesh CA (`runtime/tls/ca.crt`, `ca.crt`, or `mesh-ca.crt`). `ValidateA2AGatewayConfig` explicitly blocks internal mesh CA reuse.

### 4.1 Host Infrastructure Setup (`binduConfig.json`)

```bash
# 1. Inspect effective defaults (enabled=false by default)
bindu-studio system-config a2a-gateway show

# 2. Configure loopback listener with EdDSA JWT authentication
bindu-studio system-config a2a-gateway set \
  --enabled=true \
  --bind 127.0.0.1 \
  --port 8447 \
  --endpoint-path /a2a \
  --rest-base-path /a2a/v1 \
  --auth-mode eddsa_jwt \
  --yes

# 3. Store external caller Ed25519 public key in Bindu encrypted vault and authorize caller
bindu-studio secrets set A2A_CLIENT_OPS_PUB --value "<BASE64URL_ED25519_PUB>" --yes
bindu-studio system-config a2a-gateway clients add \
  --caller-id agent-ops-01 \
  --public-key-secret A2A_CLIENT_OPS_PUB \
  --scopes a2a:card:read,a2a:tasks:send,a2a:tasks:read,a2a:tasks:cancel \
  --rate-limit-per-min 120 \
  --max-concurrent-tasks 8 \
  --yes

# 4. Restart bindu-root once after host changes so BPRManager spawns bindu-a2a-plugin
bindu-studio reset-bindu --auth console:StrongPass123 --yes
```

### 4.2 Semantic Contract (`A2AGatewaySet` CLI & Console `/console/a2a-gateway`)

```bash
# Validate, dry-run (AgentCard + sample payload), and publish A2AGatewaySet
bindu-studio a2a-gateway validate \
  --file ./public/console/docs/a2a-gateway/poc_a2a_gateway.json \
  --message-types ./public/console/docs/a2a-gateway/poc_message_types.json

bindu-studio a2a-gateway dry-run \
  --file ./public/console/docs/a2a-gateway/poc_a2a_gateway.json \
  --message-types ./public/console/docs/a2a-gateway/poc_message_types.json \
  --payload '{"skill_id":"propose_breaker_setpoint","target_node":"substation-1","proposed_fields":{"target_kv":13.8}}'

bindu-studio a2a-gateway merge \
  --file ./public/console/docs/a2a-gateway/poc_a2a_gateway.json \
  --yes --auth console:StrongPass123

# Inspect active singleton or export backup
bindu-studio a2a-gateway show --auth console:StrongPass123
bindu-studio a2a-gateway export --out-path ./a2a-gateway-backup.json --auth console:StrongPass123
```

You can also view read-only host status, preview `/.well-known/agent-card.json`, author CEL skills, configure SSE subscription rules, and publish `A2AGatewaySet` visually in the Web Console at `http://localhost:8080/console/index.html#a2a-gateway`.

---

## 5. Error Events & Troubleshooting

| Error Code | Severity | Cause | Remediation |
|---|---|---|---|
| `A2A_CONFIG_READ_FAILED` | `error` | `binduConfig.json` missing or unreadable by `bindu-a2a-plugin`. | Verify `config/binduConfig.json` permissions and `BINDU_CONFIG_PATH`. |
| `A2A_CONFIG_INVALID` | `error` | `a2a_gateway` failed security or schema checks (e.g., non-loopback bind without TLS/auth, or internal mesh CA reuse). | Run `bindu-studio system-config validate` and inspect `bindu-studio system-config a2a-gateway show`. |
| `A2A_TLS_INIT_FAILED` | `error` | Custom cert/key or `client_ca_file` unreadable/invalid. | Check `a2a_gateway.tls.*` paths or use `--tls-mode auto`. |
| `A2A_SERVER_INIT_FAILED` | `error` | Unresolved `secret:<KEY>` in `auth.clients` or `task_store_path` open failure. | Verify vault secret via `bindu-studio secrets get <KEY>` and write access to `runtime/data/`. |
| `A2A_HTTP_SERVE_FAILED` | `error` | Northbound listener port already in use or terminated unexpectedly. | Change port via `bindu-studio system-config a2a-gateway set --port <PORT> --yes`. |
| `A2A_CONTRACT_REJECTED` | `error` | Hot-reloaded `A2AGatewaySet` contained invalid MIME modes, forbidden host keys, or missing referenced types. | Run `bindu-studio a2a-gateway validate` on the JSON payload before merging. |

---

## 6. Next Steps & Interactive Tutorial
Proceed to the [A2A Gateway Deterministic Guardrail Tutorial](./a2a-gateway/tutorial-guide.md) (and [Architectural Plan](./a2a-gateway/tutorial-plan.md)) to deploy the substation inspection & setpoint clamping flow and run the official `a2a-go/v2` client simulator (`simulate_a2a_client.sh`) with `--llm mock` or `--llm ollama`.
