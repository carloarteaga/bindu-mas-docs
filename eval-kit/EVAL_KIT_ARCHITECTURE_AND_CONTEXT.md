# Bindu Evaluation Kit — Scope, Architecture Context & Why This Kit Exists

This document explains **why** the Intel N95 Evaluation Kit encapsulates its setup and demo scenario in compiled Go tooling and pre-generated JSON manifests, how those manifests reflect the output of an AI Software Agent authoring session, and what `bindu-studio` operations each kit script and binary executes behind the scenes.

*(For quick-start commands, simulator usage, and N95 tuning, see [README.md](./README.md). For licensing constraints and patent notices, see [EVALUATION_LICENSE.md](./EVALUATION_LICENSE.md).)*

---

## 1. Bindu's Core Design: Built for AI Software Agents (`Agent-Authored MAS`)

Bindu was engineered so **AI Software Agents** (such as Antigravity / Agy, Claude Code, Codex, and Gemini CLI) design, validate, certify, and deploy complete Multi-Agent System (MAS) applications declaratively—rather than forcing engineers to hand-code distributed brokers, schemas, or safety wrappers from scratch.

To make AI agent generation deterministic rather than guesswork, Bindu anchors authoring agents on three pillars:

1. **Bindu Runtime & `bindu-studio` Toolchain:** A Go-native core (`bindu-root`, `bindu-node`) paired with `bindu-studio`, which validates JSON schemas, compiles Google CEL expressions, enforces SQLite WAL query contracts, executes dry-run simulations (`cel-reactor dry-run`, `semantic-ai-reactor dry-run`, `dashboard dry-run`), certifies external BPR plugins, and manages OTA fleet rollouts.
2. **Fixed Canonical Context (`public/console/docs/BINDU.md`):** A strict operational contract (`Rule of 6 Artifacts`, 5-phase deployment pipeline, `$producer` retention partitioning, zero-plaintext secret resolution, and Horn Clause deductive separation: *AI perceives, Math acts*).
3. **Pedagogical Corpus for AI Agents:** A living knowledge foundation of over 80 canonical guides and 13 full end-to-end interactive reference solutions across diverse industrial and enterprise domains (Industry 4.0, Logistics & Cold Chain, Fisheries, Financial, M2M, Edge CV, and Multimodal LLMs). This structured corpus acts as the formal ground-truth curriculum that instructs AI Developer Agents, enabling them to comprehend schema grammars, author process-isolated BPR plugins, configure CEL/AI reactors, and deploy declarative fleets instantaneously under deterministic dry-run verification.

---

## 2. Why `cmd/bindu-eval-setup` and `solutions/` Were Created

Evaluating Bindu on edge hardware (such as an Intel N95 mini PC) should not require first installing an AI coding assistant, configuring repository context, or consuming LLM API credits just to bootstrap a working multi-node MAS.

`bindu-eval-setup` and the canned `solutions/grid-substation-guard/` bundle eliminate that barrier:
- **Zero-Agent Evaluation:** An AI Software Agent (**Agy**) authored and certified the `grid-substation-guard` artifacts once using Bindu's Pedagogical Corpus and `bindu-studio` dry-run toolchain. Those validated artifacts ship directly inside `solutions/grid-substation-guard/`.
- **Deterministic Automation in Go:** `cmd/bindu-eval-setup` encapsulates what an interactive agent session would normally do—PKI generation, mTLS mesh wiring, secret vault storage, schema propagation, reactor deployment, presence verification, and ISO/air-gap auditing—into a single standalone binary so hardware evaluators can go from zero to a live 2-node cluster (`root` + `node-1` count as the 2 nodes) in under two minutes.

---

## 3. What `bindu-eval-setup` Actually Executes Under the Hood

Rather than hiding proprietary magic, `./bin/bindu-eval-setup` (`cmd/bindu-eval-setup/`) simply orchestrates standard Bindu configurations and invokes the exact same **`bindu-studio`** CLI commands an AI Developer Agent executes:

### Phase A — Sandbox Materialization & PKI Bootstrap (`tls_mesh.go`)
1. Validates `./config/license.key` (offline by default with `--refresh-license=false`; passing `--refresh-license=true` checks GitHub with a 5s timeout) and stages canonical split-layout directories under `./root/` and `./node-1/`, copying the license to `./root/runtime/installer-token.json`.
2. Detects host IPv4 (`--ip`), allocates non-conflicting local ports for Console, Studio, mTLS mesh MQTT, MQTT integration ingress (`bindu/in`), WebSocket, and REST SQL query, writing `binduConfig.json`, `mesh.json`, and `last_parent.json`.
3. Generates an offline sandbox Root CA (`ca.crt`) and leaf mTLS certificates (`root.crt`/`root.key` for `root`; `server.crt`/`server.key` for `node-1`).
4. Resolves the inference backend (`auto`, `ollama`, `cloud`, or `mock`). When `--ai-mode=cloud` is selected, secrets are never written in plaintext to JSON manifests; `bindu-eval-setup` invokes:
   ```bash
   bindu-studio access-control secrets set EVAL_CLOUD_API_KEY --stdin --yes --base-dir ./root
   ```
   and emits `./run/effective_semantic_reactor_config.json` referencing `"api_key_secret": "secret:EVAL_CLOUD_API_KEY"`.

### Phase B — Declarative MAS Deployment via `bindu-studio` (`main.go`)
Once `bindu-root` responds on `/api/v1/lifecycle/status`, `bindu-eval-setup` drives the standard Bindu deployment pipeline via `bindu-studio`:

1. **Deploy Level 0 Schemas to Root and Sync Edge Node Before Boot:**
   ```bash
   bindu-studio message-types merge \
     --in-path ./solutions/grid-substation-guard/poc_message_types.json \
     --all --yes --base-dir ./root --auth <user:pass>
   ```
   Copies `messageTypesConfiguration.json` and `accessControlConfig.brs` to `./node-1/runtime/config/` before `bindu-node` starts.
2. **Deploy CEL Reactors, Semantic AI Reactor, Dashboards & Solution Manifest:**
   ```bash
   bindu-studio cel-reactor merge \
     --file ./solutions/grid-substation-guard/poc_cel_reactor_config.json \
     --yes --base-dir ./root --auth <user:pass>

   bindu-studio semantic-ai-reactor merge \
     --in-path ./run/effective_semantic_reactor_config.json \
     --yes --base-dir ./root --auth <user:pass>

   bindu-studio dashboard merge \
     --file ./solutions/grid-substation-guard/poc_dashboards.json \
     --yes --base-dir ./root --auth <user:pass>

   bindu-studio solution register \
     --file ./solutions/grid-substation-guard/solution.json \
     --force --yes --base-dir ./root --auth <user:pass>
   ```
3. **Reload Engine Execution Subscriptions & Link `node-1`:**
   Waits for SQLite WAL persistence of `CELReactorSet` and `AISemanticReactorSet`, cleanly restarts `bindu-root` so `executioneng` registers dynamic input subscriptions (`SubstationTelemetry`, `GridAnomalyTrigger`, `GridRiskAssessment`), starts `bindu-node`, and seeds/verifies `NodePresence` (`node-1`) and `ParentPresence` (`root`) in `v_messages`.

### Phase C — Audit, Conformance & Zero-Egress Verification (`audit_airgap.go`)
When `--audit` / `--test-airgap` is run, `bindu-eval-setup` executes native `bindu-studio` tooling and kernel socket inspection:
```bash
bindu-studio doctor benchmark --root-url http://127.0.0.1:<studio_port> --auth <user:pass> --format md
bindu-studio iso audit --standard all --base-dir ./root --format json
bindu-studio mesh health --base-dir ./root --auth <user:pass>
```
Alongside read-only SQL queries against `POST /api/v1/messages/sql` (`v_messages` lineage inspection for `$correlation_id`, `$causation_id`, `$trace`) and `/proc/<pid>/fd` + `/proc/net/{tcp,tcp6,udp,udp6}` socket inspection to produce `./EVALUATION_REPORT.md`.

> **Interpreting `doctor benchmark` & Expected Mid-Window OTA Warning:**
> Because `grid-telemetry-cel-gate` is a **selective gate**, nominal `SubstationTelemetry` readings are intentionally absorbed with `0` LLM calls and do **not** continue downstream. Therefore `Started` vs. end-to-end completion (`~10%` in `--scenario mixed`) measures selective admission filtering, **not** message drops.
>
> Likewise, if you run `bindu-eval-sim` **before** `./ota-offline-pack/run-ota-offline.sh`, those pre-OTA anomalies complete up to `BreakerSetpointCmd` on `root` while `bindu-grid-watchdog-plugin` is not yet installed on `node-1`. Running `bindu-eval-sim` again after the OTA rollout and executing `--audit` evaluates both pre-OTA and post-OTA anomalies in the same ledger window, so `doctor benchmark` emits an expected warning such as:
> `[WARNING] Post-gate completion <X>% (<post-OTA>/<total anomalies> passed gate)` (e.g., `27.3% (3/11)` with `Health Score: 92/100`).
> To isolate a pure post-OTA 100% pipeline check (`Health Score: 100/100`), run `./bindu-eval-setup --reset` after validating OTA (or run OTA before the simulator, or measure after a fresh window) so every triggered anomaly executes with `bindu-grid-watchdog-plugin` already active on `node-1`.

*(Lifecycle helpers in the same binary—an interactive wizard when launched without arguments on a TTY, `--systemd=true` unit installation for `bindu-eval-root.service` and `bindu-eval-node.service`, `--stop`, and `--reset`—control `bindu-root`, `bindu-node`, and `bindu-eval-mock` via `./run/` PID files or systemd.)*

---

## 4. What `bindu-eval-sim` Does (`Telemetry Ingress & Mock LLM Server`)

`./bin/bindu-eval-sim` (`cmd/bindu-eval-sim/main.go`) encapsulates the two synthetic endpoints needed to evaluate the sandbox without physical substation sensors or paid LLM APIs:

1. **MQTT TLS Telemetry Injector (default mode):**
   Reads active endpoints, credentials, and `./root/runtime/tls/ca.crt` from `./run/eval-state.json`, publishes `SubstationTelemetry` payloads directly onto `bindu/in` over TLS (`paho.mqtt.golang`), and queries `POST /api/v1/messages/sql` to verify how many nominal readings CEL absorbed (`leaks=0`) vs. how many anomalies propagated through `GridAnomalyTrigger -> GridRiskAssessment -> BreakerSetpointCmd`.
2. **Intentional-Overshoot Mock OpenAI Server (`--serve-mock`):**
   Launched by `bindu-eval-setup --ai-mode=mock` on `127.0.0.1:<mock_port>`, serving `/healthz`, `/v1/models` (`mock-grid-guard`), and `/v1/chat/completions`. On critical grid excursions, it deliberately proposes out-of-bounds actuator values (`recommended_tap_kv: 15.20`, `recommended_breaker_pct: 12.0`) so evaluators empirically observe `grid-breaker-clamp-actuator` deterministically clamping setpoints back inside `[13.1, 14.5] kV` and `[25.0, 100.0]%`.

---

## 5. Offline OTA Rollout Pipeline (`ota-offline-pack/run-ota-offline.sh`) & BPR Watchdog Plugin

To demonstrate zero-internet edge software delivery, `./ota-offline-pack/run-ota-offline.sh` reads sandbox credentials from `./run/eval-state.json` and drives the Bindu **Offline Runtime OTA Triptych** onto `node-1` using explicit `bindu-studio` commands:

1. **`[1/5]` Merge Plugin Schema into `root` and Sync `node-1`:**
   ```bash
   ./root/bin/bindu-studio message-types merge \
     --in-path ./ota-offline-pack/bindu-grid-watchdog-plugin/message_types.json \
     --all --yes --base-dir ./root --auth <user:pass>
   cp ./root/runtime/config/messageTypesConfiguration.json ./node-1/runtime/config/messageTypesConfiguration.json
   ```
2. **`[2/5]` Stage and Assign the Certified BPR Plugin Bundle (`linux/amd64` or `linux/arm64`) to `node-1` only:**
   ```bash
   ./root/bin/bindu-studio plugin import \
     ./ota-offline-pack/bindu-grid-watchdog-plugin-1.0.0.tar.gz \
     --base-dir ./root
   ./root/bin/bindu-studio plugin register \
     --plugin bindu-grid-watchdog-plugin --target node --node node-1 \
     --base-dir ./root
   ```
3. **`[3/5]` Accept Pre-Rollout Runtime Baseline:**
   ```bash
   ./root/bin/bindu-studio runtime baseline accept \
     --yes --base-dir ./root --note "offline ota pre-rollout baseline"
   ```
4. **`[4/5]` Commit Desired Fleet Runtime State:**
   ```bash
   ./root/bin/bindu-studio runtime desired commit \
     --base-dir ./root --note "offline OTA bindu-grid-watchdog-plugin 1.0.0"
   ```
5. **`[5/5]` Execute Runtime Update Wizard Against `node-1` (Local HTTPS Delivery):**
   ```bash
   ./root/bin/bindu-studio runtime update wizard \
     --nodes node-1 --yes --base-dir ./root --auth <user:pass>
   ```

Inside `ota-offline-pack/bindu-grid-watchdog-plugin/` (`main.go`, `plugin.json`), **`bindu-grid-watchdog-plugin`** implements Bindu's process-isolated `bpr/v1` stdin/stdout SDK (`sdk.Run`): its `OnEvent` handler consumes downstream `BreakerSetpointCmd` messages (arming watchdog state per substation), while its `@every 10s` `OnTrigger` cron schedule emits `GridWatchdogHeartbeat` upstream over the mesh.

---

## 6. What Agy Authored in `solutions/grid-substation-guard/`

Each file inside `./solutions/grid-substation-guard/` corresponds to Bindu's declarative **Rule of 6 Artifacts** compiled during an AI agent authoring workflow:

| File | Authored Semantic Responsibility |
|---|---|
| `poc_message_types.json` | Defines the 4 typed domain contracts (`SubstationTelemetry` bottom-up `["local","parent"]` with `count: 50` rolling retention; `GridAnomalyTrigger`; `GridRiskAssessment`; and downstream `BreakerSetpointCmd` `["local","child"]`). |
| `poc_cel_reactor_config.json` | Implements two deterministic Go CEL reactors: `grid-telemetry-cel-gate` (sub-millisecond admission filter absorbing nominal `59.85–60.15 Hz` / `< 75 C` frames at 0 LLM tokens) and `grid-breaker-clamp-actuator` (enforcing `ai.clamp` safety bounds `[13.1, 14.5] kV` and `[25.0, 100.0]%` and setting `$node-dest: "node-1"`). |
| `poc_semantic_reactor_config.json` | Configures `grid-risk-assessor` (`AISemanticReactorSet`) using bounded SQL Zero-RAG hydration (`LIMIT 5` recent `SubstationTelemetry` rows for `$producer`) and schema-coerced `GridRiskAssessment` emission. Concurrency is capped (`max_concurrency: 1`) for N95 thermal headroom. |
| `poc_dashboards.json` | Declares 3 SQL-driven HTMX Console views over `v_messages`: `grid-substation-telemetry-monitor`, `grid-breaker-actuation-audit` (showing clamped outputs and causal lineage), and `grid-ai-cognitive-profiler` (`AICognitiveProfile` metrics). |
| `solution.json` / `solution.bundle.json` | Registers the `MASSolutionSet` inventory (`grid-substation-guard` v1.0.0) and packages the full portable bundle validated by `bindu-studio solution validate --strict`. |

---

## 7. Moving from Canned Evaluation to Custom Agent-Authored Solutions (and Maintainer Scripts)

After validating Bindu with the packaged runtime and tools (`bin/bindu-root`, `bin/bindu-node`, `bin/bindu-studio`, `bin/bindu-eval-setup`, `bin/bindu-eval-sim`, and `ota-offline-pack/run-ota-offline.sh`), building a solution for your own industrial, logistics, vision, or telemetry domain follows the exact same workflow:
1. Point an AI Software Agent at `public/console/docs/BINDU.md` and the Pedagogical Corpus in the full Bindu repository.
2. Describe your domain invariants, telemetry cadence, and downstream actions.
3. The agent authors new `poc_*.json` manifests and BPR plugins, validates every hop with `bindu-studio ... dry-run`, and deploys cleanly via `bindu-studio`—without changing a single line of the Bindu core engine.

*(In the core repository, two maintainer helper scripts reproduce and maintain these release artifacts: `scripts/build-n95-eval-kit.sh [amd64|arm64|all]` compiles all 5 binaries with `-trimpath`, issues the 60-day `license.key`, validates MAS artifacts & certifies `bindu-grid-watchdog-plugin` for the target architecture, and packages the `.tar.gz` + `.sha256`; `scripts/refresh-eval-license.sh` renews `license.key` via `cmd/bindu-lic` for monthly publication.)*
