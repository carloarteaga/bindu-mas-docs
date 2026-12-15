# 🥔 Tutorial Plan: Predictive Thermodynamic Control for Potato Processing Pipeline
### Distributed Time-Based State Machine, llava-phi3:latest Edge Vision AI (`bindu-minis`) & Modbus PLC Actuation (`root`)

---

## 🎯 1. Executive Summary & Engineering Objective

This document defines the comprehensive engineering specification, mathematical derivations, architectural decisions, and contradiction analysis for the **Potato Processing Thermodynamic Pipeline & Digital Twin Awakening** Multi-Agent System (MAS) in Bindu.

The system automates the mitigation of **Cold-Induced Sweetening (CIS)** in post-harvest potato logistics and industrial chip manufacturing by synthesizing:
1. **Dockside Mobile Optical Sensing:** Ingesting raw potato slice images (`papas-1.png` vs `Papas-2.png`) and transit datalogger history via MQTT (`bindu/in`).
2. **Optical Starch & Sugar Analysis (Virtual Sensor with Deterministic Sandwich Guard):** Estimating the Reducing Sugar Coefficient ($C_{RS} \in [0.0, 1.0]$) using **`llava-phi3:latest`**, wrapped by a CEL `trigger_condition` pre-filter and an atomic Post-AI CEL gate (`output_condition` + `error_mapping`) that vetoes out-of-range or logically contradictory `PotatoOpticalAnalysis` outputs into structured `ErrorEvent`s before PLC scheduling.
3. **Deterministic Thermodynamic Kinetics (CEL Reactors):** Computing first-order reconditioning times (Model A), Arrhenius frying oil temperatures (Model B), and Fickian moisture diffusion conveyor speeds (Model C).
4. **Distributed Time-Based State Machine:** Scheduling and waking up digital twins using Bindu's Go Core engine (`SystemScheduledEvent`, `SystemScheduledEventCancel`, `SystemCronJob`).
5. **Universal Modbus Hardware Actuation (BPR Plugin):** Writing holding registers to Silo climate controllers and Fryer VFDs over Modbus TCP.
6. **Co-Located Edge Vision + Root Control Deployment:** Executes `llava-phi3:latest` (`AISemanticReactorSet`) on `bindu-minis` (`192.168.12.160`, co-located with Ollama and MinIO, protected by both Pre-AI `trigger_condition` and atomic Post-AI `output_condition` + `error_mapping` CEL gates), while running deterministic CEL kinetics (`potato-quarantine-scheduler`, `potato-silo-climate-actuator`, `potato-immediate-fryer-actuator`, `potato-silo-awakening-fryer-actuator`, `potato-plc-readback-verifier`) and `bindu-modbus-plugin` on `root` (`mesh_nodes: ["root", "bindu-minis"]`).
7. **Schedule Dashboards:** Dedicated `DashboardDefinition` entities monitoring active reconditioning timers and awakening events.
8. **Digital Twin Awakening Simulator (`simulate_cron_job.go` / `simulate_cron_job.sh`):** Dedicated CLI tool to test and demonstrate instant `SystemCronJob` dispatching and downstream Fryer PLC actuation without timer delays.

```mermaid
flowchart TD
    subgraph Mobile ["📱 Dock Intake Station"]
        Scan["Mobile Scanner / Tablet"] -->|"MQTT bindu/in"| Ingress["PotatoBatchIngress<br/>(Photo: papas-1 vs Papas-2)"]
    end

    subgraph Semantics ["🌐 Bindu Sovereign Mesh (bindu-minis Edge Vision + Root Kinetics)"]
        Ingress -->|"Pre-AI CEL trigger_condition"| Vision["🧠 Semantic AI (bindu-minis): llava-phi3:latest<br/>(Starch & Sugar Analysis)"]
        Vision --> PostGate{"🛡️ Atomic Post-AI CEL Gate<br/>(output_condition)"}
        PostGate -->|"Coherent & In-Bounds"| Analysis["PotatoOpticalAnalysis (C_RS)"]
        PostGate -->|"Hallucination / Scale Drift / Conflict"| ErrEvt["🚨 ErrorEvent + error_mapping<br/>(Quarantined, Zero PLC Actuation)"]

        Analysis -->|"C_RS > 0.20"| R2["⚡ CEL: Kinetic Quarantine Engine"]
        Analysis -->|"C_RS <= 0.20"| R3["⚡ CEL: Direct Fryer Calculator"]

        R2 -->|"delay_seconds"| Sched["⏰ ScheduledEventPlugin<br/>(Min-Heap & SQLite Ledger)"]
        R2 -->|"ModbusSet (Reg 100=18.0°C)"| Plugin["🔌 BPR Modbus Plugin"]

        Sched -->|"Timer Expires"| Cron["⏰ SystemCronJob<br/>($producer: lot-id)"]
        Cron --> R4["⚡ CEL: Digital Twin Awakener"]
        R4 -->|"ModbusSet (Reg 200=178.5°C)"| Plugin
        R3 -->|"ModbusSet (Reg 200, 201)"| Plugin
    end

    subgraph Hardware ["🏭 Industrial Machinery & PLCs"]
        Plugin -->|"TCP 502/5020"| SiloPLC["❄️ Silo Climate Controller<br/>(Reg 100: Temp SP)"]
        Plugin -->|"TCP 502/5020"| FryerPLC["🔥 Fryer VFD & Burner<br/>(Reg 200: Oil Temp | Reg 201: Belt Speed)"]
    end

    style Mobile fill:#1e1b4b,stroke:#818cf8,stroke-width:2px,color:#fff;
    style Semantics fill:#0f172a,stroke:#38bdf8,stroke-width:2px,color:#fff;
    style Hardware fill:#022c22,stroke:#10b981,stroke-width:2px,color:#fff;
```

---

## 🔍 2. Analysis of Provided Specifications & Prompts: Contradictions & Improvements

| Document / Prompt | Original Proposal / Ambiguity | Bindu Architectural Conflict | Applied Improvement & Canonical Solution |
|---|---|---|---|
| **Prompt: MAS in Bindu (Step 1)** | Suggested using a cron-triggered agent dispatching `ModbusGet` to poll truck temperature. | In real agricultural intake, trucks arrive unpredictably; periodic polling disconnects temperature from batch optical slice inspection. | **Mobile Dock Ingress Event (`PotatoBatchIngress`):** The dock technician scans the batch using a mobile device/tablet, publishing an event with the optical slice photo and datalogger average transit temperature directly to `bindu/in` via MQTT. |
| **Prompt: MAS in Bindu (Step 3)** | Vaguely proposed "a dynamic scheduling agent that sets a new cron job based on calculated storage time". | Did not define persistence, reboot resilience, or digital twin partition preservation. | **Distributed Time-Based State Machine Core (`SystemScheduledEvent` & `SystemCronJob`):** Replaced with Bindu's native Min-Heap priority queue scheduler in Go core, persisting intentions to SQLite and awakening downstream CEL reactors with preserved `$producer = lot_id`. |
| **Vision Model** | Not specified in original prompts. | Need an edge-compatible, high-accuracy multimodal SLM. | **`llava-phi3:latest` via `AISemanticReactorSet`:** Local Ollama vision model analyzing starch opacity and dark translucent rings. |
| **Post-AI Hallucination & Scale Guard** | Original prompt relied purely on natural-language prompt rules and JSON key names (even allowing unvalidated `"MODERATE"` enums or mixed scales). | Prompt instructions cannot atomically prevent VLM scale drift (e.g., `[0, 100]` vs `[0.0, 1.0]`), `NaN` values, wrong `lot_id`, or contradictory `sugar_risk_level` vs $C_{RS}$ before Modbus PLC actuation. | **Atomic Post-AI CEL Gate (`output_condition` + `error_mapping`):** Validates strict physical bounds, enum discipline (`LOW`, `HIGH`, `CRITICAL`), cross-field coherence, and confidence-vs-rationale honesty prior to `ctx.Emit`; aligns prompt enum to `LOW \| HIGH \| CRITICAL` and diverts invalid outputs into typed `ErrorEvent`s (`POTATO_OPTICAL_*`). |
| **Node Workload** | Ambiguous target nodes. | Calling `192.168.12.160:11434` (Ollama) from `root` triggers `NODE_PLACEMENT_MISMATCH` (`bindu-minis` hosts `192.168.12.160`). | **Co-Located Placement (`mesh_nodes: ["root", "bindu-minis"]`):** Places `potato-llava-optical-analyzer` on `bindu-minis` with a CEL `trigger_condition` gate, and executes CEL kinetics + `bindu-modbus-plugin` on `root`. |
| **Schedule Observability** | Missing UI for schedule tracking. | Operators cannot inspect scheduled timers in flight. | **Declarative Schedule Dashboards (`DashboardDefinition`):** Dedicated SQL queries monitoring active reconditioning timers and awakening events. |
| **API Keys & Credentials** | Plaintext tokens in reactor configurations (`ollama-local`). | Exposing plaintext credentials on the wire or in database ledgers violates the Zero-Plaintext Security Model. | **Centralized Secrets Vault (`accessControlConfig.brs`):** Uses canonical secret references `secret:POTATO_VISION_API_KEY` and `secret:minio_media_secret` managed via `bindu-studio access-control secrets`, guaranteeing zero plaintext in wire messages or git artifacts. |

---

## 🧪 3. Mathematical Foundations & Kinetic Models

### Model A: Tuber Reconditioning Kinetics (First-Order Decay)
$$[RS]_t = [RS]_{eq} + \left( [RS]_0 - [RS]_{eq} \right) e^{-kt} \implies t = -\frac{1}{k} \ln\left( \frac{[RS]_t - [RS]_{eq}}{[RS]_0 - [RS]_{eq}} \right)$$

### Model B: Frying Oil Temperature Adjustment (Arrhenius Equation)
$$k_{\text{color}} = A \cdot [RS]^n \cdot \exp\left( \frac{-E_a}{R \cdot T} \right) \implies T_{\text{oil}} = \text{ai.clamp}\left(185.0 - (C_{RS} \times 30.0), 165.0, 185.0\right)$$

### Model C: Conveyor Belt Speed / Frying Time (Fick’s Second Law)
$$MR = \frac{8}{\pi^2} \exp\left( \frac{-D_{\text{eff}} \cdot \pi^2 \cdot t_{\text{fry}}}{4L^2} \right) \implies v = \frac{L_{\text{fryer}}}{t_{\text{fry}}} \quad (\text{mm/s})$$

---

## 🛡️ 4. Atomic Post-AI CEL Guardrail Specification (`output_condition` & `error_mapping`)

To guarantee that raw VLM hallucinations, unit-scale mixups, or logical contradictions never trigger downstream Silo quarantine timers or Fryer PLC temperature writes (`ModbusSet`), `potato-llava-optical-analyzer` enforces an atomic **Post-AI CEL Gate** in [`poc_semantic_reactor_config.json`](./poc_semantic_reactor_config.json) right before `ctx.Emit`.

### A. Per-Field Physical Bounds & Schema Invariants (`output.*`)

Every candidate field coerced into `PotatoOpticalAnalysis` must satisfy deterministic physical and syntactic bounds (note that in CEL IEEE-754 arithmetic, bounded comparisons such as `x >= 0.0 && x <= 1.0` also reject `NaN` and `±Inf` automatically):

| Field (`output.*`) | Valid Physical / Schema Domain | Hallucination / Failure Modes Caught |
| :--- | :--- | :--- |
| `lot_id` | Non-empty trimmed string; matches `payload.lot_id` when supplied in `PotatoBatchIngress` | Blank batch IDs or cross-lot substitution by the VLM causing misrouted PLC commands. |
| `reducing_sugar_index_crs` | `[0.0, 1.0]` | Negative coefficients, extreme drift (`15.0`, `500.0`), percentage confusion (`41.0` instead of `0.41`), `NaN`. |
| `sugar_risk_level` | Strict enum: `'LOW'`, `'HIGH'`, `'CRITICAL'` | Lowercase values, invented labels (`"MODERATE"`, `"LOW-MEDIUM"`), empty strings. |
| `starch_uniformity_score` | `[0.0, 1.0]` | Negative scores or `0–10` / `0–100` scoring hallucinations (`8.5`, `92.0`) typical of VLMs. |
| `translucent_defect_percent` | `[0.0, 100.0]` | Values `< 0.0` or `> 100.0` (e.g. `145%`), `NaN`. |
| `optical_model_confidence` | `[0.0, 1.0]` | Scale confusion (`95.0` instead of `0.95`) or negative confidence. |
| `rationale` | Trimmed length `>= 15` chars; excludes `'todo'`, `'placeholder'`, `'n/a'`, `'lorem ipsum'` | Empty strings, truncated justifications, or boilerplate placeholders without domain substance. |

### B. Cross-Field Coherence & Epistemic Integrity Rules

Even when each field appears individually plausible, cross-field invariants catch subtle semantic contradictions before downstream CEL kinetics evaluate `reducing_sugar_index_crs > 0.20`:

1. **$C_{RS}$ vs. `sugar_risk_level` vs. PLC Cutoff Alignment ($0.20$):**
   - Reject `sugar_risk_level == 'LOW'` whenever `reducing_sugar_index_crs > 0.20` (would send conflicting label vs. Silo quarantine trigger).
   - Reject `sugar_risk_level in ['HIGH', 'CRITICAL']` whenever `reducing_sugar_index_crs <= 0.20` (contradicts direct-fry route).
   - Reject `sugar_risk_level == 'CRITICAL'` whenever `reducing_sugar_index_crs < 0.30` (cannot declare critical CIS severity below the elevated sugar band defined in `system_instruction`).
2. **`translucent_defect_percent` vs. `starch_uniformity_score` & `sugar_risk_level`:**
   - Reject `translucent_defect_percent > 40.0 && starch_uniformity_score > 0.70` (over 40% water-soaked translucent tissue is physically incompatible with near-perfect cellular starch uniformity such as `0.98`).
   - Reject `translucent_defect_percent > 35.0 && sugar_risk_level == 'LOW'` (widespread translucent CIS rings cannot be labeled low risk).
3. **`optical_model_confidence` vs. Degraded/Ambiguous `rationale`:**
   - Reject `optical_model_confidence >= 0.85` when `rationale` mentions optical uncertainty or severe acquisition defects (`blurry`, `out of focus`, `occluded`, `occlusion`, `unreadable`, `obscured`, `dark shadow`, `uncertain`, `cannot determine`, `unable to see`), flagging uncalibrated overconfidence for manual dockside inspection.

### C. Contextual `ErrorEvent` Routing (`error_mapping`)

Whenever `output_condition` evaluates to `false` (or fails closed on evaluation error), emission of `PotatoOpticalAnalysis` is atomically aborted and `error_mapping` synthesizes a domain-specific `semantics.ErrorEvent` (`group_id: "potato-optical-qc"`, `origin_producer: "potato-llava-optical-analyzer"`, `severity: "error"`, evaluated in the Post-AI environment with `IncludeSecrets: false`):

| `error_type` Emitted | Trigger Condition | Diagnostic Payload (`details`) |
| :--- | :--- | :--- |
| `POTATO_OPTICAL_RANGE_VIOLATION` | Out-of-bounds numeric `C_RS`, `starch_uniformity_score`, `translucent_defect_percent`, or `optical_model_confidence` | All 7 `output.*` candidate values + `expected_lot_id` |
| `POTATO_OPTICAL_SCHEMA_DRIFT` | Non-conforming `sugar_risk_level` enum, blank `lot_id`, or `rationale` < 15 chars | All 7 `output.*` candidate values + `expected_lot_id` |
| `POTATO_OPTICAL_COHERENCE_CONFLICT` | Failed cross-field rule ($C_{RS}$/risk, defect/starch, confidence/rationale, or lot mismatch) | All 7 `output.*` candidate values + `expected_lot_id` |
| `OUTPUT_CONDITION_EVAL_FAILED` | Runtime CEL evaluation failure (automatic core fail-closed fallback) | Runtime evaluation error diagnostics |

---

## 🗄️ 5. Hardware Modbus Register Allocation Map

| Block | Address | Type | Name | Scale Factor | Engineering Range | Target Machine |
|---|---|---|---|---|---|---|
| **Silo Climate** | `100` | Holding | `Silo_Temp_SP` | `10.0` | 10.0°C – 25.0°C (`100`–`250`) | Silo Heat Exchanger / Chiller |
| **Silo Climate** | `101` | Holding | `Silo_Duration_SP` | `1.0` | 0 – 30 Days | Silo Batch Controller |
| **Silo Climate** | `102` | Holding | `Silo_Fan_Speed_SP`| `1.0` | 0 – 1800 RPM | Silo Air Circulation VFD |
| **Fryer Line** | `200` | Holding | `Fryer_Oil_Temp_SP`| `10.0` | 160.0°C – 190.0°C (`1600`–`1900`) | Thermal Fluid Burner / Modulating Valve |
| **Fryer Line** | `201` | Holding | `Fryer_Belt_Speed_SP`| `1.0` | 10 – 60 mm/s | Conveyor Belt VFD Drive |
| **Fryer Line** | `202` | Holding | `Fryer_Exhaust_Blower_SP`| `1.0` | 0 – 100 % | Vapor Extraction Hood |
| **Intake / Truck**| `300` | Input | `Truck_Avg_Transit_Temp`| `10.0` | -10.0°C – 40.0°C (`-100`–`400`) | Truck Datalogger / BLE Bridge |
| **Intake / Truck**| `301` | Input | `Truck_Transit_Duration`| `1.0` | 0 – 120 Hours | Truck Datalogger / GPS Tracker |

---

## 🔐 6. Security & Integration Secrets Vault Contract (`accessControlConfig.brs`)

To satisfy the **Zero-Plaintext Wire & Ledger Guarantee**, the Potato Processing MAS strictly separates declarative schemas from sensitive third-party API credentials and storage passwords:

| Secret Key Identifier | Target Component | Default Local Value | Production Cloud Target |
|---|---|---|---|
| `POTATO_VISION_API_KEY` | `AISemanticReactorSet` (`potato-llava-optical-analyzer`) | `"ollama-local"` | `"sk-..."` (OpenAI / Anthropic / TypeSafe Vision) |
| `minio_media_secret` | Out-of-Band Media Storage (`minio_local`) | `"bindu-media-123"` | `"AWS_SECRET_ACCESS_KEY"` (S3 / Cloudian / Ceph) |

### Vault Management & Preflight Verification Commands:
```bash
# 1. Provision required integration secrets
go run ./cmd/bindu-studio access-control secrets set POTATO_VISION_API_KEY --value "ollama-local" --yes
go run ./cmd/bindu-studio access-control secrets set minio_media_secret --value "bindu-media-123" --yes

# 2. Verify registered secrets (names and metadata only, values masked)
go run ./cmd/bindu-studio access-control secrets list

# 3. Validate vault cryptographic integrity
go run ./cmd/bindu-studio access-control secrets validate
```

---

## 📊 7. Zero-RAG SQL Verification Queries

```sql
-- 1. Active Reconditioning Schedules
SELECT 
    "$when" AS scheduled_at,
    "$id" AS event_id,
    "$producer" AS lot_id,
    json_extract(raw_json, '$.fields.action') AS action,
    json_extract(raw_json, '$.fields.schedule_type') AS schedule_type,
    CAST(json_extract(raw_json, '$.fields.delay_seconds') AS INTEGER) AS duration_seconds
FROM v_messages 
WHERE "$type" = 'SystemScheduledEvent'
ORDER BY "$when" DESC;

-- 2. Modbus PLC Actuations
SELECT 
    "$when",
    json_extract(raw_json, '$.fields.target_device') AS device,
    json_extract(raw_json, '$.fields.register_address') AS reg_addr,
    json_extract(raw_json, '$.fields.written_value') AS written_val,
    json_extract(raw_json, '$.fields.status') AS status
FROM v_messages 
WHERE "$type" = 'ModbusStatus'
ORDER BY "$when" DESC;

-- 3. Post-AI Optical Hallucination & Coherence Vetoes (ErrorEvent Quarantines)
SELECT
    "$when",
    json_extract(raw_json, '$.fields.error_type') AS error_type,
    json_extract(raw_json, '$.fields.severity') AS severity,
    json_extract(raw_json, '$.fields.message') AS diagnostic_reason,
    json_extract(raw_json, '$.fields.payload') AS telemetry_details
FROM v_messages
WHERE "$type" = 'ErrorEvent'
  AND json_extract(raw_json, '$.fields.origin_producer') = 'potato-llava-optical-analyzer'
ORDER BY "$when" DESC LIMIT 20;
```
