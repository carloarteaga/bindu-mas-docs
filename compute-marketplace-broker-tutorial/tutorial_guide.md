# 🖥️ Compute Marketplace Broker — Autonomous Linux & GPU Compute Verification Tutorial
### Edge-First CEL Anomaly Sifting, Zero-Token SLA Proofs, Bounded Local SLM Root-Cause Diagnostics, and Autonomous Node Quarantine

Welcome to the **Compute Marketplace Broker (`compute-marketplace-broker`)** Multi-Agent System (MAS) tutorial.

This hands-on reference walks you through validating, deploying, simulating, and auditing an autonomous Linux & NVIDIA GPU compute verification solution built on the **Bindu Sovereign AI Fabric** using the **QuotaGuard** hardware verification pipeline.

> For the complete engineering blueprint, CHI penalty matrix, and fleet rollout architecture, see [`tutorial-plan.md`](./tutorial-plan.md).

---

## 🧭 1. The Infrastructure Problem: Silent GPU & OS Degradation

Multi-tenant GPU cloud marketplaces and compute brokers face a recurring SLA problem: **hardware degrades silently without crashing the node**.

- A GPU VRM thermal fault triggers silent clock throttling (`thermal_throttling_active: true`).
- A PCIe bus glitch downgrades an accelerator link from Gen5 x16 to Gen1 x1 (`Xid 79`).
- Direct NVMe storage stalls above 50 ms write latency (`nvme_queue_depth: 256`).
- Hypervisor oversubscription starves tenant vCPUs (`cpu_steal_pct > 5%`).
- Uncorrectable double-bit ECC memory errors corrupt training runs (`Xid 48`).

Heavy Python collectors, sidecar agents, and unconstrained LLM log analyzers steal host resources and produce non-deterministic verdicts that cannot stand up in SLA dispute arbitration.

### The Bindu Solution: Deterministic Sandwich (`Edge CEL → Root AI → Root CEL`)
1. **Single Native Go Binary:** `bindu-node` + `quotaguard-probe` BPR plugin with zero Python/container bloat and zero GPU VRAM allocation.
2. **Edge-First Anomaly Sifting:** High-frequency 10s telemetry stays strictly local on each worker node (`"routing": ["local"]`). Only anomalies travel up to Root (`"routing": ["local", "parent"]`).
3. **Zero-Token Steady State:** Healthy intervals (>95%) are certified mathematically in Go memory (`ComputeHealthProof`, `zero_token_certified: true`) at **zero LLM token cost**.
4. **Bounded Local SLM Diagnostics:** On hardware anomalies, Root hydrates trailing incident history from SQLite WAL (`v_messages`) and calls a local SLM (Ollama) constrained to emit typed `ComputeAnomalyDiagnostic` JSON.
5. **Deterministic Outbound Quarantine:** A Root CEL Horn clause validates severity/recommendation invariants and commits `ComputeNodeQuarantine` for the marketplace scheduler.

---

## 🏗️ 2. Architecture Overview

```mermaid
flowchart TD
    subgraph EdgeNode ["Edge GPU Worker Node (bindu-node)"]
        PROBE["quotaguard-probe (Go BPR Plugin)<br/>10s cron: /proc, /sys/block, NVML"]
        TEL["ComputeNodeTelemetry<br/>routing: ['local'], count: 100"]
        SIFTER["CEL: quotaguard-edge-anomaly-sifter<br/>Steal > 5% | NVMe > 15ms | GPU > 80°C | ECC > 0"]
        ALERT["ComputeAnomalyAlert<br/>routing: ['local', 'parent']"]
    end

    subgraph RootNode ["Central Coordinator (bindu-root)"]
        CERT["CEL: quotaguard-steady-state-certifier<br/>Emits ComputeHealthProof (zero_token=true)"]
        SLM["Semantic AI: quotaguard-anomaly-diagnostician<br/>Ollama Zero-RAG SQLite WAL hydration"]
        DIAG["ComputeAnomalyDiagnostic<br/>{ failure_domain, root_cause, severity, quarantine_recommended }"]
        GUARD["CEL: quotaguard-quarantine-enforcer<br/>severity == 'CRITICAL' || quarantine_recommended"]
        QRT["ComputeNodeQuarantine<br/>Action: ISOLATE_FROM_SCHEDULER"]
    end

    PROBE --> TEL
    TEL --> SIFTER
    TEL --> CERT
    SIFTER -->|"Anomaly Only"| ALERT
    ALERT -->|"mTLS MQTT"| SLM
    SLM --> DIAG
    DIAG --> GUARD
    GUARD --> QRT
```

---

## 📦 3. The 6 Standard Artifacts

Located in `public/console/docs/compute-marketplace-broker-tutorial/`:

| Level | Artifact | Description |
| :---: | :--- | :--- |
| **0** | [`poc_message_types.json`](./poc_message_types.json) | 5 typed schemas: `ComputeNodeTelemetry`, `ComputeAnomalyAlert`, `ComputeHealthProof`, `ComputeAnomalyDiagnostic`, `ComputeNodeQuarantine`. |
| **1** | [`bpr_quotaguard_probe/`](./bpr_quotaguard_probe/) | Standalone Go BPR plugin (`plugin.json`, `main.go`, `types_gen.go`) emitting `ComputeNodeTelemetry` every 10 seconds over stdin/stdout JSON. |
| **2** | [`poc_cel_reactor_config.json`](./poc_cel_reactor_config.json) | Root `CELReactorSet` with `quotaguard-edge-anomaly-sifter`, `quotaguard-steady-state-certifier`, and `quotaguard-quarantine-enforcer`. |
| **2** | [`poc_cel_edge_reactor_config.json`](./poc_cel_edge_reactor_config.json) | Per-node edge `CELReactorSet` array deploying `quotaguard-edge-anomaly-sifter` onto worker nodes (`node-1`, `bindu-minis`, `bindu-pi3-uno`, `node-dell-1`, `node-dell-2`). |
| **2** | [`poc_semantic_reactor_config.json`](./poc_semantic_reactor_config.json) | `AISemanticReactorSet` (`quotaguard-anomaly-diagnostician`) configured for local Ollama (`http://localhost:11434/v1/chat/completions`, `qwen2.5-coder:0.5b`) with Zero-RAG `v_messages` context query. |
| **2** | [`poc_dashboards.json`](./poc_dashboards.json) | 4 SQL dashboards: `quotaguard-node-telemetry-live`, `quotaguard-cluster-sla-monitor`, `quotaguard-quarantine-audit`, `quotaguard-sla-health-trajectory`. |
| **3/5** | [`compute_marketplace_broker_mas_solution.json`](./compute_marketplace_broker_mas_solution.json) | `MASSolutionSet` manifest binding all artifacts under `solution_id: "compute-marketplace-broker"`. |

---

## ✅ 4. Pre-Deployment Certification (`validate` + `dry-run`)

Set your Bindu Studio binary variable (use your installed binary or `./.e2e-root/current/bin/bindu-studio`):

```bash
export STUDIO_BIN="./.e2e-root/current/bin/bindu-studio"
export TUT_DIR="./public/console/docs/compute-marketplace-broker-tutorial"
```

### 4.1 Validate Level 0 Message Types
```bash
${STUDIO_BIN} message-types validate \
  --config "${TUT_DIR}/poc_message_types.json"
```

### 4.2 Dry-Run BPR Probe Plugin
```bash
${STUDIO_BIN} plugin certify \
  --source "${TUT_DIR}/bpr_quotaguard_probe" \
  --config "${TUT_DIR}/poc_message_types.json" \
  --dry-run
```

### 4.3 Validate Dashboards
```bash
${STUDIO_BIN} dashboard validate \
  --file "${TUT_DIR}/poc_dashboards.json"
```

### 4.4 Dry-Run CEL Reactors (Mandatory)
Test the **edge anomaly sifter** with a thermal/ECC fault payload:
```bash
${STUDIO_BIN} cel-reactor dry-run \
  --file "${TUT_DIR}/poc_cel_reactor_config.json" \
  --reactor-id quotaguard-edge-anomaly-sifter \
  --message-types "${TUT_DIR}/poc_message_types.json" \
  --payload '{"fields":{"node_id":"gpu-001","cluster_id":"us-east-gpu-h100-a","timestamp":"2026-11-28T12:00:00Z","cpu_utilization_pct":45.0,"cpu_steal_pct":0.3,"nvme_write_latency_ms":2.1,"gpus":[{"gpu_index":0,"model":"NVIDIA H100 SXM5 80GB","utilization_gpu_pct":96.5,"temperature_gpu_c":93.4,"ecc_double_bit_errors":4,"thermal_throttling_active":true}],"status":"CRITICAL"}}'
```

Test the **steady-state certifier**:
```bash
${STUDIO_BIN} cel-reactor dry-run \
  --file "${TUT_DIR}/poc_cel_reactor_config.json" \
  --reactor-id quotaguard-steady-state-certifier \
  --message-types "${TUT_DIR}/poc_message_types.json" \
  --payload '{"fields":{"node_id":"gpu-001","cluster_id":"us-east-gpu-h100-a","timestamp":"2026-11-28T12:00:00Z","cpu_utilization_pct":42.0,"cpu_steal_pct":0.3,"nvme_write_latency_ms":2.1,"gpus":[{"gpu_index":0,"model":"NVIDIA H100 SXM5 80GB","utilization_gpu_pct":95.0,"temperature_gpu_c":55.0,"ecc_double_bit_errors":0,"thermal_throttling_active":false}],"status":"HEALTHY"}}'
```

Test the **quarantine enforcer**:
```bash
${STUDIO_BIN} cel-reactor dry-run \
  --file "${TUT_DIR}/poc_cel_reactor_config.json" \
  --reactor-id quotaguard-quarantine-enforcer \
  --message-types "${TUT_DIR}/poc_message_types.json" \
  --payload '{"fields":{"diagnostic_id":"DIAG-gpu-001-1","node_id":"gpu-001","cluster_id":"us-east-gpu-h100-a","timestamp":"2026-11-28T12:00:00Z","failure_domain":"GPU_HARDWARE","root_cause":"Double-bit ECC errors (Xid 48)","sla_impact":"TOTAL_NODE_FAILURE","severity":"CRITICAL","quarantine_recommended":true,"confidence_score":0.96}}'
```

### 4.5 Validate & Dry-Run Semantic AI Reactor (Mandatory)
Even without a running Ollama endpoint, dry-run verifies template hydration (`<no value>` check) and schema compilation:
```bash
${STUDIO_BIN} semantic-ai-reactor validate \
  --file "${TUT_DIR}/poc_semantic_reactor_config.json" \
  --config "${TUT_DIR}/poc_message_types.json"

${STUDIO_BIN} semantic-ai-reactor dry-run \
  --file "${TUT_DIR}/poc_semantic_reactor_config.json" \
  --reactor-id quotaguard-anomaly-diagnostician \
  --message-types "${TUT_DIR}/poc_message_types.json" \
  --payload '{"fields":{"alert_id":"ALT-gpu-001-1","node_id":"gpu-001","cluster_id":"us-east-gpu-h100-a","timestamp":"2026-11-28T12:00:00Z","anomaly_type":"ECC_MEMORY_CORRUPTION","metric_name":"ecc_double_bit_errors","metric_value":4,"threshold_value":0,"severity":"CRITICAL","summary":"Double-bit ECC memory corruption"}}' \
  --db-rows '[{"sample_time":"2026-11-28T11:59:50Z","alert_type":"THERMAL_THROTTLING","metric":"temperature_gpu_c","value":89.5,"severity":"WARNING"}]'
```

---

## 🚀 5. Deployment (Universal Pipeline)

> [!IMPORTANT]
> **Always use `merge` (never `import`)** for message types, CEL reactors, semantic AI reactors, and dashboards so pre-existing rules and dashboards from other MAS solutions are preserved.

### Option A: Automated 9-Phase Deployment Script
Preview every command first with `--dry-run`:
```bash
${TUT_DIR}/deploy_mas_solution.sh --dry-run
```

Execute against your running Bindu cluster:
```bash
${TUT_DIR}/deploy_mas_solution.sh \
  --base-dir ./.e2e-root/current \
  --root-url http://127.0.0.1:8080 \
  --auth console:StrongPass123 \
  --target all \
  --yes
```

### Option B: Manual Step-by-Step Key Commands
```bash
export BASE_DIR="./.e2e-root/current"
export AUTH="console:StrongPass123"
export ROOT_URL="http://127.0.0.1:8080"

# 1. Level 0: Merge Message Types
${STUDIO_BIN} message-types merge --in-path "${TUT_DIR}/poc_message_types.json" --all --yes --base-dir "${BASE_DIR}" --auth "${AUTH}" --root-url "${ROOT_URL}"

# 2. Level 1: Certify BPR Probe
mkdir -p "${TUT_DIR}/dist"
${STUDIO_BIN} plugin certify --source "${TUT_DIR}/bpr_quotaguard_probe" --config "${TUT_DIR}/poc_message_types.json" --targets-from-mesh --out "${TUT_DIR}/dist/quotaguard-probe-1.0.0.tar.gz" --base-dir "${BASE_DIR}"

# 3. Level 2: Merge Reactors & Dashboards
${STUDIO_BIN} cel-reactor merge --file "${TUT_DIR}/poc_cel_reactor_config.json" --yes --allow-duplicate --base-dir "${BASE_DIR}" --auth "${AUTH}" --root-url "${ROOT_URL}"
${STUDIO_BIN} cel-reactor merge --file "${TUT_DIR}/poc_cel_edge_reactor_config.json" --yes --allow-duplicate --base-dir "${BASE_DIR}" --auth "${AUTH}" --root-url "${ROOT_URL}"
${STUDIO_BIN} semantic-ai-reactor merge --file "${TUT_DIR}/poc_semantic_reactor_config.json" --yes --base-dir "${BASE_DIR}" --auth "${AUTH}" --root-url "${ROOT_URL}"
${STUDIO_BIN} dashboard merge --file "${TUT_DIR}/poc_dashboards.json" --yes --base-dir "${BASE_DIR}" --auth "${AUTH}" --root-url "${ROOT_URL}"

# 4. Level 3: Stage Plugin
${STUDIO_BIN} plugin apply --bundle "${TUT_DIR}/dist/quotaguard-probe-1.0.0.tar.gz" --target all --base-dir "${BASE_DIR}" --auth "${AUTH}" --root-url "${ROOT_URL}"

# 5. Level 4: Universal Runtime OTA Triptych (mandatory for physical OS delivery)
${STUDIO_BIN} runtime baseline accept --yes --base-dir "${BASE_DIR}"
${STUDIO_BIN} runtime desired commit --note "Commit desired state for compute-marketplace-broker" --base-dir "${BASE_DIR}"
${STUDIO_BIN} runtime update wizard --yes --base-dir "${BASE_DIR}" --auth "${AUTH}" --root-url "${ROOT_URL}"

# 6. Level 5: Register MAS Solution Scope (runs active preflight gate)
${STUDIO_BIN} solution register --file "${TUT_DIR}/compute_marketplace_broker_mas_solution.json" --yes --base-dir "${BASE_DIR}" --auth "${AUTH}" --root-url "${ROOT_URL}"
```

### Option C: Atomic Bundle (`solution export` → `validate --strict` → `apply`)
```bash
${STUDIO_BIN} solution export --file "${TUT_DIR}/compute_marketplace_broker_mas_solution.json" --out "${TUT_DIR}/dist/compute-marketplace-broker-1.0.0.bundle.json" --base-dir "${BASE_DIR}" --auth "${AUTH}" --root-url "${ROOT_URL}"
${STUDIO_BIN} solution validate --file "${TUT_DIR}/dist/compute-marketplace-broker-1.0.0.bundle.json" --strict
${STUDIO_BIN} solution apply --file "${TUT_DIR}/dist/compute-marketplace-broker-1.0.0.bundle.json" --yes --base-dir "${BASE_DIR}" --auth "${AUTH}" --root-url "${ROOT_URL}"
```

---

## 🧪 6. Telemetry Simulation & Fault Injection

The Go simulator (`simulate_compute_broker.go`) streams `ComputeNodeTelemetry` envelopes strictly over MQTT (`bindu/in`) and supports `--dry-run` for inspection without a broker.

| Flag | Scenario | Simulated State | Expected Reaction |
| :--- | :--- | :--- | :--- |
| *(default)* | Steady-State Healthy | GPU 55°C, NVMe 2.1 ms, Steal 0.3%, 0 double-bit ECC | `ComputeHealthProof` (`COMPLIANT`, `zero_token_certified: true`) |
| `--fault thermal` | Thermal Throttling | GPU core 93.4°C, `thermal_throttling_active: true` | `ComputeAnomalyAlert` → SLM diagnosis |
| `--fault ecc` | Uncorrectable ECC | `ecc_double_bit_errors: 4`, `Xid 48` | `ComputeAnomalyAlert` → SLM → `ComputeNodeQuarantine` |
| `--fault pcie` | PCIe Degradation | Gen5 x16 → Gen1 x1, `Xid 79` | `ComputeAnomalyAlert` → SLM diagnosis |
| `--fault nvme` | NVMe Storage Stall | Write latency 88.5 ms, QD 256 | `ComputeAnomalyAlert` (`NVME_WRITE_LATENCY`) |
| `--fault steal` | Hypervisor Steal | vCPU steal 41.5% | `ComputeAnomalyAlert` (`HIGH_VCPU_STEAL`) |

```bash
# Preview a healthy envelope
./public/console/docs/compute-marketplace-broker-tutorial/simulate_compute_broker.sh --dry-run

# Preview an ECC double-bit fault envelope
./public/console/docs/compute-marketplace-broker-tutorial/simulate_compute_broker.sh --fault ecc --dry-run

# Stream 10 samples to a live Bindu broker, injecting an ECC fault on sample 10
./public/console/docs/compute-marketplace-broker-tutorial/simulate_compute_broker.sh \
  --node "h100-node-042" \
  --count 10 \
  --interval 2s \
  --fault ecc
```

---

## 🔍 7. Verification via REST SQL Ledger (`v_messages`)

Query active state strictly through `POST /api/v1/messages/sql` (never inspect SQLite files directly on disk):

```bash
curl -s -k -u "${AUTH}" \
  -X POST "${ROOT_URL}/api/v1/messages/sql" \
  -H "Content-Type: application/json" \
  -d '{"sql": "SELECT \"$when\", \"$type\", \"$producer\", json_extract(raw_json, '\''$.fields.compute_health_index'\'') AS chi, json_extract(raw_json, '\''$.fields.sla_compliance'\'') AS sla FROM v_messages WHERE \"$type\" IN ('\''ComputeNodeTelemetry'\'', '\''ComputeHealthProof'\'', '\''ComputeAnomalyAlert'\'', '\''ComputeNodeQuarantine'\'') ORDER BY \"$when\" DESC LIMIT 10;"}'
```

And check overall cluster status:
```bash
${STUDIO_BIN} mesh health --base-dir "${BASE_DIR}" --auth "${AUTH}"
${STUDIO_BIN} solution list --auth "${AUTH}" --root-url "${ROOT_URL}"
```
