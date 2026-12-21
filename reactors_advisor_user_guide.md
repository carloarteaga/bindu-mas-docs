# Reactor & Solution Semantic Advisor (`bindu-studio reactors advise`)

`bindu-studio reactors advise` (aliases: `advisor`, `audit-solution`, `validate-solution`) is a deterministic engineering and CI/CD auditing command that evaluates **how CEL, Semantic AI, REST reactors, and BPR plugins are wired inside a MAS solution (`MASSolutionSet`)**.

Unlike per-file syntactic validation (`cel-reactor validate`, `semantic-ai-reactor validate`, `rest-reactor validate`), `reactors advise` performs **cross-artifact topology, SQL hydration AST, output-contract, and live `v_messages` liveness verification** strictly from the CLI—keeping the Web Console lightweight.

---

## 1. Command Surface & Flags

```bash
bindu-studio reactors advise [reactor-id] [flags]
# Aliases: advisor, audit-solution, validate-solution
bindu-studio reactors profile [--solution <id>] [--reactor <id>] [--range 24h] [--json]
```

| Flag | Default | Description |
|---|---|---|
| `--solution <id>` | `""` | Filter audit to a specific `MASSolutionSet` (`solution_id` or `name`). |
| `--reactor <id>` | `""` | Filter by specific reactor or BPR plugin ID (also accepted as positional `[reactor-id]`). |
| `--type <kind>` | `all` | Filter by component category: `cel`, `semantic-ai`, `rest`, `bpr`, or `all`. |
| `--reactors-file <path>` | — | Repeatable offline JSON file(s) containing `CELReactorSet`, `AISemanticReactorSet`, `RESTReactorSet`, `reactors_sets`, or plugin manifests (`plugin.json` / `manifest.json`). |
| `--message-types-file <path>` | — | Offline `MessageTypes` JSON file (e.g., `poc_message_types.json`). |
| `--solution-file <path>` | — | Offline `MASSolutionSet` manifest or `.bundle.json` solution bundle. |
| `--mesh-file <path>` | — | Optional offline `mesh.json` topology file for IP/node placement checks. |
| `--smoke-plan` | `false` | Generate synthetic trigger envelopes (via `message-types gen-examples`), `dry-run` commands, `--smoke-test` commands, and SQL verification queries. |
| `--smoke-test` | `false` | Publish synthetic trigger event(s) over MQTT (`bindu/in`) and verify correlated response (`$causation_id` / `$trace`) or controlled `ErrorEvent` in `v_messages`. Requires `--yes`. |
| `--smoke-timeout <dur>` | `10s` | Bounded wait window per reactor during `--smoke-test`. |
| `--yes` | `false` | Confirm live MQTT publication when running `--smoke-test`. |
| `--range <window>` | `24h` | Time window for live `RUNTIME_LIVENESS` correlation (`1h`, `24h`, `7d`, `30d`, `all`). |
| `--json` | `false` | Emit structured JSON (`summary`, `reactors[]`, `findings[]`, `smoke_plans[]`, `ai_prompt_patch`). |
| `--root-url`, `--config`, `--base-dir`, `--auth`, `--user`, `--pass` | — | Standard `bindu-root` connection and authentication flags. |

---

## 2. Deterministic Diagnostic Rules

### A. Activation, Topology & Execution Liveness

| Rule Code | Severity | What It Checks |
|---|---|---|
| `DEAD_TRIGGER` | `CRITICAL` | Reactor declares `trigger_message_types` / `input_message_type` `"X"`, but `"X"` is unregistered, no BPR plugin/reactor/observed node produces `"X"`, or `"X"` uses `routing: ["local"]` on an edge node while the reactor runs on `gateway_node_id: "root"`. |
| `NODE_PLACEMENT_MISMATCH` | `WARNING` / `OPTIMIZATION` | `AISemanticReactor` or `RESTReactor` points to a local/LAN endpoint (`192.168.x.x`, `localhost`) that mismatches `gateway_node_id` / mesh IP ownership (`WARNING`), or a local-actuation `CELReactor` runs unnecessarily on `root` instead of the edge node (`OPTIMIZATION`). |
| `UNGATED_TRIGGER` | `WARNING` | `AISemanticReactor` or `RESTReactor` triggers directly on high-frequency/continuous telemetry (e.g., `ModbusData`, raw sensors) without an upstream CEL Horn-clause gate or selective `trigger_condition`. |
| `RUNTIME_LIVENESS` | `CRITICAL` | When connected to live `bindu-root` (`v_messages`), checks whether recent trigger `$id` events have correlated responses (`$causation_id` or `$trace` / `$trace_timing`) and computes trigger rate, `ErrorEvent` rate, and `p95` latency. Alerts if triggers exist with `0` executions, `>10%` `ErrorEvent`, or crashed/stopped BPR plugins. |

### B. SQL Hydration (`context_query` & `history_count`)

| Rule Code | Severity | What It Checks |
|---|---|---|
| `RETENTION_UNDERFLOW` | `CRITICAL` | Reactor requests `history_count = N` or `context_query` uses `LIMIT N`, but the target `MessageType` has `persist: false`, `retentionMode: "none"`, or `retentionValue < N`. |
| `UNBOUNDED_HYDRATION` | `CRITICAL` | `context_query` selects from `v_messages` without `LIMIT` or with `LIMIT > 100` (violating Bindu's `count <= 100` bound). Recommends a `LIMIT` aligned with `retentionValue`. |
| `MISSING_INDEX_PREDICATE` | `WARNING` | `context_query` queries `v_messages` (or filters `fields.*` in `WHERE`) without predicates on `"$type" = '...'` (and `"$producer"` when filtering per-device `fields.*` without `GROUP BY`), risking SQLite WAL full-table scans. |
| `CONTEXT_TOKEN_OVERFLOW` | `WARNING` | In `AISemanticReactor`, estimates raw hydration budget (`LIMIT × properties × 18 tokens`). If `> 2,000` tokens without `GROUP BY` / SQL aggregation, warns on prefill latency / KV-cache thrashing and recommends compact `GROUP BY` / `AVG` / `MAX` / `COUNT` or reducing `LIMIT`. |

### C. Output Contract & Secret Integrity

| Rule Code | Severity | What It Checks |
|---|---|---|
| `MISSING_REQUIRED_OUTPUT_FIELD` | `CRITICAL` | Verifies `response_message_type` / `output_message_type` exists in `MessageTypes` and that all `required: true` schema properties are mapped in `mapping_template` (`semantic-ai`), `transformation_expression` (`cel`), or `response_map` (`rest`). |
| `PLAINTEXT_SECRET_MAPPING` | `CRITICAL` | Ensures no `type: "secret"` output property, `api_key_secret`, or sensitive REST header embeds a plaintext literal instead of `secret:KEY_NAME` (or `secret('KEY_NAME')`). |

### D. Live `$producer` Sharding, Mailbox & Profiling Rules *(when live root is reachable)*

When connected to live `bindu-root`, `reactors advise` automatically fetches `/api/v1/profile/reactors` (with fallback to `/api/v1/debug/execution`) and evaluates actor runtime health:

| Rule Code | Severity | What It Checks |
|---|---|---|
| `CEL_MAILBOX_PRESSURE` | `CRITICAL` | Live `CELReactorPlugin` actor reports dropped envelopes (`Drops > 0`) or delivery timeouts (`DeliveryTimeouts > 0`). Recommends `bindu-studio system-config execution advise --apply --yes`. |
| `PRODUCER_SHARD_COLLAPSE` | `WARNING` | Multiple CEL worker shards are active (`WorkerShards > 1`), but `$producer` collapses traffic onto 1 shard (`ShardCollapseRisk`). Advises partitioning telemetry `$producer` per sensor/device ID. |
| `PRODUCER_HOTSPOT_SKEW` | `OPTIMIZATION` | Live `$producer` skew across CEL shards exceeds `5.0x` (`UniqueProducers >= 2`), limiting multi-core speedup. |
| `CEL_GATE_DROP_ANOMALY` | `OPTIMIZATION` | Live CEL counters show `>= 10` triggers received with `100%` filtered out by `trigger_condition` (`0` emitted). Prompts verifying gate thresholds via `cel-reactor dry-run`. |
| `PROFILE_ERROR_RATE_HIGH` | `WARNING` / `CRITICAL` | Aggregated `AICognitiveProfile` or `RESTExecutionProfile` samples (`>= 5`) show `>= 20%` (`WARNING`) or `>= 50%` (`CRITICAL`) execution failures. Recommends `<engine>-reactor profile --include-samples`. |

---

## 3. Common Workflows

### Offline Pre-Deployment Audit (CI / Local Bundles)
```bash
# Audit an exported MAS bundle + BPR plugin manifest with smoke plans
bindu-studio reactors advise \
  --solution-file ./bundles/potato_mas_solution.bundle.json \
  --reactors-file ./bindu-modbus-plugin/plugin.json \
  --smoke-plan

# Audit offline split files and emit machine-readable JSON
bindu-studio reactors audit-solution \
  --reactors-file ./poc_cel_reactor_config.json \
  --reactors-file ./poc_semantic_reactor_config.json \
  --message-types-file ./poc_message_types.json \
  --json
```

### Live Cluster Audit & End-to-End Smoke Verification
```bash
# Audit all reactors & runtime liveness for a live MAS solution
bindu-studio reactors advise \
  --solution potato-processing-solution \
  --auth console:SuperSecret1

# Publish synthetic trigger event via MQTT and verify correlated output in v_messages
bindu-studio reactors advise \
  --reactor potato-immediate-fryer-actuator \
  --smoke-test --yes \
  --smoke-timeout 10s \
  --auth console:SuperSecret1
```
