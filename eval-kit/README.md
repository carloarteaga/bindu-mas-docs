# Bindu Intel N95 & ARM64 Evaluation Kit (`latest` — `linux/amd64`, `linux/arm64`)

Self-contained edge evaluation sandbox for **Intel N95 / x86_64 industrial gateways** (`linux/amd64`) and **ARM64 gateways / Apple Silicon VMs** (`linux/arm64`).
This kit installs the **complete, full-featured Bindu Core runtime** (identical to production builds—no disabled engine modules, protocols, or auditing capabilities); its only restrictions are the evaluation topology limit (`max_nodes=2`, where `root` and `node-1` count as the 2 nodes) and the evaluation usage terms specified in [EVALUATION_LICENSE.md](./EVALUATION_LICENSE.md).

---

## 1. Kit Contents

| Path | Purpose |
|---|---|
| `bin/bindu-root` | Core Root control plane, MQTT/TLS broker, SQLite WAL ledger, CEL & AI orchestrators |
| `bin/bindu-node` | Edge gateway runtime (`node-1`) linked to `root` over mTLS |
| `bin/bindu-studio` | Declarative compiler, validator, vault, benchmark, ISO auditor, and OTA CLI |
| `bin/bindu-eval-setup` | Orchestrator for licensing, IP/presence reconciliation, AI backend setup, service lifecycle, and auditing |
| `bin/bindu-eval-sim` | Industrial MQTT telemetry simulator (`bindu/in` over TLS) + lightweight OpenAI-compatible mock server |
| `solutions/grid-substation-guard/` | Complete microgrid protection MAS (`solution.json`, `solution.bundle.json`, schemas, CEL/AI reactors, dashboards) |
| `ota-offline-pack/` | Pre-certified `bindu-grid-watchdog-plugin-1.0.0.tar.gz` + script for 100% offline OTA rollout |
| `config/license.key` | Bundled 60-day evaluation license (`max_nodes=2`: `root` + `node-1` count as the 2 licensed nodes; offline by default; pass `--refresh-license=true` to check GitHub) |
| `EVALUATION_LICENSE.md` | Evaluation terms, non-production disclaimer, and USPTO **Patent Pending (`64/215,969`)** notice |
| `EVAL_KIT_ARCHITECTURE_AND_CONTEXT.md` | Explains Bindu's AI-Agent authoring model, how `bindu-eval-setup` wraps `bindu-studio`, and why the canned solution exists |

---

## 2. Download, Verification & Quick Start

Download the latest release from [GitHub Releases (`releases/latest`)](https://github.com/carloarteaga/bindu-mas-docs/releases/latest):
- **`linux/amd64` (Intel N95 / x86_64):**
  - Archive: https://github.com/carloarteaga/bindu-mas-docs/releases/latest/download/bindu-n95-eval-kit-linux-amd64.tar.gz
  - SHA-256: https://github.com/carloarteaga/bindu-mas-docs/releases/latest/download/bindu-n95-eval-kit-linux-amd64.tar.gz.sha256
- **`linux/arm64` (ARM64 / Apple Silicon Linux VMs):**
  - Archive: https://github.com/carloarteaga/bindu-mas-docs/releases/latest/download/bindu-n95-eval-kit-linux-arm64.tar.gz
  - SHA-256: https://github.com/carloarteaga/bindu-mas-docs/releases/latest/download/bindu-n95-eval-kit-linux-arm64.tar.gz.sha256

Verify the release archive integrity before extracting (`linux/amd64` or `linux/arm64`):
```bash
# For Intel N95 / x86_64 (replace amd64 with arm64 for ARM64 gateways / Apple Silicon Linux VMs)
sha256sum -c bindu-n95-eval-kit-linux-amd64.tar.gz.sha256
tar -xzf bindu-n95-eval-kit-linux-amd64.tar.gz
cd bindu-n95-eval-kit
```

Run from the extracted kit directory (`./bindu-n95-eval-kit/`):

> **Local Sandbox Credentials Note:** On first setup, `bindu-eval-setup` generates a random console password for user `console` and stores it in `./run/eval-state.json` (printed at the end of setup). You can override it with `--auth user:pass`. Do not expose evaluation credentials on untrusted networks.

### Option A — Interactive Wizard
```bash
./bindu-eval-setup
```

### Option B — Local Ollama (`auto` or `ollama`)
Recommended on Intel N95 (16 GB RAM, 4 cores) with `qwen2.5:1.5b` or `llama3.2:1b` (`1.5b`–`3b` recommended for >90% JSON schema completion; `qwen2.5:0.5b` can also be used for ultra-fast CPU latency & fail-closed gating checks):
```bash
# Auto-detects Ollama at http://127.0.0.1:11434/api/tags (falls back to mock if absent)
./bindu-eval-setup --ai-mode=auto

# Or pin an explicit Ollama model:
./bindu-eval-setup --ai-mode=ollama --ai-model=qwen2.5:1.5b
```

### Option C — Cloud OpenAI-Compatible Endpoint (`cloud`)
Stores the API key encrypted in `root/runtime/config/accessControlConfig.brs` (`secret:EVAL_CLOUD_API_KEY`) — never written in plaintext:
```bash
export MY_CLOUD_KEY="sk-..."
./bindu-eval-setup \
  --ai-mode=cloud \
  --ai-endpoint="https://api.openai.com/v1/chat/completions" \
  --ai-model="gpt-4o-mini" \
  --ai-key-env=MY_CLOUD_KEY
```

### Option D — Offline Mock Mode (`mock`)
Zero-internet evaluation using the built-in OpenAI-compatible mock inference server (and locally vendored Web Console assets in `public/console/vendor/`):
```bash
./bindu-eval-setup --ai-mode=mock
```

### Running Under `systemd`
```bash
./bindu-eval-setup --systemd=true --ai-mode=auto
```

---

## 3. Running the Microgrid Telemetry Simulator (`bindu-eval-sim`)

The canned `grid-substation-guard` scenario implements:
1. **`SubstationTelemetry`** (`routing: ["local", "parent"]`, `retentionMode: "count"`, `retentionValue: 50`) ingested over MQTT TLS (`bindu/in`).
2. **Pre-Inference CEL Gate (`grid-telemetry-cel-gate`):** Short-circuits nominal readings (`59.85 <= frequency_hz <= 60.15 && transformer_temp_c < 75.0`) in `<1 ms` with **0 LLM tokens**; emits `GridAnomalyTrigger` only on excursions.
3. **Isolated AI Perception (`grid-risk-assessor`):** Hydrates the last 5 `SubstationTelemetry` readings for `$producer` via bounded SQL (`LIMIT 5`) and emits `GridRiskAssessment`.
4. **Post-Inference Mathematical Authority (`grid-breaker-clamp-actuator`):** Applies `ai.clamp` (`[13.1, 14.5] kV`, `[25.0, 100.0] %`) and emits `BreakerSetpointCmd` (`routing: ["local", "child"]`, `$node-dest: "node-1"`) with `$correlation_id`, `$causation_id`, and `$trace`.

Run a 30-sample mixed run (90% nominal, 10% anomalies; `--verify-timeout` auto-scales to `180s` when `ai_mode=ollama` is active in `./run/eval-state.json` and returns a non-zero exit code if any anomaly fails to complete):
```bash
./bindu-eval-sim --count 30 --interval 200ms --scenario mixed
```

Useful simulator options:
- Continuous stream until `Ctrl+C`: `./bindu-eval-sim --count 0 --interval 500ms`
- Deterministic critical excursion (`trip_relay=true` verification): `./bindu-eval-sim --count 4 --interval 500ms --scenario critical`
- Stress-test anomalies only: `./bindu-eval-sim --count 10 --interval 1s --scenario anomaly`
- Nominal-only 0-token gate verification: `./bindu-eval-sim --count 50 --interval 100ms --scenario nominal`

---

## 4. Air-Gap / Zero-Egress Audit & Report Generation

Run automated benchmarking, ISO/IEC conformance checks, causal lineage SQL verification, and `/proc` socket zero-egress auditing:
```bash
./bindu-eval-setup --audit --test-airgap
```
This produces `./EVALUATION_REPORT.md` containing:
- Message ledger counts across `SubstationTelemetry`, `GridAnomalyTrigger`, `GridRiskAssessment`, `BreakerSetpointCmd`, `AICognitiveProfile`, `NodePresence`, and `ParentPresence`
- Full causal derivation table (`$correlation_id`, `$causation_id`, `$trace`, `$node-dest`, clamped tap/breaker setpoints)
- `bindu-studio mesh health` snapshot
- `bindu-studio doctor benchmark` latency & bottleneck report
- `bindu-studio iso audit all` technical controls self-check (controls aligned with IEC 62443, ISO/IEC 25010, 27001, 42001, 20922, ISO 19111; not an external certification)
- `--test-airgap` `/proc/<pid>/fd` + `/proc/net/{tcp,tcp6,udp,udp6}` socket audit confirming zero external connections outside localhost/LAN

---

## 5. Offline OTA Rollout Validation (`./ota-offline-pack/`)

Validate the full `runtime baseline accept -> runtime desired commit -> runtime update wizard` pipeline **100% offline** by deploying the pre-certified `bindu-grid-watchdog-plugin` (`1.0.0`) onto `node-1`:
```bash
./ota-offline-pack/run-ota-offline.sh
```
Check node convergence afterward (use the credentials printed by `bindu-eval-setup` or stored in `./run/eval-state.json`):
```bash
./root/bin/bindu-studio mesh health --base-dir ./root --auth console:<password>
```

> **Note on `doctor benchmark` after mid-window OTA:** If you ran `bindu-eval-sim` *before* running `./ota-offline-pack/run-ota-offline.sh` and then ran telemetry + `--audit` afterward, anomalies emitted pre-OTA did not yet have `bindu-grid-watchdog-plugin` deployed on `node-1` to emit `GridWatchdogHeartbeat`. In that mixed pre/post-OTA ledger window, `doctor benchmark` reports an expected `[WARNING] Post-gate completion <X>% (<post-OTA>/<total>)` advisory (`Health Score: 92/100`). Run `--reset` + `setup` + OTA before `bindu-eval-sim` if you want a clean `100/100` post-OTA baseline.

---

## 6. Lifecycle Control (`--stop`, `--reset`)

- **Stop processes / services cleanly:**
  ```bash
  ./bindu-eval-setup --stop
  ```
- **Reset sandbox data/logs to repeat from a clean state:**
  ```bash
  ./bindu-eval-setup --reset
  ```

---

## 7. Intel N95 Tuning Notes

- **Concurrency (`max_concurrency: 1`):** Prevents CPU thrashing on 4-core Alder Lake-N (N95) when running local SLMs alongside Go core reactors.
- **Zero-Token CEL Pre-Gate:** Dropping ~90% of nominal 500ms telemetry in sub-millisecond CEL reduces local SLM CPU/thermal load by an order of magnitude.
- **Sliding Window Retention (`count: 50`):** Prevents unbounded SQLite WAL growth on embedded eMMC/NVMe storage while matching the bounded `LIMIT 5` `context_query`.
- **Context Window Budget:** Keep `history_count <= 5` when running quantized `qwen2.5:1.5b`–`3b` or `llama3.2:1b` (or `qwen2.5:0.5b`) on N95 to stay well within default `num_ctx` and balance >90% JSON schema completion with low CPU latency.

---

## 8. Operational & Expected-Behavior Notes

1. **Propagating New `MessageTypes` to `node-1` (`runtime` Rollout):**
   - Adding or editing message types on `root` (via HTTP API or `bindu-studio message-types`) updates `root` only. `MessageTypesSync` is intentionally removed from the system contract—edge schema synchronization is atomic via `runtime updates`.
   - To push new `MessageTypes` to `node-1` (supervised by `--supervise-node` in this kit) without copying files manually, run:
     ```bash
     ./root/bin/bindu-studio runtime baseline accept --yes --base-dir ./root
     ./root/bin/bindu-studio runtime desired commit --base-dir ./root
     ./root/bin/bindu-studio runtime update wizard --yes --base-dir ./root --auth console:<password>
     ```
2. **`bindu-studio reset-bindu` Returns `HTTP 409` Without `systemd`:**
   - `reset-bindu` requires `bindu-root` to be managed as a service (`systemd` via `--systemd=true` / `root-service install`). When `bindu-eval-setup` runs in detached non-systemd mode, `bindu-root` runs without a service supervisor (`ManagerNone`), so `409 Conflict (Root restart not configured)` is expected; use `./bindu-eval-setup --stop` and re-run setup to restart `root`.
3. **Keystore Encryption Without an Interactive Passphrase:**
   - `accessControlConfig.brs` (user hashes and LLM API secrets) is encrypted with **AES-GCM + PBKDF2-HMAC-SHA256 (100,000 iterations)** using `BINDU_MASTER_KEY` (if set) or the installation's `installation_id`. For unattended production servers, inject `BINDU_MASTER_KEY` via a `0600` `systemd` `EnvironmentFile`.
4. **Per-User Isolation for Public Web Frontends (`WebCaseReply`):**
   - MQTT subscriptions require 3 levels (`$type/$group/$producer`, `#` is rejected) and ACLs authorize by `MessageType` category rather than `case_id` or individual end-user. Public web apps should keep a single backend-to-Bindu connection and deliver each `WebCaseReply` strictly to the HTTP session owning that `case_id` / `$correlation_id`.
5. **CLI Notes (`dry-run` & `add-user`):**
   - `bindu-studio semantic-ai-reactor dry-run` automatically preloads `accessControlConfig.brs` from `--base-dir` (or `./root` when run from the kit directory) to resolve `secret:...` vault references even during offline `--config ./poc_message_types.json` simulations.
   - `bindu-studio access-control add-user` supports `BINDU_PASSWORD` in non-interactive mode as well as `--password`.

---

## 9. Licensing, Monthly Renewal & Patent Notice

- **Rolling 60-Day Evaluation License (`max_nodes=2`):** The bundled `./config/license.key` authorizes **2 nodes total (`root` + `node-1` count as the 2 nodes)**. Updated evaluation keys are published on the 1st of every month to `https://raw.githubusercontent.com/carloarteaga/bindu-mas-docs/main/eval-kit/license.key`; by default `--refresh-license=false` keeps the sandbox 100% offline, and passing `--refresh-license=true` checks GitHub for a newer key.
- **Patent Pending Notice:** **U.S. Provisional Patent Application No. `64/215,969`** (filed December 9, 2026 — *Deterministic Edge Operating Substrate with Cognitive Admission Control and Bounded Context Compilation for Distributed Multi-Agent Systems*, Inventor: Carlos Arteaga Barrueto).
- See [EVALUATION_LICENSE.md](./EVALUATION_LICENSE.md) for complete non-commercial evaluation terms and safety disclaimers.
