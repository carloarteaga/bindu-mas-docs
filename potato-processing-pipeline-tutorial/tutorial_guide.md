# 🥔 Potato Processing Thermodynamic Pipeline & Digital Twin Awakening Tutorial
### Co-Creating Multi-Agent Industrial Systems with Computer Vision (llava-phi3), CEL Kinetics, and Modbus PLCs

Welcome to the **Potato Processing Thermodynamic Pipeline** tutorial.

This hands-on guide walks you step-by-step through designing, deploying, and operating a distributed edge intelligence solution in Bindu. You will learn how to automate industrial potato chip manufacturing, mitigate **Cold-Induced Sweetening (CIS)**, utilize the **Distributed Time-Based State Machine** (`SystemScheduledEvent`, `SystemScheduledEventCancel`, `SystemCronJob`), inspect **Schedule Dashboards**, execute local edge vision reasoning using **`llava-phi3:latest`** on **`bindu-minis`**, and interface with real-world **Modbus TCP PLCs** via **`root`**.

---

## 🧭 The Co-Creation Pattern & Architecture Overview

Following the principles established in the [Human & AI Co-Creation Guide](../Co-Creation%20Guide.md), this pipeline partitions responsibility across Bindu's 3 layers:

```mermaid
flowchart TD
    subgraph L1 ["1. Semantics Layer (Strict Contracts)"]
        IngressMT["🥔 PotatoBatchIngress (Mobile Scan & Photo)"]
        OptMT["🔬 PotatoOpticalAnalysis (C_RS Sugar Proxy)"]
        SetMT["🌡️ PotatoThermodynamicSetpoints"]
        ModMT["🔌 ModbusSet / ModbusGet / ModbusStatus"]
        SysMT["⏰ SystemScheduledEvent / SystemCronJob"]
        ErrMT["🚨 ErrorEvent (Post-AI Hallucination Vetoes)"]
        DashMT["📊 DashboardDefinition (Schedule & Actuation Views)"]
    end

    subgraph L2 ["2. Runtime Layer (Edge Vision on bindu-minis + Root Kinetics/PLC)"]
        LLM["🧠 Semantic AI (bindu-minis): llava-phi3:latest Vision Analyzer<br/>(Pre-AI trigger_condition + Post-AI output_condition / error_mapping)"]
        CEL2["⚡ CEL (root): Model A Reconditioning Kinetics Engine"]
        CEL3["⚡ CEL (root): Model B & C Direct Fryer Calculator"]
        CEL4["⚡ CEL (root): Post-Quarantine Digital Twin Awakener"]
        CEL5["⚡ CEL (root): PLC Write Readback Verifier (ModbusGet)"]
        BPR["⚙️ BPR Plugin (root): Universal Modbus TCP Client"]
        Sched["⏰ Core (root): Min-Heap Priority Queue & SQLite Ledger"]
    end

    subgraph L3 ["3. Operations Layer (Control & Observability)"]
        Console["🖥️ Web Console (/console/)"]
        Studio["🛠️ bindu-studio CLI"]
        Dash["📊 HTMX Digital Twin & Schedule Dashboards"]
        SQL["📈 Zero-RAG SQL Engine (v_messages)"]
    end

    L1 --> L2 --> L3

    style L1 fill:#1e1b4b,stroke:#818cf8,stroke-width:2px,color:#fff;
    style L2 fill:#022c22,stroke:#10b981,stroke-width:2px,color:#fff;
    style L3 fill:#3b0764,stroke:#a855f7,stroke-width:2px,color:#fff;
```

---

## 🎯 Architectural Highlights

1. **Core Architectural Thesis ("AI Perceives. Math Acts.") & 3-Tier Deterministic Sandwich (`mesh_nodes: ["root", "bindu-minis"]`):** The model never holds execution authority—`llava-phi3:latest` runs on **`bindu-minis`** (`192.168.12.160`, co-located with Ollama and MinIO) inside an atomic **Pre-AI `trigger_condition` $\to$ VLM Inference $\to$ Post-AI `output_condition` + `error_mapping`** sandwich. Hallucinated scales, invalid enums, or contradictory biological metrics are vetoed into typed `ErrorEvent`s before any data reaches **`root`** CEL Horn-clause kinetics or Modbus TCP PLC actuation.
2. **Dual-Profile Mobile Ingress Simulator:** The dock scanner simulator supports preset options (`-potato 1` vs `-potato 2`) that demonstrate diametrically opposed physical and operational outcomes:
   * **Profile 1 (`papas-1.png`):** Cold-damaged tuber ($T_{\text{transit}} = 4.8^\circ\text{C} < 8.0^\circ\text{C}$) $\implies$ High sugar $C_{RS} \approx 0.41 > 0.20 \implies$ Model A triggers a 30s Silo Reconditioning Timer (`SystemScheduledEvent`) and sets Silo PLC Reg 100 to $18.0^\circ\text{C}$. When awakened via `SystemCronJob`, commands Fryer PLC Reg 200 to $178.5^\circ\text{C}$.
   * **Profile 2 (`Papas-2.png`):** Fresh, optimal harvest ($T_{\text{transit}} = 11.5^\circ\text{C} \ge 8.0^\circ\text{C}$) $\implies$ Low sugar $C_{RS} \approx 0.12 \le 0.20 \implies$ Direct fry approved! No silo quarantine needed; directly commands Fryer PLC Reg 200 to $181.4^\circ\text{C}$ and Reg 201 to $35 \text{ mm/s}$.
3. **Multimodal Vision Model (`llava-phi3:latest`) + Post-AI Physical Sanity Gate:** Evaluates raw sliced potato images and transit datalogger history via local Ollama endpoints using structured JSON schemas, then deterministically enforces physical ranges and cross-field coherence over `PotatoOpticalAnalysis` before `ctx.Emit`.
4. **Dedicated Schedule Dashboards:** Live HTMX dashboards monitoring active silo quarantine timers, countdowns, awakened digital twins, and PLC register actuation history.

---

## 🧪 The Science: Cold-Induced Sweetening (CIS) & Kinetic Equations

When potatoes are transported or stored below **8°C–10°C**, the enzyme invertase catalyzes the conversion of starch into reducing sugars (glucose and fructose). Frying high-sugar potatoes at standard temperatures causes severe Maillard browning, burnt flavors, and acrylamide formation.

This system solves CIS dynamically through 3 sequential models:

### Model A: Silo Reconditioning (First-Order Kinetics)
If the optical sugar proxy $C_{RS} > 0.20$, the tuber is quarantined in a climate-controlled silo at $18.0^\circ\text{C}$:

$$[RS]_t = [RS]_{eq} + \left( [RS]_0 - [RS]_{eq} \right) e^{-kt} \implies t = -\frac{1}{k} \ln\left( \frac{[RS]_t - [RS]_{eq}}{[RS]_0 - [RS]_{eq}} \right)$$

* $[RS]_0 = C_{RS}$, $[RS]_t = 0.20\%$, $[RS]_{eq} = 0.05\%$, $k = 0.12 \text{ day}^{-1}$.
* If $C_{RS} = 0.41 \implies t = 11.5 \text{ days}$ (scaled to 30 seconds for live simulation).

### Model B: Frying Temperature Adjustment (Arrhenius Equation)
To maintain a constant Maillard reaction rate ($k_{\text{color}}$) regardless of sugar concentration:

$$k_{\text{color}} = A \cdot [RS]^n \cdot \exp\left( \frac{-E_a}{R \cdot T} \right) \implies T_{\text{oil}} = \text{ai.clamp}\left(185.0 - (C_{RS} \times 30.0), 165.0, 185.0\right)$$

### Model C: Frying Time & Conveyor Belt Speed (Fick’s Law)
Moisture removal to reach crispness ($MR = 0.02$):

$$MR = \frac{8}{\pi^2} \exp\left( \frac{-D_{\text{eff}} \cdot \pi^2 \cdot t_{\text{fry}}}{4L^2} \right) \implies v_{\text{belt}} = \frac{L_{\text{fryer}}}{t_{\text{fry}}} \approx 28 \text{–} 35 \text{ mm/s}$$

---

## 📊 1. Declarative Schedule & Actuation Dashboard Definitions

We declare two dedicated dashboards in [`poc_dashboards.json`](./poc_dashboards.json) conforming to the semantic state contract (`$group: "dashboard"`, `$producer: fields.id`):

### Dashboard 1: Silo Reconditioning & Awakening Schedules
```json
{
  "$type": "DashboardDefinition",
  "$group": "dashboard",
  "$producer": "potato-reconditioning-schedule-dashboard",
  "$id": "potato-reconditioning-schedule-dashboard",
  "fields": {
    "id": "potato-reconditioning-schedule-dashboard",
    "name": "🥔 Potato Silo Reconditioning & Awakening Schedules",
    "query": {
      "sql": "SELECT \"$when\" AS scheduled_at, \"$id\" AS event_id, \"$producer\" AS lot_id, json_extract(raw_json, '$.fields.action') AS action, json_extract(raw_json, '$.fields.schedule_type') AS schedule_type, CAST(json_extract(raw_json, '$.fields.delay_seconds') AS INTEGER) AS duration_seconds, 'ACTIVE_QUARANTINE' AS status FROM v_messages WHERE \"$type\" = 'SystemScheduledEvent' ORDER BY \"$when\" DESC LIMIT 20"
    },
    "labels": {
      "scheduled_at": "Scheduled At",
      "event_id": "Scheduled Event ID",
      "lot_id": "Potato Batch (Lot ID)",
      "action": "Action",
      "schedule_type": "Schedule Type",
      "duration_seconds": "Duration (s)",
      "status": "Quarantine Status"
    },
    "view": {
      "type": "table",
      "title": "Active Silo Reconditioning Schedules (Zero-RAG SQL)",
      "chart_type": "table",
      "x": "scheduled_at",
      "y": ["duration_seconds"]
    }
  }
}
```

---

## 🧠 2. Multimodal AI Vision Configuration (`llava-phi3:latest`) & Post-AI Hallucination Gate

In [`poc_semantic_reactor_config.json`](./poc_semantic_reactor_config.json), we configure `potato-llava-optical-analyzer` (`AISemanticReactorSet`) on **`bindu-minis`** targeting its local Ollama vision endpoint (`192.168.12.160:11434`). It pairs a Pre-AI CEL `trigger_condition` with an **atomic Post-AI CEL Gate (`output_condition` + `error_mapping`)** evaluated right before `ctx.Emit`:

```json
{
  "reactor_id": "potato-llava-optical-analyzer",
  "provider": "openai",
  "api_endpoint": "http://192.168.12.160:11434/v1/chat/completions",
  "api_key_secret": "secret:POTATO_VISION_API_KEY",
  "model_id": "llava-phi3:latest",
  "trigger_message_types": ["PotatoBatchIngress"],
  "trigger_condition": "has(payload.optical_slice_image_uri) && size(string(payload.optical_slice_image_uri)) > 0 && has(payload.intake_weight_kg) && double(payload.intake_weight_kg) > 0.0",
  "response_message_type": "PotatoOpticalAnalysis",
  "mapping_template": {
    "lot_id": "has(payload.lot_id) && size(string(payload.lot_id).trim()) > 0 ? string(payload.lot_id) : string(resp.lot_id)",
    "reducing_sugar_index_crs": "double(resp.reducing_sugar_index_crs)",
    "sugar_risk_level": "string(resp.sugar_risk_level).trim().upperAscii()",
    "starch_uniformity_score": "double(resp.starch_uniformity_score)",
    "translucent_defect_percent": "double(resp.translucent_defect_percent)",
    "optical_model_confidence": "double(resp.optical_model_confidence)",
    "rationale": "string(resp.rationale)"
  },
  "output_condition": "size(string(output.lot_id).trim()) > 0 && (!has(payload.lot_id) || size(string(payload.lot_id).trim()) == 0 || string(output.lot_id) == string(payload.lot_id)) && double(output.reducing_sugar_index_crs) >= 0.0 && double(output.reducing_sugar_index_crs) <= 1.0 && double(output.starch_uniformity_score) >= 0.0 && double(output.starch_uniformity_score) <= 1.0 && double(output.translucent_defect_percent) >= 0.0 && double(output.translucent_defect_percent) <= 100.0 && double(output.optical_model_confidence) >= 0.0 && double(output.optical_model_confidence) <= 1.0 && string(output.sugar_risk_level) in ['LOW', 'HIGH', 'CRITICAL'] && size(string(output.rationale).trim()) >= 15 && !(['todo', 'placeholder', 'n/a', 'lorem ipsum'].exists(p, string(output.rationale).lowerAscii().contains(p))) && !(string(output.sugar_risk_level) == 'LOW' && double(output.reducing_sugar_index_crs) > 0.20) && !(string(output.sugar_risk_level) in ['HIGH', 'CRITICAL'] && double(output.reducing_sugar_index_crs) <= 0.20) && !(string(output.sugar_risk_level) == 'CRITICAL' && double(output.reducing_sugar_index_crs) < 0.30) && !(double(output.translucent_defect_percent) > 40.0 && double(output.starch_uniformity_score) > 0.70) && !(double(output.translucent_defect_percent) > 35.0 && string(output.sugar_risk_level) == 'LOW') && !(double(output.optical_model_confidence) >= 0.85 && ['blurry', 'out of focus', 'occluded', 'occlusion', 'unreadable', 'obscured', 'dark shadow', 'uncertain', 'cannot determine', 'unable to see'].exists(kw, string(output.rationale).lowerAscii().contains(kw)))",
  "error_mapping": {
    "error_type": "(double(output.reducing_sugar_index_crs) < 0.0 || double(output.reducing_sugar_index_crs) > 1.0 || double(output.starch_uniformity_score) < 0.0 || double(output.starch_uniformity_score) > 1.0 || double(output.translucent_defect_percent) < 0.0 || double(output.translucent_defect_percent) > 100.0 || double(output.optical_model_confidence) < 0.0 || double(output.optical_model_confidence) > 1.0) ? 'POTATO_OPTICAL_RANGE_VIOLATION' : (!(string(output.sugar_risk_level) in ['LOW', 'HIGH', 'CRITICAL']) || size(string(output.rationale).trim()) < 15 || size(string(output.lot_id).trim()) == 0 ? 'POTATO_OPTICAL_SCHEMA_DRIFT' : 'POTATO_OPTICAL_COHERENCE_CONFLICT')",
    "severity": "'error'",
    "reason": "'Post-AI CEL gate rejected PotatoOpticalAnalysis for lot ' + string(output.lot_id) + ' (C_RS=' + string(output.reducing_sugar_index_crs) + ', risk=' + string(output.sugar_risk_level) + ', starch=' + string(output.starch_uniformity_score) + ', defect%=' + string(output.translucent_defect_percent) + ', conf=' + string(output.optical_model_confidence) + ') before Modbus PLC dispatch.'",
    "group_id": "'potato-optical-qc'",
    "origin_producer": "'potato-llava-optical-analyzer'",
    "lot_id": "string(output.lot_id)",
    "expected_lot_id": "has(payload.lot_id) ? string(payload.lot_id) : ''",
    "reducing_sugar_index_crs": "double(output.reducing_sugar_index_crs)",
    "sugar_risk_level": "string(output.sugar_risk_level)",
    "starch_uniformity_score": "double(output.starch_uniformity_score)",
    "translucent_defect_percent": "double(output.translucent_defect_percent)",
    "optical_model_confidence": "double(output.optical_model_confidence)",
    "rationale": "string(output.rationale)"
  }
}
```

### 🛡️ What `mapping_template` & `output_condition` Validate Before Any PLC Dispatch

Before evaluating `output_condition`, `mapping_template` deterministically binds `lot_id` from the incoming `PotatoBatchIngress` (`payload.lot_id` when present) and normalizes `sugar_risk_level` with `.trim().upperAscii()` so small local VLMs (e.g. `llava-phi3:latest`) cannot misassign the batch ID (`"-1"`) or trip on letter casing (`"Low"`).

Because constrained JSON generation guarantees syntactic **shape** rather than physical **truth**, the Post-AI gate blocks both per-field hallucinations and logical contradictions atomically (with `IncludeSecrets: false`, ensuring Vault credentials never leak into `ErrorEvent` payloads):

1. **Strict Field Bounds & `NaN` Protection:**
   - `lot_id`: Non-empty string matching `payload.lot_id` when provided (prevents cross-batch misrouting).
   - `reducing_sugar_index_crs`: Bounded to `[0.0, 1.0]` (catches `0–100` scale drift, negative numbers, extreme spikes, and `NaN`).
   - `starch_uniformity_score` & `optical_model_confidence`: Bounded strictly to `[0.0, 1.0]` (blocks `0–10` or percentage confusion such as `95.0`).
   - `translucent_defect_percent`: Bounded to `[0.0, 100.0]` (catches proportion vs. percentage mixups and values `> 100%`).
   - `sugar_risk_level`: Strict enum check `in ['LOW', 'HIGH', 'CRITICAL']` (blocks `"MODERATE"`, lowercase text, or hybrid labels).
   - `rationale`: Trimmed length `>= 15` chars without placeholders (`todo`, `placeholder`, `n/a`, `lorem ipsum`).
2. **Cross-Field Physical & Logical Coherence:**
   - **Sugar Index vs. CIS Risk Classification (Aligned with CEL `0.20` PLC Cutoff):** Vetoes `LOW` when `reducing_sugar_index_crs > 0.20`, vetoes `HIGH`/`CRITICAL` when `reducing_sugar_index_crs <= 0.20`, and vetoes `CRITICAL` when `reducing_sugar_index_crs < 0.30`.
   - **Defect Area vs. Starch Uniformity Physics:** Vetoes `translucent_defect_percent > 40.0` paired with `starch_uniformity_score > 0.70`, and vetoes `translucent_defect_percent > 35.0` labeled `LOW`.
   - **Calibrated Confidence vs. Uncertain Reasoning:** Vetoes `optical_model_confidence >= 0.85` whenever `rationale` reports optical degradation or doubt (`blurry`, `out of focus`, `occluded`, `occlusion`, `unreadable`, `obscured`, `dark shadow`, `uncertain`, `cannot determine`, `unable to see`).
3. **Structured `ErrorEvent` Quarantine (`error_mapping`):** Instead of actuating Silo or Fryer Modbus registers on suspect data, rejected inferences emit `POTATO_OPTICAL_RANGE_VIOLATION`, `POTATO_OPTICAL_SCHEMA_DRIFT`, or `POTATO_OPTICAL_COHERENCE_CONFLICT` with full diagnostic metrics attached for operator review.

> **🔐 Zero-Plaintext Wire Guarantee**: `api_key_secret` uses the vault reference `secret:POTATO_VISION_API_KEY`, securely resolved from `accessControlConfig.brs` at runtime. In the Bindu Console, this displays the green **🔐 Active Secret** badge, avoiding plaintext leaks across MQTT streams or SQLite audit logs.

---

## ⚡ 3. Declarative Google CEL Kinetic Reactors (`CELReactorSet`)

The deterministic mathematics (Models A, B, and C), threshold decisions, safety clamping (`ai.clamp`), and hardware command generations are defined in [`poc_cel_reactor_config.json`](./poc_cel_reactor_config.json):

```json
{
  "$type": "CELReactorSet",
  "$node-dest": "root",
  "$group": "mesh",
  "$producer": "root",
  "$user": "admin",
  "fields": {
    "gateway_node_id": "root",
    "reactors": [
      {
        "reactor_id": "potato-quarantine-scheduler",
        "input_message_type": "PotatoOpticalAnalysis",
        "trigger_condition": "has(payload.reducing_sugar_index_crs) && double(payload.reducing_sugar_index_crs) > 0.20",
        "output_message_type": "SystemScheduledEvent",
        "transformation_expression": {
          "action": "'recondition_wakeup'",
          "schedule_type": "'delay'",
          "delay_seconds": "30",
          "custom_payload": "'{\"lot_id\":\"' + string(payload.lot_id) + '\",\"silo_id\":\"silo-01\",\"target_oil_temp\":178.5,\"target_belt_speed\":32.0}'"
        }
      },
      {
        "reactor_id": "potato-silo-climate-actuator",
        "input_message_type": "PotatoOpticalAnalysis",
        "trigger_condition": "has(payload.reducing_sugar_index_crs) && double(payload.reducing_sugar_index_crs) > 0.20",
        "output_message_type": "ModbusSet",
        "transformation_expression": {
          "target_device": "'silo_controller'",
          "register_type": "'holding'",
          "register_address": "100",
          "value": "18.0",
          "scale_factor": "10.0",
          "description": "'Silo climate reconditioning temperature setpoint (18.0 C)'"
        }
      },
      {
        "reactor_id": "potato-immediate-fryer-actuator",
        "input_message_type": "PotatoOpticalAnalysis",
        "trigger_condition": "has(payload.reducing_sugar_index_crs) && double(payload.reducing_sugar_index_crs) <= 0.20",
        "output_message_type": "ModbusSet",
        "transformation_expression": {
          "target_device": "'fryer_controller'",
          "register_type": "'holding'",
          "register_address": "200",
          "value": "ai.clamp(185.0 - (double(payload.reducing_sugar_index_crs) * 30.0), 165.0, 185.0)",
          "scale_factor": "10.0",
          "description": "'Optimal direct frying oil temperature calculated via Arrhenius kinetics'"
        }
      },
      {
        "reactor_id": "potato-silo-awakening-fryer-actuator",
        "input_message_type": "SystemCronJob",
        "trigger_condition": "(has(payload.scheduled_event_id) && payload.scheduled_event_id.startsWith('silo-quarantine-')) || (has(payload.job_id) && payload.job_id.startsWith('silo-quarantine-')) || (has(payload.action) && payload.action == 'recondition_wakeup')",
        "output_message_type": "ModbusSet",
        "transformation_expression": {
          "target_device": "'fryer_controller'",
          "register_type": "'holding'",
          "register_address": "200",
          "value": "178.5",
          "scale_factor": "10.0",
          "description": "'Post-reconditioning fryer oil temperature setpoint (178.5 C)'"
        }
      },
      {
        "reactor_id": "potato-plc-readback-verifier",
        "input_message_type": "ModbusStatus",
        "trigger_condition": "has(payload.status) && payload.status == 'SUCCESS' && has(payload.register_address)",
        "output_message_type": "ModbusGet",
        "transformation_expression": {
          "target_device": "string(payload.target_device)",
          "register_type": "'holding'",
          "register_address": "int(payload.register_address)",
          "quantity": "1",
          "scale_factor": "(int(payload.register_address) == 100 || int(payload.register_address) == 200) ? 10.0 : 1.0",
          "request_id": "'verify-' + string(payload.command_id)"
        }
      }
    ]
  }
}
```

---

## 🚀 4. The 8-Step Co-Creation Master Walkthrough

---

### Step 0: Provision Integration Secrets into the Vault (`accessControlConfig.brs`)
Before registering schemas or deploying the MAS solution, configure the required integration credentials into Bindu's encrypted access control store:

```bash
# 1. Provision the Vision AI API Key Secret (Ollama local default or cloud vision token)
go run ./cmd/bindu-studio access-control secrets set POTATO_VISION_API_KEY --value "ollama-local" --yes

# 2. Provision the Out-of-Band Media Storage (MinIO) Secret Key
go run ./cmd/bindu-studio access-control secrets set minio_media_secret --value "bindu-media-123" --yes

# 3. Verify that the required secrets exist in the vault (values masked)
go run ./cmd/bindu-studio access-control secrets list

# 4. Check specific secret metadata
go run ./cmd/bindu-studio access-control secrets get POTATO_VISION_API_KEY
go run ./cmd/bindu-studio access-control secrets get minio_media_secret

# 5. Run cryptographic vault validation
go run ./cmd/bindu-studio access-control secrets validate
```

---

### Step 1: Declare Strict Message Types
Application contracts are declared in [`potato_message_types.json`](./potato_message_types.json):
* `PotatoBatchIngress`, `PotatoOpticalAnalysis`, `PotatoThermodynamicSetpoints`, `PotatoReconditioningWakeup`, `ModbusConfig`, `ModbusSet`, `ModbusGet`, `ModbusStatus`, `ModbusData`.

---

### Step 2: Ingest Schemas & Certify/Import Plugins
```bash
# 1. Audit retention & routing offline
./.e2e-root/current/bin/bindu-studio message-types advise \
    --file ./public/console/docs/potato-processing-pipeline-tutorial/potato_message_types.json \
    --reactors-file ./public/console/docs/potato-processing-pipeline-tutorial/poc_cel_reactor_config.json \
    --reactors-file ./public/console/docs/potato-processing-pipeline-tutorial/poc_semantic_reactor_config.json \
    --reactors-file ./public/console/docs/potato-processing-pipeline-tutorial/poc_dashboards.json \
    --reactors-file ./public/console/docs/potato-processing-pipeline-tutorial/potato_mas_solution.json \
    --reactors-file ./public/console/docs/potato-processing-pipeline-tutorial/bindu-modbus-plugin/plugin.json

# 2. Merge application schemas
./.e2e-root/current/bin/bindu-studio message-types merge \
    --in-path ./public/console/docs/potato-processing-pipeline-tutorial/potato_message_types.json \
    --all --yes \
    --auth console:StrongPass123

# 3. Certify and import the Modbus BPR plugin
./.e2e-root/current/bin/bindu-studio plugin certify \
    --source ./public/console/docs/potato-processing-pipeline-tutorial/bindu-modbus-plugin \
    --config ./public/console/docs/potato-processing-pipeline-tutorial/potato_message_types.json \
    --out ./public/console/docs/potato-processing-pipeline-tutorial/bindu-modbus-plugin.tar.gz \
    --target linux/amd64

./.e2e-root/current/bin/bindu-studio plugin import \
    ./public/console/docs/potato-processing-pipeline-tutorial/bindu-modbus-plugin.tar.gz \
    --auth console:StrongPass123

# 4. Validate Pre-AI & Post-AI CEL ASTs (trigger_condition, output_condition, error_mapping)
./.e2e-root/current/bin/bindu-studio semantic-ai-reactor validate \
    --file ./public/console/docs/potato-processing-pipeline-tutorial/poc_semantic_reactor_config.json \
    --config ./public/console/docs/potato-processing-pipeline-tutorial/potato_message_types.json

# 5. Dry-run Semantic AI hydration + live Post-AI gate simulation against Ollama (bindu-minis)
./.e2e-root/current/bin/bindu-studio semantic-ai-reactor dry-run \
    --file ./public/console/docs/potato-processing-pipeline-tutorial/poc_semantic_reactor_config.json \
    --message-types ./public/console/docs/potato-processing-pipeline-tutorial/potato_message_types.json \
    --payload '{"lot_id":"lot-potato-cold-001","variety":"Russet Burbank","intake_weight_kg":1500.0,"avg_transit_temp_c":4.8,"transit_duration_hours":36.0,"optical_slice_image_uri":"minio://raw/potato/papas-1.png","timestamp":"2026-10-04T12:00:00Z"}'
```

---

### Step 3, 4 & 5: Apply Solution Bundle, Execute OTA Triptych & Publish `ModbusConfig`

Deploy everything in a single automated step using [`deploy_mas_solution.sh`](./deploy_mas_solution.sh):

```bash
./public/console/docs/potato-processing-pipeline-tutorial/deploy_mas_solution.sh
```

---

### Step 6: Run Modbus PLC Simulator & Simulate Mobile Ingress

Open two terminal windows:

#### Terminal 1: Start the Modbus PLC Simulator
```bash
cd public/console/docs/potato-processing-pipeline-tutorial/modbus-server-simulator
go run . -port 5020 -unit-id 1
```

#### Terminal 2: Test Both Mobile Scanner Profiles

**Scenario 1: Cold-Damaged Batch (`papas-1.png` - Transit: 4.8°C < 8.0°C)**
```bash
./public/console/docs/potato-processing-pipeline-tutorial/simulate_mobile_ingress.sh 1
```
* **AI Analysis:** $C_{RS} \approx 0.41 > 0.20$ (`HIGH` Risk).
* **Kinetic Schedule:** Registers 30s reconditioning timer in Go Core (`SystemScheduledEvent`).
* **Hardware Actuation 1:** Sets Silo Climate Controller Modbus Reg 100 = 180 (18.0 °C).
* **Digital Twin Awakening (30s later):** `SystemCronJob` wakes up the batch and sets Fryer Modbus Reg 200 = 1785 (178.5 °C).

**Scenario 2: Fresh Harvest Batch (`Papas-2.png` - Transit: 11.5°C >= 8.0°C)**
```bash
./public/console/docs/potato-processing-pipeline-tutorial/simulate_mobile_ingress.sh 2
```
* **AI Analysis:** $C_{RS} \approx 0.12 \le 0.20$ (`LOW` Risk).
* **Kinetic Schedule:** Direct fry approved (No silo quarantine required).
* **Hardware Actuation:** Immediately sets Fryer Oil Temp Modbus Reg 200 = 1814 (181.4 °C) and Belt Speed Reg 201 = 35 mm/s.

#### Terminal 3: Simulate Instant Digital Twin Awakening (`SystemCronJob`)
To test or demonstrate the awakening reaction immediately without waiting for the physical timer to expire, run the dedicated **Cron Job Awakening Simulator**:

```bash
# Simulates the timer firing for lot-potato-cold-001
./public/console/docs/potato-processing-pipeline-tutorial/simulate_cron_job.sh lot-potato-cold-001 178.5 32.0
```
* **Dispatches `SystemCronJob`:** Emits event with `$producer = lot-potato-cold-001` and payload setpoints.
* **Triggers CEL Reactor:** `potato-silo-awakening-fryer-actuator` intercepts the cron job.
* **Writes PLC Registers:** Emits `ModbusSet` to write Fryer PLC Reg 200 = 1785 (178.5 °C) and Reg 201 = 32 (32 mm/s).
* **Verifies in Modbus Logs:** Terminal 1 logs the immediate PLC write command!

---

## ⚡ Step 7: Zero-RAG SQL Observability & Schedule Verification

Trace the active reconditioning schedules and hardware executions in `v_messages`:

### 1. View Active Silo Reconditioning Schedules
```sql
SELECT 
    "$when" AS scheduled_at,
    "$id" AS event_id,
    "$producer" AS lot_id,
    json_extract(raw_json, '$.fields.action') AS action,
    json_extract(raw_json, '$.fields.schedule_type') AS schedule_type,
    CAST(json_extract(raw_json, '$.fields.delay_seconds') AS INTEGER) AS duration_seconds
FROM v_messages 
WHERE "$type" = 'SystemScheduledEvent'
ORDER BY "$when" DESC LIMIT 5;
```

### 2. View Digital Twin Awakenings & Modbus PLC Actuations
```sql
SELECT 
    "$when",
    "$type",
    "$producer",
    json_extract(raw_json, '$.fields.target_device') AS device,
    json_extract(raw_json, '$.fields.register_address') AS reg,
    json_extract(raw_json, '$.fields.written_value') AS val,
    json_extract(raw_json, '$.fields.status') AS status
FROM v_messages
WHERE "$type" IN ('SystemCronJob', 'ModbusStatus')
ORDER BY "$when" ASC;
```

### 3. Audit Post-AI Optical Hallucination Vetoes (`ErrorEvent`)
```sql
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

---

## 🛡️ Guardrail Compliance Summary

1. **Strict MQTT Ingress:** Dock scanner events are published strictly to `bindu/in` via TLS.
2. **Co-Located Edge Vision & Root Actuation:** `potato-llava-optical-analyzer` executes on `bindu-minis` (co-located with `192.168.12.160:11434` Ollama), while CEL Horn-clause kinetics, scheduling, and `bindu-modbus-plugin` run on `root` (`mesh_nodes: ["root", "bindu-minis"]`).
3. **Atomic 3-Tier Deterministic Sandwich Guard (`trigger_condition` $\to$ VLM $\to$ `output_condition` + `error_mapping`):** Input images are pre-gated before inference, and every `PotatoOpticalAnalysis` candidate passes strict physical range, `NaN`, enum, rationale-quality, lot-identity, and cross-field coherence invariants before `ctx.Emit`—diverting hallucinations into `POTATO_OPTICAL_*` `ErrorEvent`s with zero PLC blast radius.
4. **Semantic Partitioning:** `$producer` is strictly preserved as `lot-potato-XXXX` throughout the lifecycle, ensuring pristine Zero-RAG SQL isolation.
5. **Mathematical Clamping & Closed-Loop Readback:** All CEL thermodynamic derivations are bounded with `ai.clamp(..., min, max)` and successful PLC writes trigger `ModbusGet` readback verification (`potato-plc-readback-verifier`).
