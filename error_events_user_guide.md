# ❗ ErrorEvent — Centralized Error Lifecycle, Filtering & Resolution Guide

## 1. Overview

Bindu treats runtime, schema, plugin, reactor, and structured application errors as first-class **semantic events** (`ErrorEvent`) stored in the SQLite WAL ledger (`v_messages`) and routed bottom-up (`["local", "parent"]`) to `bindu-root`.

The centralized `ErrorEvent` subsystem provides:
1. **Guaranteed Identity (`$id`) & Single Persistence**: Every `ErrorEvent` carries a unique `$id` (`uuid` or backfilled `err-legacy-<id>`), valid `$arriveTime`, and is persisted **once** (via MQTT ingress `bindu/in`, falling back to `DBErrorReporter` only when MQTT is unavailable).
2. **Multi-Dimensional Filtering & Resolution (`fixed` / `deleted` / `purge`)**: Operators and AI agents can inspect, filter, and resolve errors by `$id`, `$producer`, `origin_producer`, `$group`, `group_id`, `error_type`, `severity`, `topic`, `source_component`, MAS `--solution`, time window, or text search.
3. **Immediate Diagnostics Hygiene**: Marking an `ErrorEvent` as `fixed` or `deleted` hides it **immediately** from the Console Error Events modal, `bindu-studio doctor benchmark`, `bindu-studio reactors advise`, and `bindu-studio doctor`, while preserving an audit trail (`fixed_at`, `fixed_by`, `resolution_note`) until maintenance purges it.
4. **Automatic Go `slog` Error Hook**: Runtime `slog.Error` logs are forwarded asynchronously as `ErrorEvent`s while the MQTT publisher is active, with secret redaction, cooldown deduplication, and strict anti-recursion guards.
5. **Full Surface Parity**: Identical filtering and resolution capabilities across the **Web Console Modal**, **`bindu-studio error-event` CLI**, and **REST API (`/api/v1/error-events*`)**.

---

## 2. Canonical `ErrorEvent` Schema

`ErrorEvent` is a built-in system `MessageType` (`category: "system"`, `routing: ["local", "parent"]`, `persist: true`, `retentionMode: "count"`, `retentionValue: 100`, `longevity: "P7D"`).

| Field | Location | Type / Values | Purpose |
| :--- | :--- | :--- | :--- |
| `$id` | Envelope | `string` (UUID) | Guaranteed unique identifier for targeted `inspect` and `fix`. |
| `$producer` | Envelope | `string` | Gateway node ID that emitted the error (e.g. `root`, `node-1`). |
| `$group` | Envelope | `string` | Routing partition (canonically `mesh`). |
| `origin_producer` | `fields` | `string` | Actual culprit component/plugin/reactor (e.g. `bindu-sysmon-plugin`, `madridbus-emt-stop-arrives`). |
| `group_id` | `fields` | `string` | Operational subdomain (`plugins`, `reactors`, `storage`, `security`, `mesh`, `logs`). |
| `client_id` | `fields` | `string` | MQTT client ID or `slog:<node_id>`. |
| `error_type` | `fields` | `string` | Machine-readable error code (e.g. `BPR_PLUGIN_SPAWN_FAILED`, `PLUGIN_MAILBOX_FULL`, `SCHEMA_INVALID`, `REST_REACTOR_FETCH_FAILED`, `LLM_QUOTA_EXCEEDED`, `OUTPUT_CONDITION_REJECTED`, `LOG_*`). |
| `severity` | `fields` | `debug \| info \| warn \| error \| critical \| fatal` | Top-level severity (auto-normalized from payload or log level). |
| `status` | `fields` | `active \| fixed \| deleted` | Resolution lifecycle state (`active` by default). |
| `source_component` | `fields` | `string` | Originating subsystem (`dispatcher`, `bpr`, `cel`, `rest`, `semantic-ai`, `lifecycle`, `logger`). |
| `topic` | `fields` | `string` | Originating topic (`bindu/in`, `bindu/plugin/...`, `bindu/logs/...`). |
| `reason` | `fields` | `string` | Human-readable error explanation. |
| `payload` | `fields` | `string` | Original trigger payload or structured diagnostic JSON (capped at `4096` bytes). |
| `fixed_at` | `fields` | `date-time` (RFC3339Nano) | Timestamp when the error was marked `fixed` or `deleted`. |
| `fixed_by` | `fields` | `string` | Authenticated operator or API user who resolved the error. |
| `resolution_note` | `fields` | `string` | Optional audit note describing what was fixed. |

---

## 3. Resolution Lifecycle & Maintenance Hygiene

Unlike `DashboardDefinition` or `MASSolutionSet` (where a `"deleted"` tombstone deletes the entire `($type, $group, $producer)` triplet), `ErrorEvent` uses `root` / `<node_id>` as `$producer`. Deleting an entire node triplet would wipe unrelated errors from other plugins or reactors on the same node.

Instead, `ErrorEvent` resolution works per matched filter set via `DBWriter` (`sql_ctrl` lane):
- **`fixed` (default)**: Sets `fields.status = "fixed"`, `fixed_at`, `fixed_by`, and `resolution_note`. Immediately excluded from active Console views, `doctor benchmark`, `reactors advise`, and `doctor` diagnostics, while remaining queryable with `--status fixed` / `--status all` for 24h auditability.
- **`deleted`**: Sets `fields.status = "deleted"`. Immediately excluded from active views and physically deleted on the next `maintenance` run.
- **`hard_delete` / `purge`**: Physically removes matching rows from SQLite immediately via `DBWriter`.
- **Daily Maintenance**: `maintenance.RunNow` runs `PurgeResolvedErrorEvents` *before* evaluating triplet count retention — removing `status='deleted'` immediately and `status='fixed'` older than `24h`, while never wiping unrelated `active` `ErrorEvent`s on the same node.

---

## 4. Web Console: `❗ Error Events` Modal

Open the modal from the top bar (`❗ Error Events`).

1. **Filtering Toolbar**:
   - Filter by **Status** (`Active only`, `Fixed`, `Deleted`, `All`), **Severity**, **Producer (Node)**, **Origin Producer**, **Group / Group ID**, **Error Type**, **Time Range** (`All time`, `1h`, `24h`, `7d`, `30d`), and **Search** (`reason`, `topic`, `$id`).
   - Expand **Summary by error_type & severity** and click any badge to apply that quick filter immediately.
2. **✏️ Edit / Fix Mode**:
   - Click **✏️ Edit / Fix** in the modal header to reveal:
     - Row checkboxes + **Select all visible**
     - An optional **Resolution Note** input
     - Bulk actions: **✅ Fix Selected**, **🗑️ Delete Selected**, **✅ Fix All Filtered (N)**, **🗑️ Delete All Filtered (N)**, and **🧹 Purge Resolved**
     - Per-row quick buttons: **✅** (mark fixed) and **🗑️** (mark deleted).

---

## 5. CLI: `bindu-studio error-event`

`bindu-studio error-event` (aliases: `error-events`, `errors`, `err`) exposes full parity with the Console modal and emits AI-ready JSON (`--json`).

### Subcommands
- `bindu-studio error-event list` (`ls`): List and filter ErrorEvents.
- `bindu-studio error-event summary` (`stats`): Grouped counts by `error_type`, `severity`, `origin_producer`, `producer`, and `group_id`.
- `bindu-studio error-event inspect <id>` (`show`, `get`): Inspect deep diagnostics, original payload, and full envelope for one `$id`.
- `bindu-studio error-event fix` (`resolve`, `delete`, `clear`): Mark matching ErrorEvents as `fixed` (default), `deleted` (`--mark-deleted`), or hard-deleted (`--hard-delete`).
- `bindu-studio error-event purge`: Physically remove ErrorEvents already marked `fixed` or `deleted`.

### Safety & Examples
- Bulk `fix` commands (anything beyond a single `--id`) require `--yes` unless `--dry-run` is passed.

```bash
# List active errors for a specific plugin or reactor in JSON
bindu-studio error-event list --origin-producer bindu-sysmon-plugin --severity error --json

# Show grouped counts over the last 24 hours
bindu-studio error-event summary --range 24h

# Inspect a single ErrorEvent by $id
bindu-studio error-event inspect <error-id>

# Fix a single ErrorEvent with an audit note
bindu-studio error-event fix --id <error-id> --note "rebuilt plugin binary"

# Preview which ErrorEvents match a reactor before clearing them
bindu-studio error-event fix --origin-producer madridbus-emt-stop-arrives --dry-run

# Mark all matching errors for a MAS solution as fixed
bindu-studio error-event fix --solution coldchain-watchdog --note "schema synchronized" --yes

# Mark warn-level errors older than 24h for deletion and run purge
bindu-studio error-event fix --severity warn --older-than 24h --mark-deleted --yes
bindu-studio error-event purge --yes
```

---

## 6. REST API Endpoints

All endpoints live on `bindu-root` (`console` / `studio` listeners):
- `GET /api/v1/error-events` — Filtered list, facets, and summaries (`RequireQueryAuth` / `RequireApiReadOnlyOrAdmin`).
- `GET /api/v1/error-events/{id}` — Single ErrorEvent inspection (`RequireQueryAuth` / `RequireApiReadOnlyOrAdmin`).
- `POST /api/v1/error-events/fix` (alias `/resolve`) — Mark `fixed`, `deleted`, or `hard_delete`, with `dry_run` support (`RequireAdminAuth` / `RequireApiAdmin`).
- `POST /api/v1/error-events/purge` — Physically purge `fixed`/`deleted` rows (`RequireAdminAuth` / `RequireApiAdmin`).

---

## 7. Automatic Go `slog` → `ErrorEvent` Hook

Bindu wraps its default `slog.Handler` with `hookutils.ErrorEventSlogHandler`:
- **Lifecycle-gated**: Disabled during early startup (`InitRuntime`), activated only after the MQTT broker and `BinduHook` start (`StartMQTTServer`), and disabled at the start of `waitForShutdown` before closing HTTP/MQTT/DBWriter.
- **Zero-recursion & non-blocking**: Enqueues via a bounded non-blocking channel (`256`), skips internal error-pipeline prefixes (`error-event.*`, `dbwriter.*`, `db.save.failed`, `shutdown.*`) and `skip_error_event=true` / `WithSuppressLogErrorEvent(ctx)`, enforces per-signature cooldown deduplication, and redacts sensitive attribute keys (`password`, `secret`, `token`, `api_key`, `authorization`, `auth`, `key`).
- **Benchmark isolation**: Errors originating from the `slog` hook carry `source_component: "logger"` and do not inflate agent `ERR%` in `doctor benchmark` unless an explicit `reactor_id` or `plugin_id` attribute is present.

Configure via CLI (`bindu-studio system-config logging`) or under `logging.error_events` in `binduConfig.json` (validated by `public/console/schema/binduConfigurationSchema.json`):

```bash
bindu-studio system-config logging show
bindu-studio system-config logging set \
  --error-events-enabled true \
  --error-events-min-level ERROR \
  --error-events-cooldown-seconds 5 \
  --yes
```

```json
"logging": {
  "level": "INFO",
  "format": "json",
  "retention_days": 7,
  "max_size_mb": 500,
  "error_events": {
    "enabled": true,
    "min_level": "ERROR",
    "cooldown_seconds": 5
  }
}
```

---

## 8. Semantic AI Reactor (`AISemanticReactorSet`) Error Codes & Custom `error_mapping`

The Semantic AI Reactor (`bprplugins/semantic_orchestrator.go`, `semantic_reactor_worker.go`, and host dispatcher) emits structured `ErrorEvent` messages (`group_id: "reactors"`) across every stage of inference and Post-AI gating:

| Category | `error_type` Codes | Typical Severity & Details |
| :--- | :--- | :--- |
| **Billing, Quota & Auth** | `LLM_QUOTA_EXCEEDED`, `LLM_AUTH_FAILED`, `LLM_SECRET_UNRESOLVED` | `critical` (`402`/billing/credit markers, `401`/`403`, or unresolved `"secret:<KEY>"` Vault pointer). |
| **Rate Limit & Upstream Outage** | `LLM_RATE_LIMITED`, `LLM_PROVIDER_UNAVAILABLE`, `LLM_MODEL_NOT_FOUND`, `LLM_CONTEXT_LENGTH_EXCEEDED`, `LLM_HTTP_ERROR`, `LLM_CALL_FAILED` | `error` (`429` includes `retry_after`, `5xx`, `404` missing model, context overflow, network/deadline errors). |
| **Model Output Anomalies** | `LLM_OUTPUT_TRUNCATED`, `LLM_CONTENT_REFUSED`, `LLM_DECODE_FAILED`, `LLM_INCOMPLETE_RESPONSE`, `LLM_INVALID_JSON` | `finish_reason: "length"` (`error`), `content_filter`/`refusal` (`warning`), or invalid/incomplete JSON. |
| **Staging, Filtering & Schema** | `TRIGGER_CONDITION_EVAL_FAILED`, `HYDRATION_FAILED`, `MEDIA_RESOLUTION_FAILED`, `RESPONSE_SCHEMA_UNAVAILABLE`, `LLM_LOW_CONFIDENCE_FILTERED`, `OUTPUT_SCHEMA_VALIDATION_FAILED`, `LLM_CONCURRENCY_TIMEOUT` | Strict attachment staging failures, missing target schemas, confidence filtering, or schema validation rejection before emission. |
| **Atomic Post-AI CEL Gate** | `OUTPUT_CONDITION_REJECTED` *(or custom code via `error_mapping`)*, `OUTPUT_CONDITION_EVAL_FAILED` | Emitted when `output_condition` vetoes candidate emission (`false`) or fails evaluation (fail-closed). |
| **Worker / IPC Lifecycle** | `REACTOR_DISPATCH_FAILED`, `REACTOR_PROCESS_EXITED`, `EMIT_RESPONSE_FAILED` | `critical` / `error` when BPR dispatch fails or the worker process exits unexpectedly. |

### Custom Domain Context via `error_mapping`
When configuring an `AISemanticReactorSet`, an optional `error_mapping` CEL map builds domain-specific `ErrorEvent` records whenever `output_condition` evaluates to `false`:
- **Reserved override keys:** `error_type` (or `code`), `severity`, `reason` (or `message`), `group_id`, `origin_producer`, `topic` (or `origin_topic`), `client_id`.
- **Custom diagnostic keys:** Any additional keys are evaluated and attached as JSON fields inside `fields.payload` (`details`).
- **Security & failure handling:** Post-AI CEL expressions execute without access to `secrets` (`IncludeSecrets: false`). If any `error_mapping` expression fails at runtime, the emission veto still holds and the error string is recorded in `details.error_mapping_errors`.
- See [Semantic AI Reactor User Guide](./semantic_reactor_user_guide.md) and [AISemanticReactorSet Schema & Authoring Guide for AI](./AISemanticReactorSet%20Schema%20%26%20Authoring%20Guide%20for%20AI.md).
