# Compute Marketplace Broker (QuotaGuard): Autonomous Linux & GPU Compute Verification MAS
## Master Engineering Specification & Fleet Rollout Plan

> **Authoritative Engineering Specification & Reference Blueprint**  
> **Tutorial Directory:** `public/console/docs/compute-marketplace-broker-tutorial/`  
> **Solution ID:** `compute-marketplace-broker`  
> **Engine Runtime:** Statically Linked Go Core (`bindu-root` / `bindu-node`), Google CEL Kinetics, Local SLMs (Ollama)  
> **Version:** 1.0.0

---

## 1. Executive Summary & Marketplace Broker Alignment

High-performance GPU cloud marketplaces and multi-tenant compute brokers face a fundamental verification crisis: **silent hardware degradation, thermal throttling, and hypervisor oversubscription degrade training throughput and inference SLAs without triggering binary node crashes**.

When an NVIDIA H100 SXM5 GPU silently throttles its clocks due to VRM thermal dissipation issues, when PCIe link width drops from Gen5 x16 to Gen1 x1 after an uncorrectable bus glitch, or when NVMe-oF direct storage queues stall above 50 ms, tenant training jobs experience severe performance degradation—triggering SLA disputes, lost compute credits, and costly forensic investigations.

Traditional monitoring stacks (heavy Python agents, Prometheus sidecars, Docker daemon collectors, or unconstrained LLM log parsers) exacerbate the problem:
1. **Resource Overhead:** They steal host CPU cycles, saturate memory bandwidth, and risk allocating GPU VRAM needed for tenant model weights.
2. **Probabilistic Hallucinations:** Using raw LLMs to classify hardware errors produces unpredictable, non-deterministic outputs unsuitable for contractual SLA arbitration.
3. **Operational Fragility:** Container and Python runtime dependencies break across host driver updates and Linux kernel releases.

```text
+----------------------------------------------------------------------------------------------------+
|                         COMPUTE MARKETPLACE BROKER (QUOTAGUARD) GUARANTEE                          |
+----------------------------------------------------------------------------------------------------+
| 1. Single Native Go Binary:    bindu-node (~18MB footprint, ~40MB RAM), ZERO container/Python bloat.|
| 2. Sub-Microsecond Kinetics:   Google CEL Horn clauses evaluate SLAs in memory in <60 microseconds. |
| 3. Zero-Token Steady State:    >95% of healthy intervals certified at ZERO AI token/inference cost.|
| 4. Edge-First Anomaly Sifting: High-frequency telemetry stays local on nodes; only anomalies travel |
|                                up the mesh to Root, saving bandwidth and central ledger writes.     |
| 5. Bounded Local SLM:          Ollama (Qwen2.5-Coder) invoked strictly on anomalous kernel events.  |
| 6. Tamper-Evident Ledger:      Immutable SQLite WAL proof trees (v_messages) for dispute arbitration.|
| 7. Per-Node & Cluster Views:   Live capture dashboards on every node + cluster-wide SLA monitors.   |
| 8. Zero-Disk Fleet Rollout:    bindu-studio fleet deploys 100+ GPU hosts in parallel over native SSH|
+----------------------------------------------------------------------------------------------------+
```

**Compute Marketplace Broker (`compute-marketplace-broker`)** is a reference Multi-Agent System (MAS) built on the **Bindu Sovereign AI Fabric** using the **QuotaGuard** hardware verification pipeline. It pairs microsecond-level deterministic rules (**Google CEL Horn Clauses**) with bounded, grammar-constrained local SLMs (**Ollama**) to deliver continuous, tamper-evident compute certification and autonomous quarantine of degraded nodes before tenant workloads crash.

---

## 2. The 3-Tier Deterministic Sandwich Architecture (`Edge CEL -> Root AI -> Root CEL`)

This reference MAS enforces Bindu's **Deterministic Sandwich Contract**: AI models never execute open-ended control logic or make unchecked operational decisions. To eliminate WAN flooding across large GPU fleets, it implements an **Edge-First Sifting Pattern**:

1. **Edge Worker Nodes (`bindu-node`):**
   - **Continuous Hardware Ingress:** `quotaguard-probe` captures hardware metrics every 10s and emits `ComputeNodeTelemetry`.
   - **Local Ledger Partitioning:** `ComputeNodeTelemetry` uses `"routing": ["local"]` with `retentionMode: "count"` (`100`). Healthy telemetry stays strictly inside each node's local SQLite WAL (`v_messages`) and **never floods the mesh to Root**.
   - **Local Live Capture Dashboard:** Operators inspecting a specific node can view `quotaguard-node-telemetry-live`.
   - **Edge Sifter Reactor (`quotaguard-edge-anomaly-sifter`):** Deployed symmetrically to every worker node running the probe. In sub-60 microseconds it checks whether metrics breach safe operational bounds. Only on anomaly does it emit `ComputeAnomalyAlert` (`"routing": ["local", "parent"]`) up to Root.

2. **Central Root Gateway (`bindu-root`):**
   - **Tier 2 (Cognitive Anomaly Diagnosis):** Root receives `ComputeAnomalyAlert`, hydrates trailing incident context via Zero-RAG SQL (`v_messages`), and invokes the bounded local SLM (`quotaguard-anomaly-diagnostician`).
   - **Tier 3 (Outbound Quarantine Horn Clause):** Root CEL reactor `quotaguard-quarantine-enforcer` checks deterministic invariants (`severity == 'CRITICAL' || quarantine_recommended == true`) and emits `ComputeNodeQuarantine` (`"routing": ["local", "parent"]`).
   - **Steady-State Certification:** `quotaguard-steady-state-certifier` computes the composite **Compute Health Index (CHI)** and emits `ComputeHealthProof` with `zero_token_certified: true`.
   - **Cluster Dashboards:** Root hosts `quotaguard-cluster-sla-monitor`, `quotaguard-quarantine-audit`, and `quotaguard-sla-health-trajectory`.

```mermaid
flowchart TD
    subgraph EdgeNode ["Edge GPU Worker Node (bindu-node)"]
        PROBE["QuotaGuard Go Probe (BPR Plugin)<br/>• Every 10s via cron<br/>• NVML, /proc, /sys/block"]
        LOCAL_ENV["ComputeNodeTelemetry<br/>routing: ['local'] (Never leaves node)"]
        LOCAL_WAL["Local SQLite WAL (v_messages)<br/>Sliding Window: 100 samples"]
        LOCAL_DASH["Per-Node Live Capture Dashboard<br/>(quotaguard-node-telemetry-live)"]
        
        EDGE_CEL["Edge CEL Reactor: quotaguard-edge-anomaly-sifter<br/>• Deployed on EVERY node with probe<br/>• Evaluates Steal > 5%, NVMe > 15ms, GPU Temp > 80°C<br/>• Latency: < 60 µs in local Go memory"]
        ALERT["ComputeAnomalyAlert<br/>routing: ['local', 'parent'] (Sent to Root ONLY on Drift)"]
    end

    subgraph RootNode ["Central Coordinator (bindu-root)"]
        subgraph Tier2 ["Tier 2: Cognitive Anomaly Diagnosis (Local SLM via Ollama)"]
            SQL_HYDRATE["Zero-RAG Local Context Hydration<br/>(v_messages trailing alert history)"]
            SLM["Local SLM Cognitive Reactor: quotaguard-anomaly-diagnostician<br/>(Ollama: qwen2.5-coder:0.5b / 7b)<br/>Grammar-Constrained JSON Extraction"]
            DIAG["ComputeAnomalyDiagnostic<br/>{ failure_domain, root_cause, severity, quarantine_recommended }"]
        end

        subgraph Tier3 ["Tier 3: Outbound Quarantine Clamping (CEL Horn Clause)"]
            CEL2["CEL Reactor: quotaguard-quarantine-enforcer<br/>P1(severity == 'CRITICAL') OR P2(quarantine == true) -> Q"]
            QUARANTINE["ComputeNodeQuarantine<br/>routing: ['local', 'parent']<br/>Action: ISOLATE_FROM_SCHEDULER"]
        end

        ROOT_WAL["Root SQLite WAL Ledger (v_messages)"]
        CLUSTER_DASH["Cluster SLA & Quarantine Dashboards<br/>(sla-monitor / audit / trajectory)"]
    end

    PROBE --> LOCAL_ENV
    LOCAL_ENV --> LOCAL_WAL
    LOCAL_WAL -.-> LOCAL_DASH
    LOCAL_ENV --> EDGE_CEL
    
    EDGE_CEL -->|"Steady-State (> 95%)"| NO_TRAFFIC["ZERO Network Traffic to Root<br/>Zero Token / Ledger Cost"]
    EDGE_CEL -->|"Hardware Drift / Anomaly"| ALERT
    ALERT -->|"mTLS MQTT (bindu/in)"| SQL_HYDRATE
    SQL_HYDRATE --> SLM
    SLM --> DIAG
    DIAG --> CEL2
    CEL2 -->|"Horn Proof Confirmed"| QUARANTINE
    QUARANTINE --> ROOT_WAL
    ROOT_WAL -.-> CLUSTER_DASH
    QUARANTINE --> BROKER_SCHED["Marketplace Workload Scheduler"]
```

---

## 3. Formal Mathematical Foundations & Horn Clause Deductive Engine

### 3.1 Compute Health Index (CHI) Formulation

For every telemetry interval `t`, the reference certifier computes a deterministic **Compute Health Index (CHI)** in compiled Go memory via Google CEL:

```text
CHI(t) = 100.0 - (cpu_steal_pct * 0.5) - (nvme_write_latency_ms > 10.0 ? 5.0 : 0.0)
```

In production extensions, the penalty decomposition generalizes to:

```text
CHI(t) = 100.0 - Δ_steal(t) - Δ_nvme(t) - Δ_thermal(t) - Δ_pcie(t) - Π_ecc(t)
```

| Penalty Component | Metric Source | Operational Health Thresholds |
| :--- | :--- | :--- |
| **vCPU Steal (`Δ_steal`)** | `/proc/stat` · `cpu_steal_pct` | ≤ 2.0%: Normal · > 5.0%: Edge alert · > 10.0%: Noisy neighbor contention |
| **NVMe Latency (`Δ_nvme`)** | `/sys/block/nvme*` · `nvme_write_latency_ms` | ≤ 10.0 ms: Healthy · > 15.0 ms: Edge alert · > 25.0 ms: `AT_RISK` SLA drift |
| **GPU Thermals (`Δ_thermal`)** | NVIDIA NVML · `temperature_gpu_c` | < 80°C: Optimal · > 80°C: Warning alert · > 90°C or throttle: Critical |
| **PCIe Link (`Δ_pcie`)** | NVIDIA NVML · `pcie_link_width` | x16 Gen5: Full bandwidth · ≤ x4 / Xid 79: Critical bus downgrade |
| **Double-Bit ECC (`Π_ecc`)** | NVIDIA NVML · `ecc_double_bit_errors` | 0 errors: Certified · > 0 errors (Xid 48): Immediate breach & quarantine |

### 3.2 Horn Clause Quarantine Deduction

```text
P1(severity == 'CRITICAL')  ∨  P2(quarantine_recommended == true)
───────────────────────────────────────────────────────────────────
                 ===>  Q(Emit ComputeNodeQuarantine)
```

Evaluated by `quotaguard-quarantine-enforcer` in sub-millisecond Go memory, recording an immutable derivation proof into `v_messages` before the marketplace scheduler drains and isolates the host.

---

## 4. The 6 Standard Declarative Artifacts

```text
public/console/docs/compute-marketplace-broker-tutorial/
├── poc_message_types.json                         <- Level 0: Schema Ontology (5 Typed Envelopes)
├── bpr_quotaguard_probe/                          <- Level 1: Go Hardware Probe BPR Plugin
│   ├── plugin.json
│   ├── main.go
│   └── types_gen.go
├── poc_cel_reactor_config.json                    <- Level 2: Root CEL Reactors (sifter + certifier + quarantine)
├── poc_cel_edge_reactor_config.json               <- Level 2: Edge CEL Sifter Set (per worker node)
├── poc_semantic_reactor_config.json               <- Level 2: Bounded Cognitive SLM Reactor (Ollama)
├── poc_dashboards.json                            <- Level 2: 4 Real-Time SQL Observability Dashboards
├── compute_marketplace_broker_mas_solution.json   <- Level 3/5: Master MAS Solution Manifest
├── deploy_mas_solution.sh                         <- Automated 9-Phase Deployment Script
├── simulate_compute_broker.go                     <- Go-Native MQTT Telemetry & Fault Simulator
├── simulate_compute_broker.sh                     <- Convenience Shell Wrapper
├── tutorial_guide.md                              <- Hands-On Step-by-Step Guide
└── tutorial-plan.md                               <- This Engineering Specification
```

### 4.1 Message Types Summary (`poc_message_types.json`)

| Message Type | Retention | Routing | Purpose |
| :--- | :---: | :---: | :--- |
| `ComputeNodeTelemetry` | `count: 100` | `["local"]` | High-frequency 10s Linux/GPU telemetry retained locally on worker nodes. |
| `ComputeAnomalyAlert` | `count: 50` | `["local", "parent"]` | Emitted by Edge CEL Sifter only when SLA/hardware thresholds are breached. |
| `ComputeHealthProof` | `count: 100` | `["local", "parent"]` | Zero-token SLA compliance certificate derived by `quotaguard-steady-state-certifier`. |
| `ComputeAnomalyDiagnostic` | `count: 50` | `["local", "parent"]` | Bounded root-cause synthesis emitted by `quotaguard-anomaly-diagnostician` (Ollama). |
| `ComputeNodeQuarantine` | `count: 50` | `["local", "parent"]` | Autonomous isolation order emitted by `quotaguard-quarantine-enforcer`. |

> [!NOTE]
> All high-frequency telemetry and derived diagnostic events strictly follow the Bottom-Up routing rule (no `"child"` routing) and sliding-window `count` retention.

---

## 5. Fleet Rollout Architecture (`bindu-studio fleet deploy`)

For bare-metal GPU fleets (64–100+ servers), manual per-host installation is replaced by `bindu-studio fleet deploy` over native Go SSH:

```bash
bindu-studio fleet deploy \
  --template "gpu-worker-template" \
  --ips "10.200.0.1-10.200.0.64" \
  --ssh-user "ubuntu" \
  --ssh-key "~/.ssh/compute_cluster_ed25519" \
  --naming "gpu-{index:03d}" \
  --concurrency 30 \
  --yes
```

1. **Zero-Disk Streaming:** `bindu-node` tarballs stream directly into `tar -xzf -` over SSH stdin.
2. **Dynamic Hardware Binding:** Node IDs bind deterministically from host invariants.
3. **Template Cloning:** Every provisioned server inherits mTLS certificates, `quotaguard-probe`, and edge CEL sifter configuration.

---

## 6. Deployment & Verification Strategy

### Pipeline A: Granular Step-by-Step (`deploy_mas_solution.sh`)
1. `message-types merge --in-path poc_message_types.json --all --yes` (Level 0)
2. `plugin certify --source bpr_quotaguard_probe --config poc_message_types.json` (Level 1)
3. `cel-reactor merge --file poc_cel_reactor_config.json --yes --allow-duplicate` + `poc_cel_edge_reactor_config.json` (Level 2)
4. `semantic-ai-reactor merge --file poc_semantic_reactor_config.json --yes` (Level 2)
5. `dashboard merge --file poc_dashboards.json --yes` (Level 2)
6. `plugin apply --bundle dist/quotaguard-probe-1.0.0.tar.gz --target all` (Level 3)
7. Universal Runtime OTA Triptych: `runtime baseline accept` → `runtime desired commit` → `runtime update wizard` (Level 4)
8. `solution register --file compute_marketplace_broker_mas_solution.json --yes` (Level 5 Preflight Gate)

### Pipeline B: Atomic Bundle (`solution export` → `validate --strict` → `apply`)
```bash
bindu-studio solution export --file compute_marketplace_broker_mas_solution.json --out dist/compute-marketplace-broker-1.0.0.bundle.json
bindu-studio solution validate --file dist/compute-marketplace-broker-1.0.0.bundle.json --strict
bindu-studio solution apply --file dist/compute-marketplace-broker-1.0.0.bundle.json --yes
```

### Verification Invariants
- Always verify reactors via `dry-run` (not just `validate`):
  - `bindu-studio cel-reactor dry-run`
  - `bindu-studio semantic-ai-reactor dry-run`
  - `bindu-studio plugin certify --dry-run`
- Always query live ledger state through `POST /api/v1/messages/sql` (`v_messages`), never direct SQLite disk access.
