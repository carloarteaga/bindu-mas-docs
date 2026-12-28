# Bindu Studio - System Configuration User Guide

Role of this document:

- Supporting operator guide for inspecting and editing runtime configuration
- Best used together with the canonical runtime logging guide when changing logging settings

For the canonical runtime logging behavior, see
`public/console/docs/Bindu Runtime Logging Model.md`.

This guide explains how to inspect and update system configuration using Bindu Studio.
It is written for operators and administrators.

---

## Overview

System configuration is the central runtime configuration for `bindu-root`.
It is stored in `runtime/config/binduConfig.json` (or `config/binduConfig.json` in legacy layouts) and validated in two layers:
1. Structural JSON Schema validation against `public/console/schema/binduConfigurationSchema.json`.
2. Semantic cross-validation (host RAM/CPU bounds for BadgerDB spools, `execution.*` mailbox bounds and reserved `plugin_env` guards, 6-field cron expressions, HTTPS/non-loopback OTA URLs, mesh `grace_seconds` bounds, and Console/WebSocket endpoint invariants).

Bindu Studio exposes `binduConfig.json` primarily through **functional, domain-oriented subcommands** with explicit typed flags (recommended for both human operators and AI agents), while preserving low-level schema-path commands (`get`, `set`, `plan`, `list`) for advanced scripting:

- Functional subcommands discover every option directly via `--help` and `bindu-studio hall --format json`.
- `show` commands display both `configured` (on disk) and `effective` (runtime defaults) values.
- Sensitive values (`smtp.password`, `enrollment_tokens`) are masked by default unless `--reveal` is passed.
- Deprecated/legacy keys (`time.ntp_server`, `maintenance.run_at_hour`, `console_tls`, `mqtt`, `integration_plane`) are hidden by default so operators and AI agents only see active contracts.

Restart behavior:

- Some changes require restarting `bindu-root`.
- Studio tells you when a restart is needed (`restart_required: true`).
- Restart policy defaults to `--restart never` (or use `--restart if-needed` / `--restart always`), or trigger manually with `bindu-studio reset-bindu`.
- `reset-bindu` uses the restart mechanism configured for the current root.
- In service-managed installs this may use systemd; in other installs it may use a different restart path.

Logging note:

- Bindu runtime logs to `stdout` or `stderr` in normal operation.
- Persistence and retention are handled by Linux `journald`, not by file logging inside Bindu.

---

## Commands at a glance

### Functional `system-config` Subcommands (Recommended)

```
bindu-studio system-config show            Executive overview (configured vs effective values)
bindu-studio system-config server          Inspect/update node identity (bindu_server.* & read-only installation_id)
bindu-studio system-config console-access  Inspect (show) or configure Console HTTP/HTTPS & WebSocket TLS mode
bindu-studio system-config studio          Inspect/update local Studio REST port (control_plane.studio)
bindu-studio system-config logging         Inspect/update log level, format, retention, and ErrorEvent bridge
bindu-studio system-config storage         Inspect/tune SQLite WAL & BadgerDB spools (default, spool_sql, spool_routing)
bindu-studio system-config execution       Inspect/tune actor mailboxes, CEL shards, and BPR plugin env (`plugin-env`)
bindu-studio system-config smtp            Inspect/configure SMTP email settings and secret:<KEY> vault references
bindu-studio system-config mcp-server      Inspect/configure MCP System BPR host settings (mcp_server.*, clients)
bindu-studio system-config system-plugins  Inspect/update built-in system plugin schedule (node_state_cron)
bindu-studio system-config plugin-policy   Inspect/update BPR certified bundle import policy
bindu-studio system-config mesh-security   Inspect/update mesh system key ID and PKI rotation cron
```

### Related Domain Configuration Commands

Operational domains that already own live workflows expose their `binduConfig.json` settings directly under their own command group:

```
bindu-studio maintenance policy show|set            maintenance_cron, maintenance_reset, maintenance_policy.retention
bindu-studio lifecycle backup config show|set       backup.cron, destinationDir, keepLast, configDir, modes
bindu-studio mesh link-policy show|set              mesh_connection_policy.* (keepalive, timeouts, grace, reconnect)
bindu-studio mesh parent-seed show|set|clear        mesh.parent.mqtt_address
bindu-studio mesh enrollment-tokens list|add|remove enrollment_tokens (node onboarding)
bindu-studio runtime ota-config show|set|clear      ota.delivery_base_url
```

### Low-Level Schema & Transfer Utilities

```
bindu-studio system-config validate        Validate binduConfig.json (JSON Schema + semantic cross-checks)
bindu-studio system-config get             Inspect a raw section by JSON key
bindu-studio system-config set             Update a raw field path (interactive or --section/--field/--value)
bindu-studio system-config plan            Preview a raw field change without writing
bindu-studio system-config export          Export configuration to file or JSON
bindu-studio system-config import          Import full configuration from file or stdin
bindu-studio system-config merge           Deep-merge partial configuration JSON
bindu-studio system-config list            List schema sections/keys (--include-deprecated for legacy keys)
```

---

## system-config get (inspect)

**What it does**

- Lets you pick a section
- Shows a readable tree of fields, descriptions, and current values

**Flow**

1) Pick a section
2) View the section tree

**Example session**

```
SYSTEM CONFIG — SECTIONS

1) control_plane        Control plane settings
2) mqtt                 MQTT broker configuration
3) storage              Persistence and retention
4) tls                  Certificates and TLS
5) logging              Logging configuration
6) smtp                 SMTP server configuration

Select section [1-6]:
> 1

control_plane

- studio                   Bindu Studio REST listener
  - bind                    Bind address for Studio REST
    value: "127.0.0.1"
  - port                    Port for Studio REST
    value: 18080

- console                  Console UI listener
  - bind                    Bind address for Console UI
    value: "127.0.0.1"
  - port                    Port for Console UI
    value: 8080
  - exposure                Exposure policy for Console UI
    value: "local"

- console_ws               Local Console MQTT-over-WebSocket listener
  - bind                    Bind address for Console live WebSocket
    value: "127.0.0.1"
  - port                    Port for Console live WebSocket
    value: 9444
  - exposure                Exposure policy for Console live WebSocket
    value: "local"
```

**Notes**

- Each field shows:
  - the field name
  - a short description
  - the current value
- Missing values are shown as `value: <missing>`.

**JSON output (advanced)**

```
bindu-studio system-config get --json
```

---

## system-config set (edit one or more fields)

**What it does**

- Starts an interactive editing session by default
- Lets you update multiple fields in the same section
- Uses schema-driven prompts and validation
- Writes once when you finish (unless `--dry-run`)
- Also supports a non-interactive single-field mode with `--section`, `--field`, and `--value`

**Editing loop (how it works)**

- Select a field
- Change its value
- Return to the field list
- Repeat as needed
- Select **Finish** to end the session

**Example editing loop**

```
EDIT logging

1) format   string   current: "text"
2) level    string   current: "INFO"
3) output   string   current: "stdout"
0) Finish

Select field [0-3]:
> 2

Field: level
Description: Log verbosity level.
Current value: "INFO"

Allowed values:
1) "DEBUG"
2) "INFO"
3) "WARN"
4) "ERROR"

Select [1-4]:
> 1

EDIT logging

1) format   string   current: "text"
2) level    string   current: "DEBUG"
3) output   string   current: "stdout"
0) Finish

Select field [0-3]:
> 0
```

**Type-specific input examples**

Boolean:

```
New value:
1) true
2) false
Select [1-2]:
> 1
```

Enum (fixed choices):

```
Allowed values:
1) "never"
2) "if-needed"
3) "always"
Select [1-3]:
> 2
```

String / integer:

```
New value (integer):
> 8443
```

List (array):

```
New values (comma-separated):
> a, b, c
```

**Save semantics**

- Changes stay in memory during the session.
- When you select **Finish**:
  - the configuration is validated
  - the configuration is written to disk (unless `--dry-run`)
- If `--dry-run` is used:
  - nothing is written
  - a plan is shown instead

**Validation**

- Invalid values are rejected.
- Studio prints a short error and re-prompts.
- Nothing is written until the value is valid.

**Flags**

- `--dry-run` : show a plan only, do not write
- `--restart never|if-needed|always` : restart policy after saving
- `--auth user:pass` : only used if a restart is requested
- `--section <name> --field <path> --value <raw>` : non-interactive single-field update

**Non-interactive example**

```bash
bindu-studio system-config set \
  --section bindu_server \
  --field contact_email \
  --value bindu-e2e@email.io \
  --yes \
  --restart never
```

---

## system-config plan (preview change)

**What it does**

- Same interactive flow as `set`
- Never writes
- Always prints a plan

**Example output**

```
PLAN

Section: control_plane
Change:
- console.port: 8080 -> 8443

Write: no (plan)
Restart policy: n/a
```

Use this when you want to preview a change safely.

---

## Logging section notes

When editing `logging` in `binduConfig.json`:

- `level` (string): Log verbosity (`DEBUG`, `INFO`, `WARN`, `ERROR`; default: `INFO`).
- `format` (string): Output structure (`json` or `text`; default: `json`).
- `retention_days` (integer): Maximum retention duration in days enforced by daily maintenance (default: `7`).
- `max_size_mb` (integer): Maximum total log storage quota in megabytes (default: `500`).
- `output` (string): Output stream (`stdout` or `stderr`; default: `stdout`).
- `error_events` (object, optional): Automatic `slog` → `ErrorEvent` forwarding settings (`enabled` boolean, `min_level` `"ERROR"`/`"WARN"`, `cooldown_seconds` integer `1..3600`).

Example CLI commands (with automatic host RAM/CPU and cross-field validation):
```bash
# Inspect effective SQLite and BadgerDB host profiles
bindu-studio system-config storage show

# Tune SQLite WAL & batched writer
bindu-studio system-config storage sqlite set \
  --writer-batch-size 200 \
  --writer-flush-interval-ms 50 \
  --yes

# Tune BadgerDB defaults and spool_routing overrides
bindu-studio system-config storage badger set \
  --block-cache-size-mb 32 \
  --index-cache-size-mb 16 \
  --value-threshold-bytes 4096 \
  --vlog-gc-interval-seconds 120 \
  --compression snappy \
  --yes
bindu-studio system-config storage badger set --scope spool_routing --sync-writes true --yes
```

Example resulting JSON configuration:
```json
"logging": {
  "format": "json",
  "level": "INFO",
  "retention_days": 7,
  "max_size_mb": 500,
  "error_events": {
    "enabled": true,
    "min_level": "ERROR",
    "cooldown_seconds": 5
  }
}
```

> [!NOTE]
> **Update Compatibility & Maintenance Enforcement**:
> On existing deployments updated from older releases, if `retention_days` or `max_size_mb` are absent from `runtime/config/binduConfig.json`, Bindu automatically applies production defaults (`7` days and `500` MB) in memory upon loading the configuration.
> During daily scheduled maintenance (and manual triggers), Bindu enforces these quotas using `journalctl --vacuum-*` when running as a systemd service, and via directory pruning for standalone logs under `runtime/logs/`.
> To inspect effective values or explicitly persist them to disk:
> ```bash
> bindu-studio system-config logging show
> bindu-studio system-config logging set --level INFO --retention-days 7 --max-size-mb 500 --yes
> bindu-studio system-config logging set --error-events-enabled true --error-events-min-level WARN --error-events-cooldown-seconds 10 --yes
> ```
> For operational details, consult `Bindu Runtime Logging Model.md`.

---

## SMTP section notes

When editing `smtp` (SMTP server configuration for email delivery):

- `enabled` (boolean): Enable or disable the email system plugin (`true`/`false`).
- `server` (string): Hostname or IP of the outgoing SMTP server (e.g. `smtp.gmail.com`).
- `port` (integer): Port for connection (e.g. `587` for StartTLS, `465` for SSL, or `1025` for mock Mailpit).
- `username` (string): SMTP username/account email (or `secret:<KEY>` via `--username-secret`).
- `password` (string): Password or App Password (recommended: `secret:<KEY>` via `--password-secret`).
- `from_address` (string): Sender address.
- `tls_policy` (string): TLS policy (`mandatory`, `opportunistic`, or `none`).

To configure SMTP via Studio CLI (storing credentials safely in `accessControlConfig.brs`):
```bash
bindu-studio secrets set SMTP_PASSWORD --value "<YOUR_APP_PASSWORD>" --yes
bindu-studio system-config smtp set \
  --enabled true \
  --server smtp.gmail.com \
  --port 587 \
  --from-address alerts@example.com \
  --username alerts@example.com \
  --password-secret SMTP_PASSWORD \
  --tls-policy mandatory \
  --yes
bindu-studio system-config smtp show
```

---

## MCP Server section notes (`mcp_server.*` for `bindu-mcp-plugin`)

When configuring `mcp_server` in `binduConfig.json` (root-only conditional System BPR adapter):

- `enabled` (`boolean`, default `false`): Enables or disables `bindu-mcp-plugin` on `bindu-root`.
- `bind` (`string`, default `127.0.0.1`), `port` (`integer`, default `8443`), `endpoint_path` (`string`, default `/mcp`): Streamable HTTP listener settings.
- `tls.*`: `mode` (`auto` | `custom` | `disabled`), `cert`, `key`, `client_auth` (`none` | `verify_if_given` | `require_and_verify`), `client_ca_file` (external CA isolated from the internal mesh CA).
- `allowed_origins` (`[]string`): Strict Origin URLs (`scheme://host[:port]`) allowed to connect (DNS rebinding mitigation).
- `auth.*`: `mode` (`eddsa_jwt` | `mtls` | `eddsa_and_mtls` | `none_local_only`), `clock_skew_seconds`, and `clients[]` (`caller_id`, `public_key_ed25519` supporting `secret:<KEY>`, `scopes`, `rate_limit_per_min`, `max_concurrent_calls`).
- `execution.*`: `default_timeout_ms`, `max_request_bytes`, `idempotency_window_seconds`, `max_concurrent_global`, `restart_policy`.
- `design_time.*`: `allow_studio_tools`, `docs_readonly` (for `--mcp-stdio` mode).
- *(Semantic MCP contracts — `resources.*`, `tools.exposed_tools[]`, and `subscriptions.*` — are managed declaratively as `MCPServerSet` artifacts via `bindu-studio mcp-server` or `/console/mcp-server`, not in `binduConfig.json`.)*

> [!NOTE]
> **Architectural Scope: Single-MAS Production Boundary & Singleton MCP Design**
>
> `bindu-root` and `bindu-mcp-plugin` are intentionally designed around a **one-MAS-per-deployment** production model optimized for resource-constrained edge and embedded hardware. The MCP contract (`MCPServerSet`) is exposed as a **root-only singleton** (`Routing: ["local"]`, `RetentionMode: "count"`, `RetentionValue: 1`) rather than a multi-tenant profile registry.
>
> * **Development / Prototyping:** Running multiple MAS solutions on a single `bindu-root` instance is supported for development and testing in trusted environments (using domain-prefixed `tool_name`s, custom `required_scopes`, and CEL filtering on `caller_id` + `tool_name` inside a master `MCPServerSet`). Note that this separates action guardrails but does **not** isolate generic read queries over the shared `v_messages` ledger.
> * **Production Isolation:** In production, each MAS solution with distinct security, compliance, or confidentiality boundaries **must run in its own dedicated `bindu-root` instance** (preserving full physical isolation of SQLite WAL storage, TLS/mTLS, `auth.clients`, and `MCPServerSet`). Multiple lightweight Bindu instances can co-exist cleanly on the same host when needed.
> * **Why not a Multi-Tenant MCP Registry inside `bindu-root`?** Emulating multi-tenancy inside a single `bindu-mcp-plugin` process adds core complexity and memory/CPU overhead that contradicts Bindu's embedded footprint—and risks setting misleading isolation expectations over a shared ledger.
> * **Cross-MAS Collaboration (Roadmap — A2A Protocol):** Rather than multiplexing unrelated solutions inside one `bindu-root`, independent MAS deployments will interoperate as peer deterministic agents via the upcoming **Agent2Agent (`bindu-a2a-plugin`) gateway** while preserving strict process, ledger, and mTLS isolation per solution.

Example CLI commands:
```bash
bindu-studio system-config mcp-server show
bindu-studio system-config mcp-server get --field enabled --json
bindu-studio system-config mcp-server set --enabled=true --bind 127.0.0.1 --port 8443 --endpoint-path /mcp --auth-mode eddsa_jwt --yes
bindu-studio secrets set MCP_CLIENT_OPS_PUB --value "<BASE64_ED25519_PUB>" --yes
bindu-studio system-config mcp-server clients add --caller-id agent-ops-01 --public-key-secret MCP_CLIENT_OPS_PUB --scopes mcp:resources:read,mcp:tools:propose --yes

# Declarative MCPServerSet semantic contract (resources, exposed_tools, subscriptions)
bindu-studio mcp-server validate --file ./poc_mcp_server.json
bindu-studio mcp-server dry-run --file ./poc_mcp_server.json
bindu-studio mcp-server merge --file ./poc_mcp_server.json --yes --auth console:StrongPass123
```

---

## Storage section notes (SQLite WAL & Batched Writer)

When tuning `storage.sqlite` in `binduConfig.json` for high-throughput ingestion:

- `wal_journal_size_limit_mb` (integer, default: `64`, range `4..4096`): SQLite `PRAGMA journal_size_limit` in megabytes.
- `wal_checkpoint_interval_seconds` (integer, default: `30`, range `5..3600`): Background interval for adaptive WAL checkpoint maintenance (`PASSIVE`, escalating to `TRUNCATE`/`RESTART` when exceeding `wal_truncate_threshold_mb`).
- `wal_truncate_threshold_mb` (integer, default: `64`, range `4..4096`): WAL file size threshold in megabytes that triggers truncation/restart checkpointing.
- `writer_batch_size` (integer, default: `200`, range `1..5000`): Maximum messages persisted per batched SQLite write transaction (`dbwriter`).
- `writer_flush_interval_ms` (integer, default: `50`, range `1..5000`): Flush/coalesce interval in milliseconds for draining queued messages from `spool-sql/` into SQLite.

Example CLI commands (with automatic host RAM/CPU and cross-field validation):
```bash
# Inspect effective SQLite and BadgerDB host profiles
bindu-studio system-config storage show

# Tune SQLite WAL & batched writer
bindu-studio system-config storage sqlite set \
  --writer-batch-size 200 \
  --writer-flush-interval-ms 50 \
  --yes

# Tune BadgerDB defaults and spool_routing overrides
bindu-studio system-config storage badger set \
  --block-cache-size-mb 32 \
  --index-cache-size-mb 16 \
  --value-threshold-bytes 4096 \
  --vlog-gc-interval-seconds 120 \
  --compression snappy \
  --yes
bindu-studio system-config storage badger set --scope spool_routing --sync-writes true --yes
```

Example resulting JSON configuration:
```json
"storage": {
  "sqlite": {
    "wal_journal_size_limit_mb": 64,
    "wal_checkpoint_interval_seconds": 30,
    "wal_truncate_threshold_mb": 64,
    "writer_batch_size": 200,
    "writer_flush_interval_ms": 50
  }
}
```

> [!NOTE]
> Control-plane messages (`MASSolutionSet`, `CELReactorSet`, `AISemanticReactorSet`, `RESTReactorSet`, `DashboardDefinition*`, `NodePresence`, `ParentPresence`, `SystemVersion`, `MessageState`, and OTA/runtime update messages) use a priority spool lane (`sql_ctrl`) so they bypass telemetry backlogs automatically. SQLite read-pool cache size and `mmap_size` are also tuned automatically according to host RAM.

### BadgerDB Spool Tuning (`storage.badger`)

Bindu uses three BadgerDB spools (`spool-sql/` for buffered SQLite persistence, `spool-routing/` for mesh outbound queuing during WAN disconnects, and `spool-exec/` for bounded FIFO execution mailbox spillover when `delivery_policy` resolves to `"spool"`). By default, `storage.badger` selects a hardware-aware profile (`pi`, `edge`, or `server`) automatically for `spool-sql/` and `spool-routing/`, while `spool-exec/` uses a dedicated lightweight profile (`8/8/16 MiB` memtables, `2` memtables, `16/32/32 MiB` `.vlog` files) because it remains empty in steady state and reclaims disk faster after bursts. Only override `storage.badger` when tuning for constrained memory, high-churn payloads, or storage limits:

- `block_cache_size_mb` (`integer`, `1..4096`): SSTable block cache limit in MB. Must be `>= 1` when `compression` is enabled (`snappy` or `zstd`).
- `index_cache_size_mb` (`integer`, `0..2048`): Table index and bloom filter cache limit in MB (`0` = unbounded).
- `mem_table_size_mb` (`integer`, `8..512`) and `num_memtables` (`integer`, `2..16`): Write buffer size and count before flushing/stalling.
- `num_compactors` (`integer`, `0` or `2..16`): Background LSM compactors (`0` disables compaction; `1` is rejected by BadgerDB).
- `num_level_zero_tables` (`integer`, `1..32`) and `num_level_zero_tables_stall` (`integer`, `2..64`): L0 compaction trigger and write-stall threshold (`stall` must strictly exceed `num_level_zero_tables`).
- `value_log_file_size_mb` (`integer`, `1..1023`): Maximum `.vlog` segment size in MB.
- `value_threshold_bytes` (`integer`, `0..1048576`): Byte threshold above which payloads go to `.vlog` instead of the LSM tree (must not exceed 15% of `mem_table_size_mb`). Lowering this (e.g., `4096`) keeps large JSON payloads out of SSTables.
- `value_log_gc_interval_seconds` (`integer`, `30..86400`, default `300`) and `value_log_gc_discard_ratio` (`number`, `0.1..0.9`, default `0.5`): Background `RunValueLogGC` schedule and reclaim ratio.
- `compression` (`"none" | "snappy" | "zstd"`, default `"snappy"`) and `zstd_compression_level` (`1..9`, default `1`).
- `sync_writes` (`boolean`, default `false`): Force synchronous `msync` per write for power-loss durability at the expense of flash IOPS.
- `compact_l0_on_close` (`boolean`, default `false`) and `metrics_enabled` (`boolean`, default `true`).
- Optional per-spool overrides: `spool_sql` and `spool_routing` accept the same fields and override the top-level `storage.badger` values for that specific spool.

Example CLI commands (with automatic host RAM/CPU and cross-field validation):
```bash
# Inspect effective SQLite and BadgerDB host profiles
bindu-studio system-config storage show

# Tune SQLite WAL & batched writer
bindu-studio system-config storage sqlite set \
  --writer-batch-size 200 \
  --writer-flush-interval-ms 50 \
  --yes

# Tune BadgerDB defaults and spool_routing overrides
bindu-studio system-config storage badger set \
  --block-cache-size-mb 32 \
  --index-cache-size-mb 16 \
  --value-threshold-bytes 4096 \
  --vlog-gc-interval-seconds 120 \
  --compression snappy \
  --yes
bindu-studio system-config storage badger set --scope spool_routing --sync-writes true --yes
```

Example resulting JSON configuration:
```json
"storage": {
  "sqlite": {
    "writer_batch_size": 200,
    "writer_flush_interval_ms": 50
  },
  "badger": {
    "block_cache_size_mb": 32,
    "index_cache_size_mb": 16,
    "value_threshold_bytes": 4096,
    "value_log_gc_interval_seconds": 120,
    "compression": "snappy",
    "spool_routing": {
      "sync_writes": true
    }
  }
}
```

### Storage Advisor (`system-config storage [badger|sqlite] advise`)

Use the deterministic Storage Advisor (aliases: `advisor`, `optimize`) to audit `storage.badger` (`default`, `spool_sql`, `spool_routing`) and `storage.sqlite` against host hardware bounds, free disk space, and (when the runtime is reachable) structural `v_messages` statistics (`AVG(LENGTH(raw_json))`, `MAX(LENGTH(raw_json))`, sustained `msgs_per_minute`) and live process memory (`/api/v1/debug/memory`). Instantaneous CPU/RAM load spikes are intentionally ignored so recommendations remain reproducible.

Commands:
- `bindu-studio system-config storage advise` — Unified analysis of BadgerDB spools (including combined `spool_sql + spool_routing` RAM budget) and SQLite WAL/batch writer.
- `bindu-studio system-config storage badger advise [--scope all|default|spool_sql|spool_routing]` — BadgerDB-only analysis.
- `bindu-studio system-config storage sqlite advise` — SQLite WAL and batched writer analysis.

Key flags:
- `--target-profile pi|edge|server`, `--target-mem-mb <MB>`, `--target-cpus <N>`: Simulate a remote target node instead of using local CLI host hardware.
- `--storage-media sd|ssd|nvme`: Hint underlying disk media to tune compaction concurrency, compression (`snappy` vs `zstd`), and WAL checkpoint intervals.
- `--offline`: Skip live runtime queries and evaluate strictly from config, hardware bounds, and `stat` disk footprint.
- `--json`: Emit structured JSON report (`OK`, `OPTIMIZATION`, `CRITICAL` severities).
- `--apply --yes` (and optional `--dry-run`, `--restart`): Atomically apply recommended changes to `binduConfig.json` through Layer 2 validation.

Examples:
```bash
# Audit local node (combines host hardware, disk free space, and live v_messages stats if reachable)
bindu-studio system-config storage advise

# Simulate a 1 GiB Raspberry Pi with SD card storage and preview JSON recommendations
bindu-studio system-config storage advise --offline --target-profile pi --storage-media sd --json

# Audit only spool_routing or SQLite
bindu-studio system-config storage badger advise --scope spool_routing
bindu-studio system-config storage sqlite advise

# Apply recommendations atomically and verify with system-config validate
bindu-studio system-config storage advise --target-mem-mb 1024 --target-cpus 2 --storage-media sd --apply --yes
bindu-studio system-config validate
```

---

## Execution Engine, CEL Sharding & BPR `plugin_env` (`system-config execution`)

The `"execution"` section tunes in-process message dispatch capacity (`ExecutionEngine`), concurrent CEL worker sharding (`CELReactorPlugin`), and declarative non-secret environment variables injected into external BPR plugins (requires restarting `bindu-root`).

### Execution Parameters (`execution.*`)

- `plugin_mailbox_max_depth` (`integer`, `1..1000000`, default `10000`): Maximum queued envelopes per plugin actor shard before the MessageType's `delivery_policy` applies (`drop` fails loudly with `ErrPluginMailboxFull`, increments drop counters, logs a rate-limited `WARN`, and emits an aggregated `ErrorEvent`; `spool` spills FIFO to `data/spool-exec`; `reject` returns `ErrRejectPacket` before `SaveMessage`).
- `plugin_mailbox_warn_threshold` (`integer`, `1..1000000`, default `256`): High-watermark queue depth that triggers a rate-limited `WARN` log (`execution.plugin.mailbox.high_watermark`). Semantic validation enforces `plugin_mailbox_warn_threshold <= plugin_mailbox_max_depth`.
- `plugin_spool_max_messages` (`integer`, `>= 0`, default `0` = host profile: `10000` `pi`, `50000` `edge`, `200000` `server`): Hard cap on total envelopes buffered in the bounded BadgerDB execution spillover spool (`data/spool-exec`). Once reached, even `"spool"` types fail closed before persistence (`ErrPluginSpoolFull` / `ErrRejectPacket`). Live pending message counts (`exec_spool.depth`, `exec_spool.max_messages`, `exec_spool.active_shards`) are exposed at `GET /api/v1/debug/execution`.
- `outbound_queue_capacity` (`integer`, `64..1000000`, default `4096`): Total bounded capacity distributed across sharded async outbound routing workers (4–8 workers hashed by `$producer`).
- `cel_worker_shards` (`integer`, `0..64`, default `0`): Worker shard count for `CELReactorPlugin` (`0` = automatic `GOMAXPROCS` clamped to `[2..32]`, minimum `4` on `root`; manual override `1..64`). Sharding hashes by `$producer` to preserve strict causal ordering per producer while isolating slow `context_query` paths.
- `plugin_env` (`object`): Per-plugin non-secret environment map (`<plugin_id> -> {<VAR>: "<value>"}`). Reserved runtime/secret prefixes (`BINDU_PLUGIN_*`, `BINDU_QUERY_*`, `BINDU_MASTER_KEY`, `BINDU_ENROLLMENT_TOKEN`, `SECRET_*`) are rejected during validation and stripped at spawn. Use `bindu-studio secrets` for credentials.

Example CLI commands:

```bash
# Inspect configured vs effective execution settings and plugin_env overrides
bindu-studio system-config execution show
bindu-studio system-config execution show --json

# Tune actor mailboxes, outbound queues, and CEL worker shards
bindu-studio system-config execution set \
  --plugin-mailbox-max-depth 20000 \
  --plugin-mailbox-warn-threshold 512 \
  --outbound-queue-capacity 8192 \
  --cel-worker-shards 6 \
  --yes

# Reset numeric execution overrides to runtime defaults (preserves plugin_env)
bindu-studio system-config execution set --reset-defaults --yes

# Set, inspect, and unset declarative environment variables per BPR plugin
bindu-studio system-config execution plugin-env set \
  --plugin bindu-madridbus-plugin \
  --env MADRIDBUS_MAX_LEDGER_VEHICLES=300 \
  --yes
bindu-studio system-config execution plugin-env show --plugin bindu-madridbus-plugin
bindu-studio system-config execution plugin-env unset \
  --plugin bindu-madridbus-plugin \
  --key MADRIDBUS_MAX_LEDGER_VEHICLES \
  --yes
```

Example resulting JSON configuration:

```json
"execution": {
  "plugin_mailbox_max_depth": 20000,
  "plugin_mailbox_warn_threshold": 512,
  "outbound_queue_capacity": 8192,
  "cel_worker_shards": 6,
  "plugin_env": {
    "bindu-madridbus-plugin": {
      "MADRIDBUS_MAX_LEDGER_VEHICLES": "300"
    }
  }
}
```

### Execution Advisor (`system-config execution advise`)

Use the deterministic Execution Advisor (`bindu-studio system-config execution advise`, aliases: `advisor`, `optimize`) to inspect actor mailbox depth, outbound routing queue saturation, `$producer` shard collapse, and SQL `context_query` shard sizing against host hardware and (when live) `/api/v1/debug/execution` + `CELReactorSet`:

```bash
# Live analysis against running bindu-root
bindu-studio system-config execution advise --json

# Offline simulation for Pi / Edge / Server hardware targets
bindu-studio system-config execution advise --target-profile pi --offline --json

# Apply recommended execution.* tuning atomically (validates binduConfig.json schema)
bindu-studio system-config execution advise --apply --yes
```

- **Rules Evaluated**: `EXEC_MAILBOX_DROPS` (`CRITICAL`), `EXEC_MAILBOX_PRESSURE`, `EXEC_SHARD_COLLAPSE` (warns when 1 `$producer` pins all traffic—avoiding blind shard inflation), `EXEC_PRODUCER_SKEW`, `EXEC_OUTBOUND_QUEUE_PRESSURE`, `EXEC_WARN_THRESHOLD_RATIO`, `EXEC_CEL_SQL_SHARD_EXPANSION`, `EXEC_CEL_SHARDS_OVERPROVISIONED`, `EXEC_CEL_SHARDS_UNDERPROVISIONED`, and `EXEC_EDGE_MEMORY_GUARDRAIL`.

---

## system-config validate

**What it does**

- Validates the full `binduConfig.json` against the schema
- Does not change anything

**When to use it**

- After upgrades
- After manual edits
- When troubleshooting

**Example**

```
bindu-studio system-config validate
```

---

## system-config console-access (remote access & TLS wizard)

**What it does**

- Configures Web Console, Dashboard Viewer, and Kiosk access mode
- Automatically synchronizes both HTTP/HTTPS and WebSocket WSS listener endpoints
- Eliminates manual JSON edits to prevent formatting corruption and crashes
- Validates the resulting configuration against `binduConfigurationSchema.json` before saving
- Automatically discovers and displays operational URLs and LAN IP endpoints

**Available Modes**

1. **`auto` (Native LAN HTTPS)**: Binds to `0.0.0.0` with `exposure: "lan"`. Signs a leaf certificate on boot with all discovered network SANs, authenticated by the Cluster Root CA. Kiosks and LAN tablets achieve zero-warning green locks via 1-click CA trust.
2. **`custom` (Enterprise BYOC)**: Binds to `0.0.0.0` with `exposure: "lan"` using customer-supplied TLS certificate and private key.
3. **`local` / `disabled` (Loopback HTTP)**: Binds strictly to `127.0.0.1` with `exposure: "local"`, disabling TLS. Remote access requires an encrypted SSH tunnel.

**Inspect Current Mode:**

```bash
bindu-studio system-config console-access show
bindu-studio system-config console-access show --json
```

**Interactive Wizard:**

```bash
bindu-studio system-config console-access
```

**Non-Interactive Examples:**

```bash
# Enable Native LAN HTTPS with cluster CA:
bindu-studio system-config console-access --mode auto --yes

# Enable Enterprise BYOC:
bindu-studio system-config console-access \
  --mode custom \
  --cert-file /etc/ssl/certs/company.pem \
  --key-file /etc/ssl/private/company.key \
  --yes

# Revert to loopback-only (SSH tunnel mode):
bindu-studio system-config console-access --mode local --yes
```

---

## Restart behavior

- If `bindu-root` is not running, changes apply on next start.
- If `bindu-root` is running, some changes require a restart.

Studio will tell you if a restart is needed.
To restart:

```
bindu-studio reset-bindu --auth user:pass
```

---

## Tips for operators

- Use `get` to inspect before making changes.
- Use `plan` to preview changes without writing.
- Use `set` for a single safe change at a time.
- Use `validate` after upgrades or manual edits.

---

## Multi-Instance Root Co-Hosting Checklist (Same Host)

When co-hosting multiple dedicated `bindu-root` instances on the same host (one MAS per instance for production isolation), allocate non-overlapping ports and paths across **both** `binduConfig.json` (`system-config`) and `mesh.json` (`bindu-studio mesh`):

* **`bindu-install-root`**: Distinct `--prefix` (isolates `runtime/`, SQLite WAL, BadgerDB, `runtime/tls/` CA, and `accessControlConfig.brs`) and distinct `--service-name`.
* **`binduConfig.json` listeners**:
  * `control_plane.console.port` — Web Console (`/console/`), **REST API (`/api/v1/*`)**, and **Kiosk Web-View (`/viewer`)**
  * `control_plane.console_ws.port` — Console WebSocket (`ws-console`)
  * `control_plane.studio.port` — Loopback **Studio & BPR SQL query REST API** (`127.0.0.1`)
  * `mcp_server.port` — `bindu-mcp-plugin` Streamable HTTP listener (when `mcp_server.enabled: true`)
  * `a2a_gateway.port` *(roadmap)* — `bindu-a2a-plugin` listener when enabled
* **`mesh.json` (`root.bindu.channels`) listeners**:
  * `rest_query.port` *(if enabled)* — Dedicated HTTPS **REST Query & Kiosk Web-View** (`/api/v1/messages/sql`, `/viewer`, `/artifacts/`, `/api/v1/tls/sign-node`); ensure it does not collide with `mcp_server.port`
  * `mesh_mqtt.port` — Inter-node mTLS mesh listener
  * `mqtt_integration.port` — External MQTTS ingress listener (`bindu/in`)
  * `ws_integration.port` — External WSS integration listener (`wss-integration`, required on `root`)
* **Backups, Identity, Kiosks & Media**: Separate `backup.destinationDir`, `bindu_server.producer_id`, per-instance cluster CA trust for kiosk browsers (`/viewer`), and out-of-band `MediaStorageSet` buckets.
