# 🧠 Prompting Strategies for Local LLMs in Bindu

This document provides technical guidelines and prompt design strategies for operators, developers, and AI agents. Its goal is to optimize inference with local LLMs (e.g., Qwen 2.5, Llama 3) under the strict grammar-guided decoding constraint (`strict: true`) built into Bindu's **Semantic AI Reactors**.

> [!IMPORTANT]
> **Core Architectural Thesis — "AI Perceives. Math Acts.":**  
> **The model never holds execution authority. AI perceives; mathematics acts.**  
> Grammar-guided decoding (`strict: true`) guarantees the *structural shape* of the JSON output, not semantic *truth*. Always pair constrained perception with deterministic `confidence_threshold` gates, CEL `ai.clamp(...)` bounds, and downstream `CELReactorSet` Horn clauses.

---

## ⚙️ Strict Grammar-Guided Decoding (`strict: true`)

In Bindu's architecture, when a reactor is triggered (for example, by a `FreezerTelemetry` event), the orchestrator inspects the JSON Schema of the expected response message (`response_message_type`).

Using that schema, Bindu builds a request payload for Ollama or vLLM that includes:
```json
"response_format": {
  "type": "json_schema",
  "json_schema": {
    "name": "MessageTypeName",
    "strict": true,
    "schema": { ... }
  }
}
```

### 🚨 What does `strict: true` mean during token generation?
1. **Vocabulary Constraint**: The local inference engine (Ollama/vLLM) forces the LLM to select only tokens that conform to the JSON Schema structure at generation time. The LLM cannot emit free-form prose, explanations, or preambles outside the JSON object.
2. **Additional Properties Forbidden**: `additionalProperties: false` is enforced. Any invented key emitted by the LLM causes an immediate failure in the inference backend.
3. **Required Fields**: Every field listed under `required` must be generated.

---

## 🎛️ Universal Bidirectional Type Coercion (Sanitization)

Bindu includes a type sanitization and coercion engine in `bprplugins/semantic_reactor_worker.go`. If an LLM emits slightly mismatched types due to model size limitations, Bindu automatically attempts to coerce them:

| JSON Schema Type | LLM Output (Example) | Coerced To |
| :--- | :--- | :--- |
| **`integer`** | `"123"` (String) | `123` (Int64) |
| **`integer`** | `45.67` (Float) | `45` (Int64) |
| **`integer`** | `true` (Boolean) | `1` (Int64) |
| **`number`** | `"45.67"` (String) | `45.67` (Float64) |
| **`boolean`** | `"true"` / `"yes"` (String) | `true` (Bool) |
| **`boolean`** | `1` (Integer) | `true` (Bool) |
| **`string`** | `75` (Integer) | `"75"` (String) |

> [!CAUTION]
> If conversion is impossible (for example, trying to coerce `"severe"` into an integer or `"undefined"` into a boolean), sanitization fails strictly and logs an `EMIT_PUBLISH_FAILED` error, discarding the message to prevent corrupted data from propagating across the mesh.

---

## 📝 Golden Rules for Prompt Construction

To avoid coercion failures and ensure small local parameter models (e.g., `Qwen 2.5 0.5B`) reason reliably, follow these guidelines in `system_instruction` and `semantic_prompt_template`:

### 1. Instruct Type Consistency Explicitly
Even though Bindu attempts type coercion, always instruct the LLM to emit the native primitive types directly to reduce sanitization overhead and prevent hard failures.

*   *Bad Prompt*: `Determine the estimated minutes until total freeze.` (The LLM may answer `"15 minutes"`, which breaks integer coercion).
*   *Good Prompt*: `The field "estimated_minutes" MUST be strictly a numeric integer (e.g., 15); never include units or wrap it in quotes as a string.`

### 2. Define Mutually Exclusive Rules for Enums
If the output schema has enum-constrained fields, provide exact logical rules for each state in the system instructions (or declaratively via `questions.criteria`).

```text
Use the following rules to determine "risk_level":
- 'CRITICAL': If current temperature is above -15 C.
- 'NOMINAL': If temperature is at or below -15 C and the door has remained closed.
```

### 3. Automatic Key Normalization
Bindu's orchestrator normalizes keys emitted by the LLM:
*   Strips spaces and hyphens, converting them to underscores (`_`).
*   Lowercases all keys.
*   *Smart Alias Resolution*: The engine resolves common LLM abbreviations against the target response schema. For example, if the LLM emits `"yellow": 5`, Bindu automatically maps it to `"yellow_flowers": 5`.

### 4. Handling Null or "Empty" Cases
Bindu's structured schemas forbid missing required fields. Instruct the LLM which fallback values to use when data is insufficient.

```text
If you cannot predict the root cause ("root_cause_prediction"), set the value to "UNKNOWN" or "INSUFFICIENT_DATA". Never leave the field empty or null.
```

---

## 📋 Complete Configured Reactor Example

Below is a valid JSON reactor configuration for a temperature and door sensor, optimized for structured decoding:

```json
{
  "reactor_id": "freezer-cold-chain-guard",
  "api_endpoint": "http://192.168.12.160:11434/v1/chat/completions",
  "model_id": "qwen2.5-coder:0.5b",
  "max_concurrency": 2,
  "trigger_message_types": ["FreezerTelemetry"],
  "history_count": 5,
  "response_message_type": "StorageRiskAssessment",
  "confidence_threshold": 0.75,
  "mapping_template": {},
  "system_instruction": "You are a vaccine cold-chain monitoring assistant. Analyze the telemetry and history and respond solely with a valid JSON object matching the StorageRiskAssessment schema. STRICT FORMAT RULES: 1) 'risk_level' must be a string from the enum: ['NOMINAL', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL']. 2) 'estimated_minutes_to_spoilage' must be an integer (e.g., 15), never a string. 3) 'root_cause_prediction' must be a concise explanatory string. 4) Do not add any prose outside the JSON structure.",
  "semantic_prompt_template": "Sensor Data:\nCurrent temperature: {{index .trigger_event \"fields\" \"temperature\"}} C\nDoor open: {{index .trigger_event \"fields\" \"door_open\"}}\n\nRecent History (Previous telemetry):\n{{range .history}}\n- Temp: {{index . \"fields\" \"temperature\"}} C, Door: {{index . \"fields\" \"door_open\"}}\n{{end}}\n\nGenerate the risk assessment in the required structured JSON format."
}
```

---

## 5. Context Budget (`max_context_tokens`), Projected History, and `questions`

When deploying local models on Ollama or llama.cpp, keep three engine-native optimizations in mind:

1. **Protection Against Silent Truncation (`max_context_tokens`):** If you set `max_context_tokens` to match your model's `num_ctx` (e.g., `4096`), Bindu deterministically trims the oldest `.history` rows before sending the request, preventing Ollama from silently dropping the start of `system_instruction`.
2. **Projected Queries in `context_query`:** Instead of fetching `SELECT raw_json ...`, you can project only the required columns (`SELECT "$when" AS sample_time, json_extract(raw_json, '$.fields.temperature') AS temp ... ORDER BY "$when" DESC LIMIT ?`) using positional `?` parameters to save hundreds of tokens per inference.
3. **Declarative Rubrics in `questions`:** When you define `instructions` and `criteria` in the `questions` block, Bindu automatically injects them into `system_instruction` and `json_schema` property descriptions for `openai`/Ollama providers as well as `typesafe`.
