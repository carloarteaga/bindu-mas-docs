# ⚡ Bindu Doctor Benchmark — Semantic Latency & Bottleneck Guide

## 1. Overview & Purpose

**Bindu Doctor Benchmark** measures the real-world performance of Bindu's Semantic Event Processing Network (SEPN) directly from persisted messages in the SQLite WAL ledger (`v_messages`) or exported `message-samples` snapshots.

It answers four operational and architectural questions in one unified view:
1. **Per-Agent Latency Breakdown (`cel`, `rest`, `semantic-ai`, `bpr`)**: How much time each reactor or BPR plugin spends in SQLite context hydration, expression evaluation, external I/O (HTTP / LLM inference), and IPC/runtime overhead (`p50`, `p95`, `p99`, `avg`, `max`, token usage, retries, errors, and fan-out ratio).
2. **Node-to-Root Transit Latency (`$arriveTime - $when`)**: How long messages take to travel from edge gateways (`node-1`, `bindu-pi3-uno`, etc.) to `bindu-root`, cross-referenced with `MessagePong.rtt_ms` (`Ping RTT / 2`) to separate network latency from `routingQueue` backlog and **clock skew**.
3. **End-to-End Semantic Flow Chains (`Type1 -> Agent1 -> Type2 -> Agent2 -> Type3`)**: Reconstructs causal execution paths defined in the [Ontology](./ontology_user_guide.md) DAG, measuring step-by-step share of E2E latency, completion rates, and drop points.
4. **Diagnostic Bottleneck Advisor (Human & AI-Ready)**: Automatically detects anti-patterns (e.g., an LLM reactor receiving raw high-frequency telemetry without a CEL Horn Clause gate, heavy `context_query` hydration, REST retry storms, or NTP drift) and emits structured reconfiguration hints.

```mermaid
flowchart LR
    Edge["📦 Edge Node ($when, RFC3339Nano)"] -->|"$correlation_id, $causation_id, $trace_timing"| Agent1{{"🔀 CEL / 🔌 BPR"}}
    Agent1 -->|"mTLS MQTT (Node -> Root)"| Root["⚛️ Root Ledger ($arriveTime)"]
    Root --> Agent2(["🧠 Semantic AI / 🌐 REST"])
    Agent2 -->|"AICognitiveProfile / RESTExecutionProfile"| Ledger[("SQLite v_messages")]
    Ledger --> Bench["⚡ Doctor Benchmark Engine"]
```

---

## 2. Causal Lineage & Precision Envelope Contract

To trace chains `MessageType1 -> Agent1 -> MessageType2 -> Agent2 -> MessageType3` with microsecond accuracy, Bindu stamps UTC `RFC3339Nano` timestamps (`$when`, `$arriveTime`) and propagates three optional envelope headers validated by `genericMessageSchema.json`:

| Envelope Header | Type | Meaning |
| :--- | :--- | :--- |
| `"$correlation_id"` | `string` | Root `$id` of the initial event that started the causal chain. |
| `"$causation_id"` | `string` | Immediate parent message `$id` that triggered the agent emitting this message. |
| `"$trace"` | `array[string]` | Ordered execution markers (e.g. `["cel:temp-gate", "semantic-ai:temp-advisor", "rest:ticket-hook"]`). |
| `"$trace_timing"` | `array[object]` | Per-agent execution spans: `{agent, kind, node, in_id, in_when, exec_ms, context_ms, out_when}`. |

### Correlation Modes & Precision Safeguards (`DataQuality`)
* **`exact`**: Reconstructed deterministically from `$correlation_id`, `$causation_id`, and `$trace_timing`.
* **`profile_linked`**: Linked through `AICognitiveProfile.source_event_id` and `RESTExecutionProfile.source_event_id`.
* **`heuristic` / `mixed`**: Fallback for legacy samples lacking `$causation_id`; matches `MessageType1 -> MessageType2` by `$producer` / `$node-exec` within `--match-window` (default `5s`).
* **Non-Dilution of Legacy Samples**: When exact `$trace_timing` spans (or `RFC3339Nano` transit timestamps) exist for an agent or node, `1s`-truncated legacy samples are excluded from latency percentiles (`p50/p95/p99`) so historical `0.00ms` rounding does not distort real sub-millisecond performance.
* **Authoritative Error Rate & Resolved `ErrorEvent` Exclusion**:
  * Agents with authoritative execution profiles (`RESTExecutionProfile`, `AICognitiveProfile`) compute `EXECS` and `ERR%` directly from `execution_status` on the measured profile set rather than double-counting `ErrorEvent` rows on top of successful profile latencies.
  * Active `ErrorEvent` queries are bounded independently from profile queries so error bursts never evict `RESTExecutionProfile` or `AICognitiveProfile` rows from the analysis window.
  * `ErrorEvent` records marked `status = "fixed"` or `status = "deleted"` (via Console or `bindu-studio error-event fix`) are immediately excluded from `Summary.ErrorEvents`, agent error attribution, and advisor checks. Runtime `slog` errors (`source_component = "logger"`) without an explicit `reactor_id` or `plugin_id` do not inflate agent `ERR%`.
* **Data Coverage Diagnostics (`skip_reasons`)**: Explains when domain messages lack `$trace_timing`, when legacy `1s` transitions were excluded/rounded, or when all traffic originated locally on root.
* **`ErrorEvent` Penalty & Sub-Millisecond / Custom Chain Fidelity**: Unattributed active `ErrorEvent`s reduce `SystemHealthScore` and surface in the Diagnostic Advisor (`ledger-error-events`); `AICognitiveProfile` / `$trace_timing` preserves sub-millisecond `ExtIO Avg`; installed BPR manifests resolve remote node `SubKind`; E2E percentiles fall back to positive step latency sums when coarse timestamps invert; and `selective gate` diagnostics separate expected pre-gate CEL shedding from post-gate completion drops (e.g., mid-window OTA plugin deployment).
* **Clearer Header Counters**: CLI reports `Measurable: agents=<active_agents> (samples=<latency_samples>)` so distinct active agent count and sample count are unambiguous. Once an underlying bug is resolved, run `bindu-studio error-event fix --origin-producer <agent> --yes` (or use **✏️ Edit / Fix** in the Console Error Events modal) to clear stale active errors immediately. See [error_events_user_guide.md](./error_events_user_guide.md).

---

## 3. Web Console: `⚡ Doctor Benchmark` Dashboard

You can launch the interactive Benchmark modal from three places in the Bindu Console:
1. **`🚀 Publish Message` → `⚡ Doctor Benchmark`** (pre-filters by the currently selected Message Type and active MAS Scope).
2. **`🧬 Ontology` → `⚡ Doctor Benchmark`** (inherits Solution, Time Range, and Message Types filters).
3. **`💠 Mesh Config` → `🕸️ Inspect Mesh Topology` → `⚡ Doctor Benchmark`** (inherits Solution, Agent Type, and Message Types filters).

### 3.1 Filtering Controls
* **📦 Solution**: Strictly scopes agents, BPR plugins, Message Types, `ErrorEvent`s, SQL queries, and flow chains to the active `MASSolutionSet` (synchronized with `BinduMASScope`).
* **⏱️ Range**: `Last 1 Hour`, `Last 24 Hours` (default), `Last 7 Days`, `Last 30 Days`, or `All Samples`.
* **🖥️ Node**: Filter transit and executions to a specific gateway node (e.g., `node-1`, `root`).
* **🤖 Agents**: Toggle any combination of `🔀 CEL`, `🌐 REST`, `🧠 Semantic AI`, and `🔌 BPR`.
* **✉️ Types**: Searchable multi-select combobox to isolate flows involving one or more `MessageTypes`.
* **🔀 Flow**: Substring filter on chain signatures (e.g., `TempReading ->`).
* **💤 Show Idle (0 execs)**: Toggle whether configured agents with `0` executions in the selected window appear in the active matrix (by default they are grouped cleanly inside the collapsible **Configured Idle Agents** drawer).

### 3.2 Dashboard Tabs & Exports
* **ℹ️ Data Coverage Banner**: Appears automatically whenever `data_quality.skip_reasons` detects excluded legacy `1s` transitions, missing `$trace_timing` spans, or zero remote transit samples.
* **📊 Overview & Advisor**:
  * **KPI Strip**: System Health Score (`0-100`), Events/Throughput (`msg/s`), Flow Completion `%` (separating intentional **`Gated`** CEL trigger-condition branches from pipeline failures), E2E `p50/p95`, Node → Root `p50/p95`, and Data Quality (`CorrelationMode`, Sub-second `%`, measurable agent count).
  * **Charts**: Stacked bar chart breaking down per-agent latency (`Hydration`, `Eval/CEL`, `External IO`, `Other/IPC`), plus Node → Root `p50`/`p95` overlaid against `Ping Half-RTT`.
  * **Diagnostic Advisor**: Severity-graded cards (`🔴 Critical`, `🟡 Warning`, `🔵 Info`) with concrete **Reconfiguration Hints**. Exact error attribution (`origin_producer`, `ReactorID:`, JSON `plugin_id`/`reactor_id`, and whole-token boundaries) prevents prefix collisions between agents.
  * **🧪 What-If CEL Pre-Filter Simulator**: Enter a candidate CEL `trigger_condition` (with optional Input Type and Target AI Agent ID) to evaluate counterfactual event shedding, token savings, and global decision latency drops (`p50` / `p95`) directly against real ledger samples without running live LLM inference.
* **🤖 Agents (CEL / REST / AI / BPR)**: Summary cards per active runtime category and full per-agent matrix formatted cleanly in **`µs`**, **`ms`**, **`s`**, or **`—`** (when unmeasured). Real installed BPR bundles are loaded from `<plugin-id>/<version>/manifest.json` (excluding internal core system plugins and synthetic orchestrator adapters), including execution accounting for pure cron/source BPR emitters.
* **📡 Node → Root Transit**: Edge-to-root latency table, queue overhead (`p50 - PingHalfRTT`), live node **RAM Free** telemetry from `MessageState`, clock skew flags, and per-`MessageType` transit badges.
* **🧬 End-to-End Flows & Traces**: Select any discovered chain to render an annotated **Mermaid** latency flowchart (`% E2E`, `p50`, `p95`), step waterfall table, `selective gate` badges for zero-error conditional Horn-clause branches, and expandable **Sample Trace Instances** (slowest and dropped traces).
* **🤖 Copy AI Context / ⬇️ JSON / ⬇️ Markdown**: Copies or downloads the compact AI-ready summary or full `BenchmarkReport` for LLM root-cause analysis.

---

## 4. CLI Operation: `bindu-studio doctor benchmark`

`bindu-studio doctor benchmark` (aliases: `bench`, `perf`) shares the exact same analytics engine as the Web Console, querying live `v_messages` via `POST /api/v1/messages/sql` (or reading an offline `message-samples` JSON bundle with `--samples-file`).

```bash
# 1. Full benchmark over the last 24 hours
bindu-studio doctor benchmark --range 24h

# 2. Filter by MessageTypes and specific agent categories
bindu-studio doctor benchmark --types TempReading,TempAlert --agent-type cel,semantic-ai

# 3. Scope to a MAS solution and emit AI-ready JSON
bindu-studio doctor benchmark --solution industrial-potato-mas --json

# 4. Offline benchmark from exported message-samples JSON -> Markdown file
bindu-studio doctor benchmark --samples-file ./message-samples.json --format md --out ./bench.md

# 5. CI / E2E SLO gate (fails with exit != 0 if critical bottleneck or E2E p95 > 500ms)
bindu-studio doctor benchmark --range 1h --fail-on-issue --slo-ms 500

# 6. Counterfactual What-If CEL pre-filter simulation over a production snapshot
bindu-studio doctor benchmark --samples-file ./message-samples.json --message-types ./poc_message_types.json --what-if-cel "payload.temp > 80.0" --what-if-type TempReading
```

### Flags Reference
| Flag | Short | Default | Description |
| :--- | :---: | :---: | :--- |
| `--range` | `-r` | `24h` | Time window preset: `1h`, `24h`, `7d`, `30d`, `all` (or Go duration). |
| `--start` | `-s` | `""` | Explicit start timestamp (RFC3339). |
| `--end` | `-e` | `""` | Explicit end timestamp (RFC3339). |
| `--types` | `-t` | `""` | Comma-separated `MessageType` filter. |
| `--agent-type` | `-a` | `all` | Comma-separated agent types: `all`, `cel`, `rest`, `semantic-ai`, `bpr`. |
| `--agent` | | `""` | Comma-separated specific reactor/plugin IDs. |
| `--node` | | `""` | Comma-separated gateway node IDs. |
| `--solution` | | `""` | MAS Solution ID or slug (strictly isolates solution agents, plugins, types, errors, and chains). |
| `--flow` | | `""` | Substring filter for chain signature (`Type1 -> ...`). |
| `--include-idle` | | `false` | Include configured agents with `0` executions in active benchmark tables. |
| `--samples-file` | | `""` | Analyze an offline `message-samples` JSON file without querying live root. |
| `--message-types` | | `""` | Optional `poc_message_types.json` path for offline schema ontology resolution with `--samples-file`. |
| `--what-if-cel` | | `""` | Simulate inserting a CEL `trigger_condition` gate before a Semantic AI reactor (quantifies shed rate, tokens saved, and global p50/p95 drop). |
| `--what-if-agent` | | `""` | Target Semantic AI reactor ID for `--what-if-cel` (auto-inferred when omitted). |
| `--what-if-type` | | `""` | Target trigger `MessageType` for `--what-if-cel` (auto-inferred when omitted). |
| `--limit` | | `5000` | Maximum number of recent ledger rows to analyze. |
| `--match-window` | | `5s` | Heuristic correlation window for legacy samples. |
| `--json` | | `false` | Emit structured JSON (`BenchmarkReport` + `ai_context_summary`). |
| `--format` | `-f` | `text` | Output format: `text`, `json`, `md`. |
| `--out` | `-o` | `""` | Write report to file path instead of stdout. |
| `--fail-on-issue` | | `false` | Exit non-zero on critical bottleneck or `--slo-ms` breach. |
| `--slo-ms` | | `0` | Optional E2E `p95` threshold in milliseconds (used with `--fail-on-issue`). |

---

## 5. Interpreting Diagnostic Advisor Findings

| Issue ID / Category | What It Means | Recommended Reconfiguration |
| :--- | :--- | :--- |
| `subsecond-precision-loss` | Legacy samples lack `RFC3339Nano` fractional digits. | Upgrade nodes/root to emit `RFC3339Nano` timestamps. |
| `clock-skew-*` | `$arriveTime < $when` on root for messages from an edge node. | Enable/sync NTP (`chrony` / `systemd-timesyncd`) on gateway and root. |
| `transport-backlog-*` | `Node -> Root` `p95` is >5x `PingHalfRTT` (or >1000ms). | Check BadgerDB/routingQueue backlog and ensure telemetry never sets `"child"` routing. |
| `heavy-hydration-*` | SQLite `context_query` takes >50ms or >35% of reactor runtime (enriched with `MessageState` RAM telemetry when low free RAM contributes to page-cache eviction). | Filter by `"$type"` and `"$producer"` with bounded `LIMIT` to hit `idx_messages_triplet_arrive`; reduce `history_count` if node free RAM is low. |
| `node-memory-pressure-*` | Node `MessageState` reports `< 128 MB` available RAM or `>= 90%` memory usage (`critical` at `< 64 MB` / `>= 95%`). | Keep local SLM `max_concurrency=1`, use `retentionMode="count"`, or offload Semantic AI inference to root. |
| `ai-ungated-*` / `ai-latency-*` | LLM/SLM reactor is triggered directly by raw high-rate telemetry or `p95 > 5s`. | Insert a sub-millisecond CEL Horn Clause pre-filter (`Msg -> CEL -> Trigger -> AI`) and quantify savings with `--what-if-cel`, or use a local edge SLM. |
| `ai-semantic-drift-*` | `>= 20%` of Semantic AI/REST runs require post-hoc schema coercion (`coerced_fields` in `AICognitiveProfile`). | Tighten `system_instruction`, `response_format` `json_schema`, or System One `questions`, then run `semantic-ai-reactor dry-run`. |
| `ai-prefix-cache-bust-*` | Dynamic per-event placeholders (`{{.trigger_event}}`, `{{.history}}`, etc.) are placed inside `system_instruction`. | Keep `system_instruction` static so local SLM radix/KV prefix caches hit across requests; move volatile fields into `semantic_prompt_template`. |
| `ai-latency-regression-*` | Second-half `inference_latency_ms` `p50` jumped `>= 2x` (`+200ms`) without a proportional `prompt_tokens` increase. | Inspect local SLM keep-alive, prefix-cache invalidation, model reloads, or concurrent contention. |
| `rest-retries-*` | >=10% of REST reactor calls trigger HTTP retries. | Tune `request.timeout` / `retry_policy`, inspect external API health, or debounce with CEL. |
| `cel-slow-*` | CEL reactor `p95 > 25ms` (exceeding microsecond budget). | Optimize `context_query` and verify `MessageType` retention uses `count` instead of `days`. |
| `cel-shard-collapse` | Multiple CEL worker shards are configured, but `$producer` cardinality collapses execution onto a single shard (`ShardCollapseRisk`). | Emit distinct per-device/per-sensor `$producer` keys instead of generic `"root"`; verify via `bindu-studio cel-reactor profile`. |
| `cel-mailbox-drops` | Live `executioneng` reports dropped envelopes or delivery timeouts for `CELReactorPlugin`. | Run `bindu-studio system-config execution advise --apply` to raise mailbox depth / warn thresholds. |
| `cel-queue-congestion` | CEL actor average queue wait exceeds threshold across shards (`AvgQueueWaitMs` inflated). | Inspect `cel-reactor profile` and tune `cel_worker_shards` via `bindu-studio system-config execution advise`. |
| `fanout-*` | Output/input ratio > `3.0x` on an agent. | Add `trigger_condition` gating or debounce bursts to avoid queue amplification. |

> **Live Execution Enrichment & MCP Parity**: `doctor benchmark` automatically consumes `/api/v1/debug/execution` (`ExecutionRuntimeSnapshot`) when connected to `bindu-root`, reporting exact filtered CEL trigger counts (`FilteredOutCount` / `FilterDropRatePct`) and shard saturation. The same report is exposed read-only to AI models via the MCP tool `run_doctor_benchmark` (alongside `get_reactor_profile`).

---

## 6. Related Guides
- [`ontology_user_guide.md`](./ontology_user_guide.md) — Formal Horn Clause DAG structure and `bindu-studio ontology`
- [`publish_message_user_guide.md`](./publish_message_user_guide.md) — Publishing validated test payloads and accessing `⚡ Doctor Benchmark`
- [`queries_user_guide.md`](./queries_user_guide.md) — Read-only SQL querying over `v_messages`
- [`Bindu Studio — User Guide (Command Overview).md`](./Bindu%20Studio%20%E2%80%94%20User%20Guide%20(Command%20Overview).md) — Full `bindu-studio` CLI command reference
