# Bindu Studio — User Guide (Command Overview)

`bindu-studio` is the operator CLI for product lifecycle, runtime rollout, mesh operations, plugins, and system configuration.

## Command Surface (Current)

Current top-level commands:

- `access-control` — access-control configuration tools.
- `cel-reactor` — inspect (`list --node`), export, import/merge (`--move`, `--allow-duplicate`), delete, dry-run (`--node`), and validate CEL declarative transformation rules.
- `completion` — shell completion scripts.
- `config-state` — show whether config changes require restart.
- `dashboards` — export, import, list, and validate declarative dashboards.
- `doctor` — diagnostics commands (`paths`, `memory` for live runtime Go heap/pprof memory diagnostics, and `benchmark` / `bench` / `perf` for semantic latency and bottleneck analysis).
- `error-event` (aliases `error-events`, `errors`, `err`) — inspect, filter, mark `fixed` or `deleted`, and purge `ErrorEvent` records (`list`, `summary`, `inspect`, `fix`, `purge`).
- `fleet` — mass provision (`deploy`) and zero-config atomic release hot-swap (`push-binary`, alias `hot-swap`) for Bindu node fleets via concurrent Go SSH (`golang.org/x/crypto/ssh`).
- `geo-locagram` — manage global WGS84 coordinates (`NodeGeoLocation`), indoor Cartesian planes (`NodeLocalGeometry`), batch import/export, offline validation, and spatial event queries.
- `hall` — hierarchical command/flag help tree.
- `help` — help for any command.
- `iso` (alias `audit`, `check`) — automated technical conformance auditing against ISO/IEC industrial standards (IEC 62443, ISO 27001, ISO 25010, ISO 42001, ISO 20922, ISO 19111).
- `license` — inspect/update installed license token.
- `lifecycle` — product import, activation, and scheduled backup configuration (`backup config`).
- `maintenance` — run immediate ledger pruning (`run`) and configure scheduled maintenance/retention caps (`policy show|set`).
- `mcp-server` — validate, dry-run, merge, show, export, and reset the declarative `MCPServerSet` semantic contract (`resources`, `exposed_tools`, `subscriptions`) on `bindu-root`.
- `mesh` — inspect/update mesh topology, live diagnostics, link/parent-seed policy (`link-policy`, `parent-seed`), and node enrollment tokens (`enrollment-tokens`).
- `message-samples` — export persisted samples from SQL and replay them through `bindu/in`.
- `message-types` — inspect, audit dependencies (`use`), advise retention/routing (`advise` / `advisor` / `optimize`), import, export, update, and hot-reload message types.
- `plugin` — create/certify/apply/remove/list plugins.
- `query` — execute read-only SQL queries and rehydrate persisted message state to target gateway nodes via `bindu/in`.
- `reactors` — semantic & topological advisor (`advise` / `advisor` / `audit-solution` / `validate-solution`) for auditing CEL, Semantic AI, REST reactors, and BPR plugins inside MAS solutions, SQL hydration ASTs, output contracts, and `--smoke-plan` / `--smoke-test` verification.
- `reset-bindu` — restart `bindu-root` using the current installation's restart mechanism.
- `rest-reactor` — inspect (`list --node`), export, import/merge (`--move`, `--allow-duplicate`), delete, dry-run (`--node`), and validate REST call reactor configurations.
- `root-service` — manage `bindu-root` service lifecycle.
- `runtime` — runtime desired snapshots, runtime update delivery, and OTA delivery URL (`ota-config`).
- `schedule-event` — schedule, cancel, list, and purge distributed time-based events, timers, and digital twin awakening state machines.
- `secrets` (alias `integration-passwords`) — manage encrypted integration credentials, third-party API keys, and storage tokens in `accessControlConfig.brs`.
- `security` (alias `audit`, `scan`) — audit Go runtime and third-party dependencies for reachable vulnerabilities via static call-graph reachability analysis.
- `self-update` — update `bindu-studio` binary.
- `semantic-ai-reactor` — validate (Pre- & Post-AI CEL ASTs, schemas, questions), dry-run (`--node`, including `output_condition` / `error_mapping` veto simulation), export, import/merge (`--move`, `--allow-duplicate`), delete, and inspect (`list --node` / `status --node`) active semantic AI reactor deployments.
- `solution` — declarative MAS solution manifests and bundles (`MASSolutionSet`) for AI-driven deployment and cloning.
- `system-config` — inspect and manage `binduConfig.json` through functional subcommands (`show`, `server`, `console-access`, `studio`, `logging`, `storage`, `execution`, `smtp`, `mcp-server`, `system-plugins`, `plugin-policy`, `mesh-security`) and low-level schema/transfer tools (`validate`, `get`, `set`, `plan`, `list`, `export`, `import`, `merge`).

Use this to print the live command tree from your current binary:

```bash
bindu-studio hall
bindu-studio hall --format json
```

## Intent by Domain

- Product install/update/activation:
  `lifecycle`
- Runtime config/plugins rollout to nodes:
  `runtime`
- Plugin development and assignment:
  `plugin`
- Declarative CEL, REST, and Semantic AI Reactors:
  `cel-reactor`, `rest-reactor`, `semantic-ai-reactor`, `reactors` (`advise` / `audit-solution` / `validate-solution`)
  *(Note: All reactor validation commands strictly enforce the Anti-Recursion Safety Invariant `E_REACTOR_RECURSIVE_LOOP` — output/response message types cannot match trigger/input message types).*
- Distributed Time-Based State Machine & Timers:
  `schedule-event` (`schedule`, `cancel`, `list`, `purge`)
- Geospatial & Indoor Cartesian Planes:
  `geo-locagram` (`list`, `show`, `set`, `delete`, `geocode`, `local-plane`, `local-set`, `local-delete`, `import`, `export`, `validate`, `query`)
- Observability and Visualizations:
  `dashboards`
- Query & Node State Rehydration:
  `query` (`bindu-studio query rehydrate`), `message-samples`
- Mesh topology, live diagnostics, node control, and emergency recovery:
  `mesh` (topology: `tree`, `add`, `bulk-add`, `edit`, `move`, `delete`, `remove`, `apply`; diagnostics: `health`, `ping`, `node-presence`, `node-status`, `node-version`; control: `node-refresh`, `node-restart`; recovery: `rescue-parent`, `rescue-all`)
- Configuration and policy:
  `system-config`, `access-control`, `license`
- Operational tooling & security:
  `doctor` (`paths`, `memory`, `benchmark`), `error-event` (`list`, `summary`, `inspect`, `fix`, `purge`), `security`, `iso`, `config-state`, `root-service`, `reset-bindu`, `self-update`

## Guide Map

- Remote Console & SSH Tunneling: `how-to-manage-bindu-root-ssh.md`

- Plugins: `bindu-studio-plugin-user-guide.md`
- Reactor & Solution Semantic Advisor: `reactors_advisor_user_guide.md`
- CEL Reactors: `cel_reactor_user_guide.md`
- REST Reactors: `rest-reactor-user-manual.md`
- Semantic AI Reactors: `AISemanticReactorSet Schema & Authoring Guide for AI.md`
- Scheduled Events & Time Engine: `scheduled_events_user_guide.md`
- Geo-Locagram & Spatial Semantics: `bindu-studio-geo-locagram-user-guide.md`
- Dashboards: `dashboards_user_guide.md`
- Error Events & Resolution: `error_events_user_guide.md`
- Doctor Benchmark & Semantic Latency: `doctor_benchmark_user_guide.md`
- SQL Queries & State Rehydration: `queries_user_guide.md`
- Mesh: `Bindu Studio Mesh User Manual.md`
- Node deploy/runtime rollout details: `Bindu Studio Mesh Node Deployment.md`
- Lifecycle (product import/activation): `lifecycle-user-manual.md`
- System config: `Bindu Studio - System Configuration User Guide.md`
- Access control: `Bindu Access Control User Manual.md`
- MAS Solutions & AI Cloner: `bindu_studio_solution_user_guide.md`

## Notes

- Hidden/internal commands are not part of operator workflows and are intentionally excluded from this guide.
- The authoritative source is always the running binary (`bindu-studio hall` / `bindu-studio <cmd> -h`).

## Scheduled Events & Timers Highlights

Notable `schedule-event` workflows for edge time orchestration:

```bash
# 1. Schedule a 30s delay timer on edge node
bindu-studio schedule-event schedule \
  --node node-dell-1 \
  --id silo-quarantine-batch-001 \
  --action recondition_wakeup \
  --producer lot-potato-4891 \
  --group coldchain \
  --delay-sec 30 \
  --payload '{"batch_id":"BATCH-4891","target_fryer_temp":178.5}'

# 2. Inspect active timers and awakening history
bindu-studio schedule-event list --node node-dell-1

# 3. Cancel a pending timer
bindu-studio schedule-event cancel --node node-dell-1 --id silo-quarantine-batch-001 --reason "Manual batch release"

# 4. Purge completed and expired timers from the ledger (leaves active future schedules)
bindu-studio schedule-event purge --older-than 24h
```

## Query & Rehydration Highlights

Notable `query` workflows for programmatic state rehydration:

```bash
# Rehydrate latest world geometry to a specific gateway node
bindu-studio query rehydrate \
  --sql 'SELECT * FROM v_messages WHERE "$type" = '\''NodeLocalGeometry'\'' ORDER BY "$when" DESC LIMIT 1' \
  --targets node-1 \
  --auth console:Pass123

# Rehydrate MAS solution set to multiple edge nodes with JSON output
bindu-studio query rehydrate \
  --sql 'SELECT * FROM v_messages WHERE "$type" = '\''MASSolutionSet'\''' \
  --targets node-1,dell-debian1 \
  --auth console:Pass123 \
  --json
```

## Runtime Highlights

Notable `runtime` workflows in the current CLI:

- `bindu-studio runtime baseline status|diff|accept`
- `bindu-studio runtime desired show|commit`
- `bindu-studio runtime update wizard`
- `bindu-studio runtime config-backup list`
- `bindu-studio runtime config-backup create --note "..."`
- `bindu-studio runtime config-restore <backup-id>`

`runtime config-backup` and `runtime config-restore` are local root operations over `runtime/config`; they do not require `--auth`.

## Mesh Operations & Recovery Highlights

Notable `mesh` workflows for operational diagnostics and disaster recovery:

```bash
# 1. Cluster-wide health snapshot
bindu-studio mesh health

# 2. Inspect node presence, advertised IP endpoints, and lane readiness
bindu-studio mesh node-presence dell-debian1
bindu-studio mesh presence node-1 --json

# 3. Pull deep runtime telemetry (CPU, RAM, disk, active BPR plugins, reactors)
bindu-studio mesh node-status dell-debian1

# 4. Measure end-to-end mTLS MQTT ping round-trip time
bindu-studio mesh ping node-1 --count 3 --auth console:StrongPass123

# 5. Trigger immediate state telemetry recalculation from an edge node
bindu-studio mesh node-refresh dell-debian1 --reason "Post-rollout audit" --auth console:StrongPass123

# 6. Graceful edge node service restart
bindu-studio mesh node-restart node-1 --reason "Applying kernel updates" --yes --auth console:StrongPass123

# 7. Targeted emergency ParentPresence rescue (after node IP drift)
bindu-studio mesh rescue-parent --node-id dell-debian1 --node-ip 10.0.5.52 --auth console:StrongPass123

# 8. Batch emergency ParentPresence rescue across multiple nodes (subnets drift)
bindu-studio mesh rescue-all --nodes "node-1=10.0.5.51,dell-debian1=10.0.5.52" --yes --auth console:StrongPass123
bindu-studio mesh rescue-all --inventory /etc/bindu/production-nodes.txt --yes --auth console:StrongPass123
```

## Security & Vulnerability Auditing Highlights

`bindu-studio security audit` performs static call-graph reachability analysis against the official Go Vulnerability Database (`govulncheck`), ensuring zero false positives by alerting strictly on vulnerabilities actively reachable in compiled code paths:

```bash
# 1. Standard reachable vulnerability audit
bindu-studio security audit

# 2. Audit with verbose breakdown (including uncalled transitive dependencies)
bindu-studio security audit --show-all

# 3. Machine-readable JSON output for automated CI/CD and DevOps ingestion
bindu-studio security audit --format json
```

## ISO/IEC Industrial Conformance Auditing

`bindu-studio iso audit` executes an automated conformance test harness across the Bindu Core Engine, generating empirical audit dossiers mapped to official ISO/IEC standards. When connected to `bindu-root` (unless `--offline` is passed), it inspects live `v_messages` lineage + `AISemanticReactorSet` persistence (`ISO-42001-A.6.2.8` with `SkipLocalDB: true`), live CEL execution telemetry (`/api/v1/debug/execution` for `ISO25010-PE-1`), and live process memory (`/api/v1/debug/memory` for `ISO25010-PE-2`):

```bash
# 1. Live automated ISO/IEC compliance audit (probes /api/v1/messages/sql, /api/v1/debug/execution, /api/v1/debug/memory when connected)
bindu-studio iso audit --root-url http://127.0.0.1:8080 --auth console:password

# 2. Offline workspace static audit (explicitly tags offline synthetic probes)
bindu-studio iso audit --offline --strict

# 3. Audit specific industrial standard
bindu-studio iso audit --standard iec-62443
bindu-studio iso audit --standard iso-25010
bindu-studio iso audit --standard iso-42001

# 4. Export official JSON audit evidence dossier for CISO/auditor review
bindu-studio iso audit --format json --out ./dist/bindu-iso-report.json

# 5. Generate living Markdown conformance dossier
bindu-studio iso audit --format markdown --out ./docs/LIVE_ISO_AUDIT_REPORT.md
```

## Fleet Provisioning & Mass Drone Deployment (Concurrent Go SSH)

`bindu-studio fleet deploy` orchestrates mass provisioning, template-based topology cloning, and parallel rollouts across fleets of drones, edge gateways, and cloud VMs using native Go SSH (`golang.org/x/crypto/ssh`):

```bash
# 1. Mass deploy 50 drones using IP range and auto-naming by IP
bindu-studio fleet deploy \
  --template "drone-template" \
  --ips "10.0.1.1-10.0.1.50" \
  --ssh-user "pi" \
  --ssh-password "raspberry" \
  --naming "bn-{ip}" \
  --concurrency 25

# 2. Deploy using a JSON inventory with dynamic MAC address discovery
bindu-studio fleet deploy \
  --template "drone-template" \
  --inventory ./drones-fleet.json \
  --naming "drone-{mac}" \
  --concurrency 30

# 3. Simulate and preview node ID resolution without modifying the mesh or executing installations
bindu-studio fleet deploy \
  --template "drone-template" \
  --ips "192.168.10.0/28" \
  --naming "drone-{index:03d}" \
  --dry-run --json
```

### Zero-Config Fleet Release Hot-Swap (`fleet push-binary` / `hot-swap`)

`bindu-studio fleet push-binary` (alias `hot-swap`) synchronizes the active `root` node release across existing mesh edge nodes over native Go SSH (`golang.org/x/crypto/ssh`) without passing binary paths or architectures manually:

- **Zero-Config Discovery:** Resolves `activeVersion` from `<base-dir>/current` (`active.json` / symlink) and locates `<base-dir>/current/releases/<activeVersion>/tools/node/<os>-<arch>/bindu-node` (plus `bindu-install-node`, `public/console/schema/*`, `public/console/html/...`, `manifest.json`, and optionally the launcher with `--with-launcher`).
- **Platform & Host Resolution:** Resolves each target's IP and `<os>-<arch>` from `mesh.json` and root `NodePresence`/`SystemVersion` metadata, falling back to SSH `uname -sm` during preflight if undeclared. Fails fast in preflight (including `--dry-run`) if any target IP/host or platform binary cannot be resolved.
- **Dynamic Service & Process Discovery:** Automatically discovers the node's active `systemd` unit (`bindu-node.service` or dynamic `bindu*node*.service` units such as `bindu-e2e-node-*.service`, excluding `*root*`) via `systemctl show -p ExecStart`, or falls back to `MODE=process` (`ps -eo pid=,args=`) for non-systemd background nodes (e.g. E2E `node-1`) using `SIGTERM` + `nohup` relaunch with original CLI flags.
- **Topological Waves, Canary, `sudo -S` & Rollback:** Updates `--canary <node-id>` first (aborting the fleet on canary failure), then rolls out in topological waves (parent/relay nodes before child/leaf nodes, `--concurrency` default `4`), atomically syncing `releases/<activeVersion>/` and `active.json` (preserving `config/`, `tls/`, `data/`, and `identity/`), restarting the discovered `<unit>` via `sudo -n` (or `sudo -S` over stdin when `--ssh-password` / `BINDU_SSH_PASSWORD` is provided), verifying `systemctl is-active <unit>` (or `kill -0` in process mode) and `--version`, and automatically restoring `.bak` (`ROLLED_BACK`) on failure.

```bash
# 1. Push the active root release to all non-root mesh nodes with a canary gate
bindu-studio fleet push-binary --all-nodes --canary dell-debian1 --yes

# 2. Hot-swap specific nodes including the node launcher binary
bindu-studio fleet hot-swap --nodes bindu-pi3-uno,bindu-minis --with-launcher --yes

# 3. Preview preflight SHA-256 and topological wave plan without modifying nodes
bindu-studio fleet push-binary --all-nodes --dry-run --json
```

## Remote Console Access via SSH Port Forwarding

`bindu-studio` operates locally on the Bindu Root node. To access a loopback-bound Web Console remotely from an operator workstation (such as a Mac or Linux laptop), use standard OpenSSH port forwarding (`-L`), forwarding both the Console Web UI port and the live MQTT-over-WebSocket telemetry port:

```bash
# Standard ports (8081 HTTP / 9444 WebSocket):
ssh -N \
  -L 8081:127.0.0.1:8081 \
  -L 9444:127.0.0.1:9444 \
  operator@<ROOT_IP>

# Canonical / E2E ports (38080 HTTP / 39444 WebSocket):
ssh -N \
  -L 38080:127.0.0.1:38080 \
  -L 39444:127.0.0.1:39444 \
  carlos@192.168.12.157
```

Then open the local browser at `http://localhost:8081/console/` (or `http://localhost:38080/console/`).

Key flags:
- `-N`: Do not execute a remote shell command (port forwarding only).
- `-L <local_port>:127.0.0.1:<remote_port>`: Maps remote loopback ports to your local workstation.
- Add `-f` to run in background (e.g. `ssh -f -N -L ...`). Close with `Ctrl+C` or by terminating the background PID.

## MAS Solution Lifecycle & Declarative Deployments (`solution`)

`bindu-studio solution` manages end-to-end Multi-Agent System (MAS) solution declarations, bundles, packages, and life cycles (`MASSolutionSet`):

```bash
# 1. Register solution manifest (enforces preflight validation that declared artifacts are deployed)
bindu-studio solution register --file ./my-solution.json --yes --auth console:StrongPass123

# 2. Register solution manifest with preflight bypass (--force for staging/abstract catalog)
bindu-studio solution register --file ./my-solution.json --force --yes --auth console:StrongPass123

# 3. Export self-contained JSON bundle from active solution or manifest
bindu-studio solution export --file ./my-solution.json --out ./my-solution.bundle.json --auth console:StrongPass123

# 4. Strict offline semantic validation (verifies graph closure, schemas, and anti-recursion)
bindu-studio solution validate --file ./my-solution.bundle.json --strict

# 5. All-in-one atomic deployment (deploys schemas, plugins, reactors, dashboards, and registers manifest)
bindu-studio solution apply --file ./my-solution.bundle.json --yes --auth console:StrongPass123
```

> [!WARNING]
> **Operational Best Practice: Non-Destructive `merge` vs Destructive `import` & Mesh-Wide `reactor_id` Uniqueness**
> * For all aggregated artifact commands (`cel-reactor`, `semantic-ai-reactor`, `rest-reactor`, `dashboard`), **ALWAYS prefer `merge`** (`--yes`). `merge` queries `v_messages`, performs an idempotent upsert by ID, and preserves all other active rules.
> * `import` commands overwrite the entire active set with `retentionValue: 1` in SQLite, wiping out existing unreferenced items. `bindu-studio` now warns and requires interactive confirmation `(y/N)` before executing `import`.
> * **Intra-node, intra-file & cross-node `reactor_id` collision guard (`validate` / `import` / `merge` / `delete` / `list` / `solution apply`):** Duplicate `reactor_id`s (case-insensitive) within the same node or across multiple sets in one file are rejected in `import`/`merge` (and intra-node duplicates fail `validate`). Deploying a `reactor_id` that already exists on another node fails by default unless `--move` (migrates off previous nodes and hot-stops removed AI/REST sessions) or `--allow-duplicate` is passed. `solution apply` enforces the same guard when a bundle spans multiple `mesh_nodes` without per-reactor placement (`--allow-duplicate` / `--move`). `list` flags duplicates in `STATUS`/`PLACEMENT` (`DUPLICATE (also on: ...)`), `dry-run` honors `--node` for live and multi-node file disambiguation, and `delete` auto-resolves `--node` when globally unique while permitting duplicate cleanup on a node even when referenced by `MASSolutionSet` (still protecting the last active instance).
> * For message types, use `message-types merge` (idempotent upsert with hot reload). `message-types import` is append-only and fails if types already exist.




