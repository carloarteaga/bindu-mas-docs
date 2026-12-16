# AISemanticReactorSet — Message Schema & Authoring Guide for AI Agents 🧠🤖

This document provides a precise schema definition and authoring contract for AI agents, developers, and tools to construct and publish `AISemanticReactorSet` messages to deploy or update AI reactors dynamically across the Bindu mesh.

---

## 📋 Message Identity & Envelope

In Bindu, a reactor configuration is deployed by publishing an envelope message with `$type: "AISemanticReactorSet"` to the system integration MQTT channel (`bindu/in`) or mesh route.

### Top-Level Envelope Properties

| JSON Path | Data Type | Required | Description |
| :--- | :--- | :--- | :--- |
| `$type` | String | **Yes** | Must be strictly `"AISemanticReactorSet"`. |
| `$group` | String | **Yes** | Typically `"mesh"`. |
| `$producer` | String | **Yes** | The node ID generating/delivering the configuration request (e.g. `"admin"`, `"node-1"`). |
| `$user` | String | **Yes** | Authorization identity (e.g. `"admin"`). |
| `$when` | String | **Yes** | ISO-8601/RFC3339 timestamp of configuration dispatch. |
| `fields` | Object | **Yes** | Container for the configuration payload. |
| `fields.gateway_node_id` | String | **Yes** | The target node ID where these reactors will be spawned and executed. |
| `fields.reactors` | Array of Objects | **Yes** | List of active reactor definitions running in parallel on the target node. |

---

## ⚙️ Reactor Object Schema Details

Each object inside the `fields.reactors` array defines a single independent AI reactor instance:

| Field Name | Data Type | Required | Description / Constraints |
| :--- | :--- | :--- | :--- |
| `reactor_id` | String | **Yes** | Unique alphanumeric identifier for the instance (e.g. `"thermal-guard"`). No spaces or special characters allowed. |
| `api_endpoint` | URL | **Yes** | OpenAI-compatible endpoint (`"http://localhost:11434/v1/chat/completions"`), Anthropic native Messages endpoint (`"https://api.anthropic.com/v1/messages"`), or TypeSafe System One endpoint (`"https://api.typesafe.ai/v1/systemone"`). |
| `api_key_secret` | String | No | Bearer or API key token for remote API gateways. For secure production use, reference encrypted secrets via `"secret:KEY_NAME"` (e.g. `"secret:TYPESAFE_API_KEY"`, `"secret:ANTHROPIC_API_KEY"`). Use placeholders (e.g. `"ollama-local"`) for local unauthenticated LLMs. |
| `model_id` | String | **Yes** | Exact catalog model name on the host (e.g. `"qwen2.5-coder:0.5b"`, `"qwen3.5:4b"`, `"claude-sonnet-4-20250514"`, or `"jev-latest"` / `"jev-1.14.0"` for TypeSafe System One). |
| `provider` | String | No | Optional protocol selector: `"openai"` (System-2 Chat/Completions), `"anthropic"` (native Claude `/v1/messages` with `x-api-key` and `tool_use`), or `"typesafe"` (System-1 `/v1/systemone` calibrated decisions). Auto-detected from `api_endpoint` or `model_id` if omitted. |
| `questions` | Object | No | Optional map of question primitives (`noul`, `choice`, `score`) with `instructions` and `criteria`. Compiled natively for `typesafe` (System One) and automatically propagated into `system_instruction` and `json_schema` `description` fields for `openai`/Ollama/Anthropic providers. |
| `max_concurrency` | Integer | **Yes** | Max concurrent asynchronous LLM tasks allowed (usually `1` or `2` for edge hardware). |
| `trigger_message_types` | Array of Strings | **Yes** | List of message types that activate the reactor (e.g. `["FreezerTelemetry"]`). |
| `trigger_condition` | String | No | Safe Google CEL pre-filter evaluated on CPU before executing the reactor (e.g. `"payload.temperature > -15.0"`). |
| `inference_timeout` | Integer | No | Optional custom execution timeout in seconds for LLM inference (default: `90`). Increase to prevent timeouts when loading heavy models on slow CPU/Edge hardware. |
| `hydration_timeout` | Integer | No | Optional SQL context hydration timeout in seconds (default: `10`), decoupled from `inference_timeout`. |
| `max_prompt_bytes` | Integer | No | Optional outgoing text prompt byte budget before calling the LLM (default: `1048576` / 1 MiB). Exceeding it emits `PROMPT_BUDGET_EXCEEDED`. |
| `max_context_tokens` | Integer | No | Optional estimated token budget (e.g. `4096` for local Ollama `num_ctx`). When exceeded, oldest `.history` rows are deterministically trimmed before failing with `PROMPT_BUDGET_EXCEEDED`. |
| `max_tokens` | Integer | No | Optional maximum output tokens requested from the LLM (defaults to `2048` on native Anthropic). Truncated responses emit `LLM_OUTPUT_TRUNCATED`. |
| `temperature` | Float | No | Optional sampling temperature (`0.0` to `2.0`). |
| `reasoning_effort` | String | No | Optional reasoning effort hint (`"none"`, `"minimal"`, `"low"`, `"medium"`, `"high"`). |
| `disable_thinking` | Boolean | No | Optional flag to disable extended thinking/reasoning mode (sets `reasoning_effort: "none"`, `think: false` on Ollama endpoints such as `qwen3.5`, and `thinking: {"type":"disabled"}` on native Anthropic). |
| `model_options` | Object | No | Optional provider-specific JSON parameters merged into the outgoing request body (e.g. `top_p`, `seed`). |
| `history_count` | Integer | **Yes** | Number of previous messages of the trigger type to pull from SQLite database memory. |
| `context_query` | SQL String | No | Parameterized SELECT query (`?`, no `{{...}}` interpolation or trailing `;`) against `v_messages`. Snapshotted at **enqueue time** with temporal & self-exclusion (`$when < trigger_when`, `$id != trigger_id`, `$id != causation_id`). Supports both `raw_json` envelopes and lightweight projected columns (`SELECT "$when" AS sample_time, json_extract(...) AS temp ...`). |
| `response_message_type` | String | **Yes** | The message type schema the LLM result is packed and published as (e.g. `"StorageRiskAssessment"`). |
| `confidence_threshold` | Float | **Yes** | Floating threshold (`0.0` to `1.0`). Inferences below this confidence score are skipped. |
| `mapping_template` | Object | **Yes** | Map translating LLM response fields to the output message fields. Can be `{}` for direct pass-through mode or populated for template transformation. |
| `output_condition` | String | No | Optional atomic **Post-AI Google CEL boolean gate** evaluated against `output` (the schema-coerced candidate message fields), `resp`, `payload`, `head`, `db`, `mesh`, `config`, and `schema` **before** `ctx.Emit`. If it evaluates to `false` or errors, emission is aborted and an `ErrorEvent` is published instead. |
| `error_mapping` | Object | No | Optional key-value map of CEL expressions (same Post-AI environment, without `secrets`) used to construct a domain-specific `ErrorEvent` when `output_condition` rejects the candidate output. Supports reserved keys (`error_type`/`code`, `severity`, `reason`/`message`, `group_id`, `origin_producer`, `topic`/`origin_topic`, `client_id`) plus arbitrary domain keys merged into `details`. |
| `system_instruction` | String | **Yes** | System persona, logical guards, and output formatting rules for the LLM. |
| `semantic_prompt_template` | String | **Yes** | Prompt template arrangement containing handlebars references to trigger details, history, and queries. |

> [!CAUTION]
> **🚫 Anti-Recursion Invariant for AI Agents (`E_REACTOR_RECURSIVE_LOOP`):**
> When generating or editing an `AISemanticReactorSet`, AI Agents **must ensure that `response_message_type` is NEVER identical to any type in `trigger_message_types`**.
> * Emitting the trigger message type creates an infinite recursive loop ($T \to \text{LLM} \to T \to \text{LLM} \dots$) wasting compute and token costs.
> * Always emit a distinct semantic output type (e.g. `FreezerTelemetry` ➔ `StorageRiskAssessment`).
> * Configurations violating this rule are rejected with error code `E_REACTOR_RECURSIVE_LOOP`.

> **Note on `mapping_template` Modes, Expressions, Type Coercion & Dynamic Aliasing:**
> - **Direct Pass-Through Mode (`{}`):** Use when the LLM prompt instructs the AI model to output keys matching the response message schema. Bindu emits the LLM JSON directly after key normalization, dynamic aliasing, and type coercion.
> - **Template Transformation Mode (Populated):** Use when LLM output keys differ from response schema keys or when evaluating math/fallback expressions (e.g. `"total_flowers": "{{or .fields.total_flowers (add .fields.yellow_flowers .fields.orange_light_flowers .fields.orange_dark_flowers)}}"`).
> - **Dynamic Smart Alias Resolution:** Bindu automatically resolves LLM abbreviations and variations into exact schema property keys using fuzzy/substring matching (e.g., mapping `"yellow"` or `"yellows"` ➔ `"yellow_flowers"`) at runtime based on the target response message type's schema properties. Unmapped temporary keys are cleaned up to prevent validation failures.
> - **Universal Schema-Driven Coercion & Sanitization:** Bindu automatically coerces primitive types bidirectionally based on the JSON Schema of the output message (`integer`, `number`, `boolean`, `string`). It clamps integer/number values to specified `minimum`/`maximum` boundaries, normalizes dates to RFC3339 format, executes smart substring/prefix matching for `enum` lists, and recursively coerces nested `object` and `array` JSON strings. Unparseable inputs fallback to safe schema defaults, ensuring 100% obedience rate at runtime.
> - **Grammar-Guided Decoding (System-2 LLMs) & "AI Perceives. Math Acts.":** Bindu automatically constructs a dynamic `json_schema` payload in `response_format` with `strict: true` and `additionalProperties: false`, constraining OpenAI, Ollama, and vLLM backends at token generation time. Remember: constrained decoding guarantees the *structural shape* of the JSON, not semantic *truth*. The model never holds execution authority; always enforce mathematical bounds (`ai.clamp`) and invariants in deterministic CEL (`mapping_template` / downstream `CELReactorSet`).
- **System One Hybrid Decision Compiler (TypeSafe AI / `Jev`):**
  When `provider: "typesafe"` is set (or `api_endpoint` targets `/v1/systemone` or `model_id` starts with `jev-`), Bindu acts as a **Hybrid Semantic Compiler**:
  1. **Zero-Config Auto-Compilation:** Bindu inspects the target `response_message_type` schema properties and automatically compiles parallel System One questions:
     - `boolean` property $\rightarrow$ `noul` question (returns calibrated probability `[0.0, 1.0]` in `resp.<field>_noul` and boolean decision in `resp.<field>`).
     - `string` with `enum` property $\rightarrow$ `choice` question (returns winning option in `resp.<field>`, per-option distribution in `resp.<field>_probabilities`, and calibrated certainty in `resp.<field>_confidence`).
     - `integer` / `number` property $\rightarrow$ `score` question (evaluates a 5-level ordered rubric and scales the continuous score to `[minimum, maximum]`).
  2. **Explicit Override (`questions`):** Authors may optionally pass a `questions` map in the reactor definition to customize `instructions` and `criteria` rubrics for `noul`, `choice`, or `score` primitives.
  3. **Calibrated Confidence Gate & CEL Synthesis:** Because System One models do not generate unconstrained prose (`string` without `enum`), any free-text explanation fields in `response_message_type` should be synthesized deterministically in `mapping_template` using Google CEL expressions over `resp.*` and `payload.*`.
> - **Designing for Polymorphic Triggers (Multiple Message Types):**
>   When subscribing to multiple message types (e.g., `["CountFlowersByColor", "ManualGardenSurvey"]`) with different schemas:
>   - **Conditional Prompting & Mapping Templates:** Use Go `text/template` condition blocks in the `semantic_prompt_template` and `mapping_template` to extract values conditionally (e.g., `{{if .fields.yellow_flowers}}{{.fields.yellow_flowers}}{{else if .fields.yellow_count}}{{.fields.yellow_count}}{{else}}0{{end}}`).
>   - **Safe CEL Expressions (`trigger_condition`):** Use type checks (e.g., `head["$type"] == "CountFlowersByColor"`) and the macro `has(payload.field_name)` to prevent execution errors when evaluating fields that are not present in all message schemas. For example: `(head["$type"] == "CountFlowersByColor" && has(payload.yellow_flowers) && payload.yellow_flowers > 5) || (head["$type"] == "ManualGardenSurvey" && has(payload.yellow_count) && payload.yellow_count > 5)`.

---

## 🛠️ Prompt Templating & Context Placeholders

The `semantic_prompt_template` is compiled using Go/Handlebars templating. AI engines can reference three context variables during compilation:

1.  `{{.trigger_event}}`: The raw JSON object of the event that activated the reactor.
    *   *Usage:* `{{index .trigger_event "fields" "temperature"}}`
2.  `{{.history}}`: A JSON array of historical messages of the trigger type (newest first).
    *   *Usage:* `{{range .history}} Temp: {{index . "fields" "temperature"}} {{end}}`
3.  `{{.context_query_results}}`: The output array of the `context_query` if defined.

---

## 📋 Complete Production JSON Example

AI Agents can use the following complete, validated message block as a baseline template:

> [!WARNING]
> **Avoid Backslash Copy-Paste Errors:**
> When copying the `context_query` SQL string from the JSON block below to paste into the **Context Query** field of the Console UI text box, make sure to remove any backslashes (`\`). Write normal double quotes: `"$type"` and `"$producer"`. The backslashes (`\"`) are only used for escaping quotes inside raw JSON files.

```json
{
  "$type": "AISemanticReactorSet",
  "$group": "mesh",
  "$producer": "node-1",
  "$user": "admin",
  "$when": "2026-06-29T14:46:00.000Z",
  "fields": {
    "gateway_node_id": "node-1",
    "reactors": [
      {
        "reactor_id": "freezer-cold-chain-guard",
        "api_endpoint": "http://192.168.12.160:11434/v1/chat/completions",
        "api_key_secret": "ollama-local",
        "model_id": "qwen2.5-coder:0.5b",
        "max_concurrency": 2,
        "inference_timeout": 90,
        "trigger_message_types": ["FreezerTelemetry"],
        "history_count": 5,
        "context_query": "SELECT raw_json FROM v_messages WHERE \"$type\" = 'FreezerTelemetry' AND \"$producer\" = ? ORDER BY \"$when\" DESC LIMIT 5",
        "response_message_type": "StorageRiskAssessment",
        "confidence_threshold": 0.75,
        "mapping_template": {
          "risk_level": "{{.fields.risk_level}}",
          "estimated_minutes_to_spoilage": "{{.fields.estimated_minutes_to_spoilage}}",
          "root_cause_prediction": "{{.fields.root_cause_prediction}}",
          "recommended_action_code": "{{.fields.recommended_action_code}}",
          "target_producer": "{{index .trigger_event \"$producer\"}}"
        },
        "output_condition": "!(output.risk_level == 'CRITICAL' && double(output.estimated_minutes_to_spoilage) > 60.0) && double(payload.temperature) > -25.0",
        "error_mapping": {
          "error_type": "'COLD_CHAIN_ASSESSMENT_INCONSISTENT'",
          "severity": "'warning'",
          "reason": "'LLM returned CRITICAL risk_level despite spoilage cushion ' + string(output.estimated_minutes_to_spoilage) + ' min at temp ' + string(payload.temperature)",
          "group_id": "'cold-chain-ai'",
          "origin_producer": "'vaccine-cold-chain-guard'",
          "assessed_risk_level": "string(output.risk_level)",
          "observed_temp_c": "double(payload.temperature)"
        },
        "system_instruction": "You are a cold chain monitoring AI agent protecting vaccine storage. You analyze temperature trends and output a single valid JSON object following the StorageRiskAssessment schema. Do not output any markdown formatting, preambles, or explanations. Only raw JSON. IMPORTANT RULES: 1. If the latest temperature is above -15 C or the door is open, risk_level MUST be 'CRITICAL'. Otherwise, it is 'NOMINAL'. 2. 'estimated_minutes_to_spoilage' MUST be a valid integer (e.g. 15). Never use a string. 3. 'root_cause_prediction' MUST be a non-empty string explaining the cause. Never use an integer. 4. 'recommended_action_code' MUST be a non-empty string. Never use an integer.",
        "semantic_prompt_template": "Analyze the risk for Freezer '{{index .trigger_event \"$producer\"}}' at locagram '{{index .trigger_event \"$where\"}}'.\n\nTrigger Event:\nTemperature: {{index .trigger_event \"fields\" \"temperature\"}} C\nDoor Open: {{index .trigger_event \"fields\" \"door_open\"}}\n\nHistorical trend of FreezerTelemetry (newest first):\n{{range .history}}\n- At {{index . \"$when\"}}: Temp: {{index . \"fields\" \"temperature\"}} C\n{{end}}\n\nOutput a JSON object:\n{\n  \"risk_level\": \"NOMINAL\" | \"LOW\" | \"MEDIUM\" | \"HIGH\" | \"CRITICAL\",\n  \"estimated_minutes_to_spoilage\": <int>,\n  \"root_cause_prediction\": \"<string>\",\n  \"recommended_action_code\": \"<string>\"\n}"
      }
    ]
  }
}
```

> [!NOTE]
> **Backwards-Compatible Deployment Rule:** Because `AISemanticReactorSet.reactors` items enforce strict schema validation (`additionalProperties: false`), `output_condition` and `error_mapping` are optional (`required: false`) and omitted when empty (`omitempty`). Only populate them when targeting nodes running a runtime version that supports Post-AI CEL gating.

---

## 🛡️ Atomic Post-AI CEL Gate (`output_condition`) & `ErrorEvent` Mapping

`AISemanticReactorSet` executes the complete **3-Tier Deterministic Sandwich (`CEL → AI → CEL`)** atomically inside a single reactor invocation, before any candidate message reaches the mesh:

1. **Pre-AI Gate (`trigger_condition`)**: Sub-microsecond CPU CEL filter decides whether to invoke the reactor at all.
2. **Hydration, Strict Credential/Media Resolution & Inference**: Snapshots `context_query` at enqueue time (filtering out future `$when > trigger_when`, `$id`, and `$causation_id`), resolves `secret:...` strictly in memory, fetches strict base64 media payloads, invokes OpenAI-compat / native Anthropic (`/v1/messages`) / System 1 (`Jev`), inspects `finish_reason` / `stop_reason` and HTTP status, runs `mapping_template` + smart alias/schema coercion + `confidence_threshold` + strict `MessageType` validation (`ValidateFullGenericMessage`).
3. **Atomic Post-AI Gate (`output_condition` + `error_mapping`)**: Evaluates `output_condition` against the **final coerced candidate fields (`output`)** alongside the raw AI output (`resp`), triggering event (`head`, `payload`), SQL context (`db`), topology (`mesh`), node config (`config`), and schema catalog (`schema`).
   - If `output_condition` evaluates to **`true`**, the event is emitted normally via `ctx.Emit`.
   - If `output_condition` evaluates to **`false`**, emission is atomically vetoed (no `response_message_type` message is emitted), `AICognitiveProfile` records `execution_status: "rejected_post_condition"`, and an `ErrorEvent` is emitted instead (default code `OUTPUT_CONDITION_REJECTED`, overridden by `error_mapping`).
   - **Fail-Closed Guarantee**: If `output_condition` encounters a runtime evaluation error or returns a non-boolean type, emission is aborted and `OUTPUT_CONDITION_EVAL_FAILED` is emitted.

### Post-AI CEL Environment & Security Contract
- **Available Variables**: `head`, `payload`, `db`, `mesh`, `config`, `schema`, `resp` (raw normalized LLM map), and **`output`** (final schema-coerced `response_message_type` fields map). Standard Bindu CEL libraries (`ai.*`, `strings.*`, `math.*`, `regex.*`, etc.) are enabled.
- **Zero-Secret-Leakage Invariant (`IncludeSecrets: false`)**: Unlike outbound `RESTReactorSet` header builders, the Post-AI CEL environment intentionally omits `secrets` / `secret(...)` so `ErrorEvent` diagnostic payloads constructed by `error_mapping` can **never** leak Vault credentials into `v_messages` or MQTT.

### `error_mapping` Reserved Overrides & Diagnostic `details`
Each key in `error_mapping` is an arbitrary Google CEL expression evaluated in the same Post-AI environment:

| Key | Target `ErrorEvent` Field | Notes |
| :--- | :--- | :--- |
| `error_type` (or `code`) | `fields.error_type` | Machine-readable domain error code (defaults to `OUTPUT_CONDITION_REJECTED`). |
| `severity` | `fields.severity` | Expected: `warning`, `error`, or `critical` (defaults to `warning`). |
| `reason` (or `message`) | `fields.message` | Human/agent diagnostic summary. |
| `group_id` | `fields.group_id` | Operational domain group (defaults to `reactors`). |
| `origin_producer` | `fields.origin_producer` | Culprit component ID (defaults to `reactor_id`). |
| `topic` (or `origin_topic`) | `fields.origin_topic` | Source MQTT topic context. |
| `client_id` | `fields.client_id` | Originating client identifier. |
| *Any custom key* | `fields.payload` (`details` JSON) | Merged into structured JSON inside `ErrorEvent` for downstream triage or audit. |

> [!CAUTION]
> **Avoid ErrorEvent Self-Loops:** Never subscribe an `AISemanticReactorSet` to `"trigger_message_types": ["ErrorEvent"]` unless its `trigger_condition` strictly excludes its own reactor/producer (e.g., `payload.origin_producer != 'vaccine-cold-chain-guard'`). Otherwise a Post-AI rejection could recursively trigger itself. If any `error_mapping` key fails CEL evaluation at runtime, the Post-AI veto still holds and the expression error is captured under `details.error_mapping_errors`.

---

## 🚨 AI Invocation & Post-AI `ErrorEvent` Catalog

Every critical failure before, during, or after LLM inference emits a typed `semantics.ErrorEvent` (and updates `AICognitiveProfile`):

| Error Code | Severity | When Emitted |
| :--- | :--- | :--- |
| `LLM_QUOTA_EXCEEDED` | `critical` | HTTP `402` or provider body markers (`insufficient_quota`, `quota_exceeded`, `billing_hard_limit`, `credit_balance`, etc.). |
| `LLM_RATE_LIMITED` | `error` | HTTP `429` (`Too Many Requests`); captures upstream `retry_after` when present. |
| `LLM_AUTH_FAILED` | `critical` | HTTP `401` / `403` invalid/expired API credentials or insufficient scope. |
| `LLM_SECRET_UNRESOLVED` | `critical` | `api_key_secret` uses `"secret:<KEY>"` but cannot be resolved from the Vault/environment. |
| `LLM_MODEL_NOT_FOUND` | `error` | HTTP `404` or missing `model_id` on OpenAI/Ollama/TypeSafe endpoint. |
| `LLM_CONTEXT_LENGTH_EXCEEDED` | `error` | Model rejected request due to context window limit. |
| `LLM_PROVIDER_UNAVAILABLE` | `error` | HTTP `5xx` upstream outage (`500`, `502`, `503`, `504`). |
| `LLM_OUTPUT_TRUNCATED` | `error` | LLM returned `finish_reason: "length"` (truncated partial response). |
| `LLM_CONTENT_REFUSED` | `warning` | LLM returned `finish_reason: "content_filter"` or a structured `refusal`. |
| `MEDIA_RESOLUTION_FAILED` | `error` | Strict attachment fetch (`media_uri` / base64 staging) failed before multimodal inference. |
| `RESPONSE_SCHEMA_UNAVAILABLE` | `critical` | Target `response_message_type` schema is missing from the local schema catalog. |
| `LLM_INCOMPLETE_RESPONSE` / `LLM_INVALID_JSON` | `error` | Empty completion, missing expected keys, or non-JSON model output. |
| `LLM_LOW_CONFIDENCE_FILTERED` | `warning` | Candidate score fell below `confidence_threshold`. |
| `OUTPUT_SCHEMA_VALIDATION_FAILED` | `error` | Coerced `output` violated `response_message_type` required fields or enum constraints. |
| `OUTPUT_CONDITION_REJECTED` | `warning` | Atomic Post-AI `output_condition` evaluated to `false` (overridable by `error_mapping`). |
| `OUTPUT_CONDITION_EVAL_FAILED` | `error` | Atomic Post-AI `output_condition` failed evaluation or returned non-bool (fail-closed). |
| `TRIGGER_CONDITION_EVAL_FAILED` / `LLM_CONCURRENCY_TIMEOUT` | `error` | Pre-filter CEL runtime error or worker semaphore timeout waiting for `max_concurrency` slot. |
| `REACTOR_DISPATCH_FAILED` / `REACTOR_PROCESS_EXITED` | `critical` | Host dispatcher failed sending event to BPR worker or worker OS process exited unexpectedly. |

---

## 🎛️ Command Line Management via Bindu Studio

AI models and system operators can validate, dry-run, inspect, and deploy reactor configurations directly using `bindu-studio`.

> [!TIP]
> **Certify Pre- & Post-AI Gates Locally with `dry-run`:**
> `bindu-studio semantic-ai-reactor dry-run --file ./poc_semantic_reactor_config.json --payload '{"temperature": -12.5}'` validates `trigger_condition`, `output_condition`, and `error_mapping`, reporting `rejected_output: true` and the exact `simulated_error_event` payload when a Post-AI gate vetoes emission.

### 1. Export Configurations
Retrieves the most recent `AISemanticReactorSet` configuration message for each active node in the database and saves them to a JSON file.

```bash
# Interactive selection of configurations to export
bindu-studio semantic-ai-reactor export --auth console:SuperSecret1

# Non-interactive export of all active configurations
bindu-studio semantic-ai-reactor export --auth console:SuperSecret1 --all --out-path ./export-reactors.json
```

### 2. Import & Deploy Configurations (Destructive Full Overwrite)
Parses an exported JSON file and replays the configurations into the mesh via MQTT.

> [!WARNING]
> **Destructive Overwrite Notice (`import` vs `merge`)**:
> `semantic-ai-reactor import` publishes a new `AISemanticReactorSet` message for the target node. In the SQLite ledger (`v_messages`), this has `retentionValue: 1` and **replaces all existing AI reactors on that node**. Any active reactors not present in the imported file are wiped out!
> The CLI displays a prominent warning and asks for interactive confirmation `(y/N)`. Pass `--yes` (`-y`) to confirm non-interactively.
> **Golden Rule:** ALWAYS prefer `semantic-ai-reactor merge` to safely upsert reactors without erasing existing configurations.

```bash
# Interactive import (prompts for confirmation before overwriting)
bindu-studio semantic-ai-reactor import --in-path ./export-reactors.json --auth console:SuperSecret1

# Non-interactive import (bypasses confirmation prompt with --yes)
bindu-studio semantic-ai-reactor import --in-path ./export-reactors.json --auth console:SuperSecret1 --all --yes
```

### 3. Merge & Incrementally Deploy Configurations (Safe Non-Destructive Upsert — Recommended)
Queries `v_messages` on the live cluster, merges new or updated reactor definitions with the active set running on the target gateway node by `reactor_id` (case-insensitive, preserving slice order), and redeploys the unified set while preserving all other existing reactors. Non-empty `reactor_id` is required, intra-node and intra-file `reactor_id` duplicates are rejected, and cross-node `reactor_id` collisions are blocked by default; pass `--move` to migrate a reactor from its previous node or `--allow-duplicate` to keep copies on multiple nodes. Removed reactors during `delete` or `--move` are hot-stopped and unregistered in-process by `SemanticReactorOrchestrator`.

```bash
# Safely merge configurations into target nodes
bindu-studio semantic-ai-reactor merge --in-path ./new-reactors.json --auth console:SuperSecret1 --all --yes

# Migrate an existing reactor_id from another node to the new target node
bindu-studio semantic-ai-reactor merge --in-path ./new-reactors.json --move --yes --auth console:SuperSecret1
```

### 4. Inspect Deployment Status & Clean Up Duplicates
Displays the live operational state of AI reactors running across all mesh nodes, flagging cross-node `reactor_id` duplicates (`DUPLICATE (also on: ...)`).

```bash
bindu-studio semantic-ai-reactor list --auth console:SuperSecret1
bindu-studio semantic-ai-reactor status --node bindu-minis --auth console:SuperSecret1

# Remove a reactor (--node auto-resolves when unique; allows deleting duplicate copies while protecting the last active instance in MASSolutionSet)
bindu-studio semantic-ai-reactor delete --node root --reactor <reactor_id> --yes --auth console:SuperSecret1
```

