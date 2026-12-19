# Architectural Plan: Bindu MCP Server — Deterministic Industrial AI Guardrail & Agent Simulator

## 1. Executive Summary & Problem Context
* **Target Domain**: Industrial edge automation & substation telemetry governed by Bindu Core (`bindu-root` + `bindu-mcp-plugin` System BPR + Google CEL reactors).
* **The Physical Dilemma**:
  * Connecting an LLM (cloud or local Ollama SLM) directly to a PLC, Modbus TCP register, or UHF RFID reader exposes physical plant infrastructure to probabilistic hallucinations and prompt injection.
  * Conversely, enterprise AI agents and developer assistants need standardized, auditable access to edge telemetry and validated action proposals.
* **The Bindu MCP Solution ("AI Proposes, Math Acts")**:
  * **System BPR Adapter (`bindu-mcp-plugin`)**: Conditionally enabled on `root` via `binduConfig.json` (`mcp_server.enabled`), inheriting OTA delivery, `MessageState` monitoring, SQL Read (`v_messages`), `ErrorEvent` reporting, and process isolation.
  * **Bounded Context (`Resources`)**: Read-only, parameterized SQL queries over `v_messages` (`bindu://nodes/{node_id}/telemetry/latest`, `bindu://audit/lineage/{correlation_id}`), wrapped in `untrusted_physical_data` against indirect prompt injection.
  * **Deterministic Admission Control (`Tools`)**: Calls to `propose_breaker_setpoint` NEVER touch hardware; they emit `MCPIntentProposal` through BPR `ctx.Emit`, where Google CEL reactors evaluate invariants in sub-microsecond memory, clamp setpoints into `[13.1, 14.5] kV`, or veto unsafe proposals (`> 20.0 kV` / `< 10.0 kV`) with `MCPActionVerdict` / `ErrorEvent` sharing `$correlation_id`.
  * **Interactive MCP Client Simulator (`simulate_mcp_agent.go`)**: Real `go-sdk/mcp` client capturing natural-language prompts (REPL or `--prompt`), supporting both **Ollama** (`/api/chat` tool calling) and deterministic **`--llm mock`** mode.

---

## 2. Directory Layout & Standard Artifacts
All tutorial artifacts live in `public/console/docs/mcp-server/`:

```text
public/console/docs/mcp-server/
├── tutorial-plan.md             # Architectural plan, flow diagram, and certification criteria
├── tutorial-guide.md            # Step-by-step guide for human operators, Ollama, and AI agents
├── poc_message_types.json       # SubstationTelemetry schema (count retention, parent+local routing)
├── poc_mcp_server.json          # Global root-only MCPServerSet artifact (resources, tools, subscriptions)
├── poc_cel_reactor_config.json  # Deterministic CEL guardrail on MCPIntentProposal -> MCPActionVerdict
├── poc_dashboards.json          # Console dashboard tracking telemetry, proposals, and CEL verdicts
├── solution_mcp_guardrail.json  # MASSolutionSet manifest tying all tutorial artifacts together
├── deploy_mcp_tutorial.sh       # Preflight + validate + dry-run + merge rollout (incl. MCPServerSet)
├── simulate_mcp_agent.go        # Executable MCP Client Agent Simulator (Streamable HTTP / stdio + Ollama / mock)
└── simulate_mcp_agent.sh        # Quick launcher wrapper
```

---

## 3. End-to-End Architecture Flow

```mermaid
flowchart LR
  User["Operator / Prompt"] --> Sim["simulate_mcp_agent.go (MCP Client)"]
  Sim <-->|"MCP JSON-RPC 2.0\nStreamable HTTP (EdDSA JWT + TLS) or stdio"| Plugin["bindu-mcp-plugin (System BPR on root)"]
  Plugin <-->|"bpr/v1 stdin/stdout\nctx.Emit(MCPIntentProposal) | OnEvent(MCPActionVerdict/ErrorEvent)"| Core["bindu-root ExecutionEngine"]
  Core --> CEL["CELReactor: mcp-breaker-safety-guard\nClamp [13.1..14.5] kV | Reject >20 kV"]
  CEL --> Ledger[("SQLite WAL (v_messages)\n$correlation_id Lineage")]
  Plugin -.->|"Resources: ctx.QueryReadOnly -> /api/v1/messages/sql"| Ledger
```

---

## 4. Certification & Verification Criteria
1. **Schema & CEL Certification (`dry-run`):** `poc_message_types.json`, `poc_mcp_server.json`, `poc_cel_reactor_config.json`, and `solution_mcp_guardrail.json` pass `bindu-studio message-types validate`, `bindu-studio mcp-server validate|dry-run`, `bindu-studio solution validate`, and `bindu-studio cel-reactor dry-run` across accepted (`13.8 kV`), clamped (`18.5 kV -> 14.5 kV`), and rejected (`25.0 kV`) payloads.
2. **Conditional Host Config & Declarative `MCPServerSet`:** `bindu-studio system-config mcp-server show|get|set|clients` cleanly toggles `mcp_server.enabled` and validates against `binduConfigurationSchema.json`, while `bindu-studio mcp-server validate|dry-run|merge|show|export|reset` manages the hot-reloadable `MCPServerSet` semantic contract (`resources`, `tools`, `subscriptions`).
3. **End-to-End Prompt Simulation:** `simulate_mcp_agent.sh` discovers `resources/list` and `tools/list`, captures a natural-language prompt, executes `resources/read` and `tools/call`, and prints the correlated CEL verdict + `$correlation_id`.
