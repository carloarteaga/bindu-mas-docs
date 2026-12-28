# Architectural Plan: Bindu A2A Gateway — Deterministic Peer Agent & Simulator

## 1. Executive Summary & Problem Context
* **Target Domain**: Inter-cluster industrial substation coordination between external AI orchestrators (Google ADK, LangGraph, peer Bindu clusters, or local Ollama hosts) and a deterministic `bindu-root` node.
* **The Agent-to-Agent Challenge**:
  * Unlike MCP (vertical Agent <-> Tools/Context), A2A enables peer agents to discover capabilities dynamically via `AgentCard`, submit asynchronous/multi-turn tasks (`submitted -> working -> input-required | completed | rejected | failed | canceled`), stream SSE status/artifacts, and continue clarified conversations using `context_id`.
  * Accepting unconstrained JSON tasks directly into PLC/actuator topics risks prompt injection, catastrophic unsafe setpoints, and core SQLite WAL contention.
* **The Bindu A2A Solution ("External Agents Propose, CEL Math Proves & Acts")**:
  * **Root-Only System BPR (`bindu-a2a-plugin`)**: Conditionally enabled on `root` (`a2a_gateway.enabled: true`), strictly isolated from core `data/` via `runtime/data/a2a_gateway_tasks.db`, serving dual bindings (`JSONRPC` on `/a2a` and `HTTP+JSON` on `/a2a/v1`) plus fail-closed discovery (`/.well-known/agent-card.json` requiring `a2a:card:read`).
  * **Deterministic CEL Admission**: Both A2A skills (`dispatch_substation_inspection` and `propose_breaker_setpoint`) emit `A2ATaskRequest` over `bpr/v1` and pass through sub-microsecond Google CEL reactors yielding `completed`, `clamped` (`[13.1, 14.5] kV`), `rejected` (`> 20.0 kV` or `< 10.0 kV`), or multi-turn `input_required` (`TASK_STATE_INPUT_REQUIRED`) with immutable `$correlation_id` lineage.
  * **Bounded AI Synthesis (`poc_semantic_reactor_config.json`)**: An optional Ollama reactor (`qwen2.5:7b`) summarizes already-proven `SubstationIncidentReport` CEL escalations into `SubstationBriefing` without ever evaluating safety bounds or issuing commands.

---

## 2. Directory Layout & Standard Artifacts
All tutorial artifacts live in `public/console/docs/a2a-gateway/`:

```text
public/console/docs/a2a-gateway/
├── tutorial-plan.md                 # Architectural plan, DAG diagram, and certification criteria
├── tutorial-guide.md                # Step-by-step operator, CLI, Console, ADK/LangGraph, and Ollama walkthrough
├── poc_message_types.json           # SubstationTelemetry, SubstationIncidentReport, SubstationBriefing (count retention, parent+local)
├── poc_a2a_gateway.json             # Global root-only A2AGatewaySet contract (AgentCard, skills, artifacts, subscriptions)
├── poc_cel_reactor_config.json      # CEL safety guardrails (A2ATaskRequest -> A2ATaskVerdict, SubstationTelemetry -> SubstationIncidentReport)
├── poc_semantic_reactor_config.json # Optional Ollama Bounded Synthesizer over SubstationIncidentReport
├── poc_dashboards.json              # Console dashboard tracking A2ATaskRequest, A2ATaskVerdict, A2ATaskSignal, ErrorEvent
├── solution_a2a_dispatch.json       # MASSolutionSet manifest tying all tutorial artifacts together
├── deploy_a2a_tutorial.sh           # Offline validate + mandatory dry-run certification + merge rollout
├── simulate_a2a_client.go           # Official a2a-go/v2/a2aclient simulator (JSONRPC/REST, SSE, REPL, Ollama/mock)
└── simulate_a2a_client.sh           # Quick launcher wrapper
```

---

## 3. End-to-End Architecture Flow

```mermaid
flowchart LR
  Caller["External Peer / Ollama Orchestrator\n(simulate_a2a_client.go)"] <-->|"GET /.well-known/agent-card.json\nJSON-RPC /a2a or REST /a2a/v1 + SSE\n(EdDSA JWT + Origin + TLS)"| Plugin["bindu-a2a-plugin\n(Root-Only System BPR + TaskStore DB)"]
  Plugin <-->|"bpr/v1 stdin/stdout\nctx.Emit(A2ATaskRequest)\nOnEvent(A2ATaskVerdict | A2ATaskSignal | ErrorEvent)"| Core["bindu-root ExecutionEngine"]
  Core --> CEL["CELReactors\na2a-breaker-safety-guard\na2a-substation-inspection-guard"]
  Sub["SubstationTelemetry"] --> Escalate["CELReactor\na2a-substation-thermal-escalation"]
  Escalate -->|"SubstationIncidentReport"| SSE["A2A SSE Subscription Rule\n(phase: working)"]
  Escalate -->|"SubstationIncidentReport"| AI["Optional Ollama Reactor\nBounded Synthesizer -> SubstationBriefing"]
  CEL --> Ledger[("SQLite WAL (v_messages)\n$correlation_id Proof Tree")]
  Plugin -.->|"Reconciliation Fallback\nctx.QueryReadOnly"| Ledger
```

---

## 4. Certification & Verification Criteria
1. **Schema & Contract Validation:** `poc_message_types.json`, `poc_a2a_gateway.json`, `poc_cel_reactor_config.json`, `poc_semantic_reactor_config.json`, and `solution_a2a_dispatch.json` pass `bindu-studio` `validate` checks with zero forbidden host keys inside `A2AGatewaySet`.
2. **Mandatory `dry-run` Certification:**
   - `bindu-studio a2a-gateway dry-run` verifies dynamic `AgentCard` synthesis and skill/subscription routing.
   - `bindu-studio cel-reactor dry-run` exercises nominal (`13.8 kV -> completed`), clamped (`18.5 kV -> clamped 14.5 kV`), vetoed (`30.0 kV -> rejected`), missing `target_node` (`input_required`), inspection dispatch (`completed`), and thermal escalation (`SubstationTelemetry 91.5 C -> SubstationIncidentReport`).
   - `bindu-studio semantic-ai-reactor dry-run` verifies zero `<no value>` template hydration placeholders on `a2a-substation-bounded-synthesizer`.
3. **End-to-End Client Flow (`simulate_a2a_client.sh`):** Discovers `AgentCard`, runs both `--transport jsonrpc` and `--transport rest`, streams SSE status/artifacts with `--stream`, handles multi-turn `TASK_STATE_INPUT_REQUIRED`, and verifies `$correlation_id` lineage via `/api/v1/messages/sql`.
