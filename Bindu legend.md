# Bindu — Console & Studio Navigation Legend (Reality-Aligned)

This legend answers a simple operational question:

> **“Where do I go to do X?”**

Bindu follows one core architectural division:

> **Studio defines and governs contracts. Console observes and operates live state.**

- **Bindu Studio (`bindu-studio` CLI)** is the authoritative, file- and schema-driven engineering tool for contracts, packaging, certification, cryptography, fleet provisioning, and lifecycle governance.
- **Bindu Console (Web UI)** is the live operational surface for observing cluster telemetry, inspecting deductive provenance, running read-only SQL & spatial views, simulating/deploying runtime definitions, and managing running nodes.

---

## 1) Quick Lookup: “Where Do I Go to Do X?”

| Task / Goal | Bindu Console (Web UI) | Bindu Studio (`bindu-studio` CLI) |
| :--- | :--- | :--- |
| **Build, validate, pack, or apply a MAS Solution** | `📦 MAS Solutions` (Catalog, 6-step Wizard, Doctor) | `solution` (`validate`, `pack`, `apply`, `register`, `export`, `doctor`, `list`, `delete`) |
| **Define, inspect, or audit Message Types** | `🧬 Message Types` (Browse, edit, check `Usages`) | `message-types` (`list`, `show`, `validate`, `use`, `advise`, `import`, `merge`, `reload`, `gen-go`, `gen-examples`) |
| **Simulate & deploy CEL Horn-clause rules** | `🔀 CEL Reactor` (Configure, Dry-Run, Deploy) | `cel-reactor` (`validate`, `dry-run`, `import`, `merge`, `export`, `list`, `delete`) |
| **Simulate & deploy Semantic AI (SLM/VLM) rules** | `🧠 Semantic AI Reactor` (Configure, Dry-Run, Deploy) | `semantic-ai-reactor` (`generate`, `validate`, `dry-run`, `import`, `merge`, `status`, `list`, `export`, `delete`) |
| **Simulate & deploy REST Webhook bridges** | `🌐 REST Reactor` (Configure, Dry-Run, Telemetry) | `rest-reactor` (`validate`, `dry-run`, `import`, `merge`, `export`, `list`, `delete`) |
| **Audit full solution reactor wiring & liveness** | `📦 MAS Solutions` → Doctor | `reactors advise` |
| **Develop, certify, or deploy BPR Plugins** | `🔌 Plugins` (View status, details, run cron) | `plugin` (`init`, `doctor`, `dry-run`, `certify`, `deploy`, `apply`, `undeploy`, `remove`, `list`, `who-uses`) |
| **Schedule, cancel, or purge distributed timers** | `⏰ Schedule Events` | `schedule-event` (`schedule`, `list`, `cancel`, `purge`) |
| **Publish test events & benchmark latency** | `🚀 Publish Message` (+ `⚡ Doctor Benchmark`) | `message-samples import` · `doctor benchmark` |
| **Run SQL queries or rehydrate node state** | `🔍 Queries` (SQL over `v_messages` + Rehydrate) | `query` (`rehydrate`, SQL) · `message-samples` (`export`, `import`, `purge`) |
| **Create or view Zero-RAG SQL Dashboards** | `📊 Dashboards` (Interactive tiles & Chart.js) | `dashboard` (`list`, `validate`, `dry-run`, `import`, `merge`, `export`, `export-to-set`, `delete`, `purge-legacy`) |
| **Inspect & export Deductive Ontology DAG** | `🧬 Ontology` (Graph & provenance view) | `ontology` (`inspect`, `export`) |
| **Manage WGS84 maps & indoor Cartesian planes** | `🗺️ Geo-Locagram` | `geo-locagram` (`list`, `show`, `set`, `delete`, `geocode`, `local-plane`, `local-set`, `local-delete`, `import`, `export`, `query`) |
| **Define, validate, or provision Mesh Topology** | `💠 Mesh Config` (Tree, Diagram, Status, Ping, Logs, Restart) | `mesh` (`add`, `bulk-add`, `edit`, `move`, `validate`, `apply`, `tree`, `health`, `node-deploy`, `rescue-parent`) · `fleet` (`deploy`, `push-binary`) |
| **Configure S3 / MinIO / local Media Storage** | `📁 Media Storage` | `media-storage` (`list`, `active`, `set`, `import`, `export`) |
| **Manage Secrets, RBAC Users, mTLS PKI & License** | `📜 License` (View license status & limits) | `secrets` · `access-control` · `tls` (`info`, `export-ca`, `renew`) · `license` (`status`, `update`) |
| **Run OTA updates, backups & service lifecycle** | *(Not in UI — CLI governed)* | `lifecycle` · `runtime` · `root-service` · `node-service` · `reset-bindu` · `self-update` · `launcher-update` |
| **Configure `binduConfig.json` & Console access** | *(Not in UI — CLI governed)* | `system-config` (`show`, `server`, `console-access`, `studio`, `logging`, `storage`, `smtp`, `system-plugins`, `plugin-policy`, `mesh-security`, `validate`) · `maintenance policy` · `mesh link-policy|parent-seed|enrollment-tokens` · `runtime ota-config` · `lifecycle backup config` · `config-state` |
| **Run ISO/IEC conformance & security audits** | *(Not in UI — CLI governed)* | `iso audit` · `security audit` · `maintenance run` |

---

## 2) Bindu Console (Web UI · Observe · Operate)

**What the Console is**
- A **live operational UI** connected to a running `bindu-root` over HTTPS and MQTT-over-WSS.
- Focused on **observability, interactive dry-runs, live telemetry, SQL/spatial inspection, and runtime operations**.
- Supports **MAS Scope filtering** across views via the header `📦 MAS Scope` selector so teams can isolate one Multi-Agent System solution at a time.

**What the Console is NOT**
- Not the authoritative git/filesystem source of truth for `config/mesh.json` or `binduConfig.json`.
- Not where BPR Go plugins are scaffolded, compiled, or certified.
- Not where hardware-bound vault secrets (`accessControlConfig.brs`), mTLS CAs/leaf certs, OTA product releases, or systemd services are administered.

### Console Layout & Sidebar Menu (Current)

```
Bindu Console
├─ Top Header
│  ├─ 📦 MAS Scope Selector (filter Console views by active MAS solution)
│  ├─ Hide / Show Mesh Monitor toggle
│  ├─ ❗ Error Events modal (filter by severity/origin/type/status, inspect diagnostics, and ✏️ Edit/Fix/Delete resolved errors)
│  └─ 🚪 Session / Logout
│
├─ Left Sidebar (17 Modules)
│  ├─ 🏡 Home                  — High-level system overview & architecture summary
│  ├─ 🧬 Message Types         — Browse, search, create/edit/delete schemas, inspect Usages & semantics
│  ├─ 🚀 Publish Message       — Manually publish test messages & launch ⚡ Doctor Benchmark
│  ├─ 🔍 Queries               — Run read-only SQL queries over v_messages & rehydrate node state
│  ├─ 📊 Dashboards            — Select, build, and view Zero-RAG SQL Chart.js dashboards
│  ├─ 💠 Mesh Config           — View live mesh tree, 🕸️ topology diagram, 📊 status dashboard, node logs/ping/presence/version/restart
│  ├─ 🧬 Ontology              — Inspect & export the deductive ontology graph & dynamic provenance DAG
│  ├─ 🗺️ Geo-Locagram          — Live WGS84 operational map, indoor Cartesian local planes & spatial filters
│  ├─ 🔌 Plugins               — View installed BPR plugins, execution state (running/stopped) & trigger cron runs
│  ├─ 🧠 Semantic AI Reactor   — Configure, dry-run simulate & deploy AISemanticReactorSet cognitive pipelines
│  ├─ 🔀 CEL Reactor           — Configure, dry-run simulate & deploy CELReactorSet Horn-clause & transform rules
│  ├─ 🌐 REST Reactor          — Configure, dry-run simulate, inspect telemetry & deploy RESTReactorSet HTTP bridges
│  ├─ ⏰ Schedule Events       — Schedule, inspect, cancel & purge distributed timers and digital twin wakeups
│  ├─ 📦 MAS Solutions         — Solution Catalog, 6-step Builder Wizard, Dependency Doctor, Pack/Bundle Export & Apply
│  ├─ 📁 Media Storage         — Configure and broadcast local / MinIO / S3 out-of-band media storage settings
│  ├─ 📜 License               — Inspect license identity, node/capacity limits & installation context
│  └─ 📘 Help                  — Embedded Help Center, learning roadmaps & component documentation
│
└─ Bottom Persistent Panel
   └─ 📡 Mesh Monitor          — Live MQTT-over-WSS stream (Filter by Category/Type/Group/Producer, Pause, Clear, Msg Counter)
```

**Key rules (Console)**
- ✅ Shows **what is running right now** across the mesh.
- ✅ Supports **interactive dry-runs** (CEL, Semantic AI, REST, Doctor Benchmark) before deploying runtime rules.
- ❌ No direct editing of `binduConfig.json`, `accessControlConfig.brs`, mTLS PKI, or OTA release binaries.
- ❌ No implicit defaults or “blank means off” configuration behavior.

---

## 3) Bindu Studio (`bindu-studio` CLI · Define · Validate · Certify · Provision)

**What Studio is**
- The **authoritative CLI** for defining contracts, certifying artifacts, auditing conformance, and managing infrastructure lifecycles.
- Works deterministically on **declarative files, bundles, and encrypted stores** as well as live MQTT/HTTP/SSH control planes.
- Self-documenting via `bindu-studio hall` (full hierarchical command/flag tree and capability matrix across **36 root modules**).

**Mental model**
- Console = *live operational cockpit*
- Studio = *authoritative engineering pen & release engine*

### Studio Command Space (36 Root Modules)

```
Bindu Studio (bindu-studio)
│
├─ MAS Solutions, Schemas & Ontology
│  ├─ message-types        list | show | validate | use | advise | import | merge | update-type | delete | export | reload | gen-examples | gen-go | definition | sample | schema | system
│  ├─ ontology             inspect | export (Mermaid, DOT, JSON, JSON-LD)
│  ├─ solution             list | validate | pack | export | register | apply | delete | doctor
│  └─ reactors             advise (audit reactor wiring, SQL hydration, output contracts & solution liveness)
│
├─ Reactors, BPR Plugins & Time Engine
│  ├─ cel-reactor          list | validate | dry-run | import | merge | export | delete
│  ├─ semantic-ai-reactor  list | status | generate | validate | dry-run | import | merge | export | delete
│  ├─ rest-reactor         list | validate | dry-run | import | merge | export | delete
│  ├─ plugin               init | doctor | dry-run | certify | export | deploy | apply | undeploy | remove | list | who-uses
│  └─ schedule-event       schedule | list | cancel | purge
│
├─ Observability, Queries, Spatial & Media
│  ├─ dashboard            list | validate | dry-run | import | merge | export | export-to-set | delete | purge-legacy
│  ├─ query                <sql> | rehydrate (rehydrate persisted state to gateway nodes via bindu/in)
│  ├─ message-samples      export | import | purge
│  ├─ geo-locagram         list | show | set | delete | geocode | local-plane | local-set | local-delete | import | export | validate | query (within-bbox | branch)
│  ├─ media-storage        list | active | set | import | export
│  └─ maintenance          run | policy (show | set) (retention pruning, scheduled cron & global caps)
│
├─ Mesh Topology, Fleet SSH & Diagnostics
│  ├─ mesh                 tree | gateways | channels | platforms | validate | apply | add | bulk-add | edit | move | delete | remove | get | import | export | merge | link-policy | parent-seed | enrollment-tokens | node-deploy | health | ping | node-presence | node-status | node-version | node-refresh | node-restart | rescue-parent
│  ├─ fleet                deploy | push-binary (concurrent Go SSH provisioning & atomic hot-swap)
│  └─ doctor               paths | benchmark (semantic latency & node-to-root bottleneck advisor)
│
├─ Runtime Rollout, Product Lifecycle & Services
│  ├─ lifecycle            status | versions | list-versions | import-update | activate-root | activate-node | baseline (status | diff | accept) | backup (create | list | config)
│  ├─ runtime              baseline (status | diff | accept) | desired (show | commit | reset) | update (wizard) | ota-config (show | set | clear) | config-backup (create | list) | config-restore
│  ├─ root-service         install | start | stop | restart | status
│  ├─ node-service         install | start | stop | restart | status
│  ├─ reset-bindu          restart bindu-root service
│  ├─ self-update          import (update bindu-studio binary)
│  └─ launcher-update      import (update launcher binary)
│
├─ System Configuration, Security, PKI & Audits
│  ├─ system-config        show | server | console-access | studio | logging | storage | smtp | system-plugins | plugin-policy | mesh-security | validate | list | get | set | plan | merge | import | export
│  ├─ config-state         show whether pending config changes require restart
│  ├─ access-control       init | show | list | validate | add-user | set-password | delete-user | import | merge | export | secrets (...)
│  ├─ secrets              list | get | set | delete | validate (encrypted integration credentials in accessControlConfig.brs)
│  ├─ tls                  info | export-ca | renew (--self | --node)
│  ├─ license              status | update
│  ├─ security             audit (Go runtime & dependency vulnerability reachability)
│  └─ iso                  audit (automated IEC 62443 / ISO 27001 / 25010 / 42001 compliance audit)
│
└─ CLI Discovery & Shell Integration
   ├─ hall                 hierarchical command/flag help tree (--format json)
   ├─ completion           bash | zsh | fish | powershell
   └─ help                 help about any command
```

**Key rules (Studio)**
- ✅ Operates on complete, schema-validated documents (`validate` / `dry-run` / `plan` before `apply`).
- ✅ Atomic writes and deterministic dependency checks (anti-recursion guard, retention/routing advisor, solution closure).
- ✅ Authoritative source for `config/mesh.json`, `runtime/config/binduConfig.json`, `accessControlConfig.brs`, mTLS PKI, BPR certification, and OTA bundles.
- ❌ No partial edits or silent runtime guessing.

---

## 4) How Mesh Fits (Very Important)

- **Defined & validated in Studio:** stored in `config/mesh.json` (`bindu-studio mesh add | bulk-add | edit | validate | apply`).
- **Packaged & provisioned via Studio:** `bindu-studio mesh node-deploy` or `bindu-studio fleet deploy` / `push-binary`.
- **Observed & operated in Console:** `💠 Mesh Config` displays the live hierarchy, topology diagram, fleet status dashboard, node logs, presence, version inventory, mTLS `ping`, and safe node restarts/refreshes.

```
Define & validate mesh  →  bindu-studio mesh add / edit / validate / apply
Provision & roll out    →  bindu-studio mesh node-deploy  |  bindu-studio fleet deploy
Observe & diagnose live →  Console → 💠 Mesh Config  |  bindu-studio mesh health / ping
Emergency IP recovery   →  bindu-studio mesh rescue-parent
```

---

## 5) One-Line Orientation Map

```
Contracts, schemas, plugins & fleet  →  bindu-studio  →  validate / dry-run  →  apply / deploy
Live state, SQL, maps & monitoring   →  Console       →  observe / simulate  →  operate
```

If you want to:

- **See what the cluster is doing right now** → Console (`🏡 Home`, `📡 Mesh Monitor`, `💠 Mesh Config`, `🔍 Queries`, `📊 Dashboards`)
- **Simulate or inspect semantic pipelines** → Console (`🔀 CEL Reactor`, `🧠 Semantic AI Reactor`, `🌐 REST Reactor`, `🧬 Ontology`) or Studio (`dry-run`, `reactors advise`)
- **Define schemas, certify plugins, seal secrets, or roll out fleets** → Studio (`message-types`, `plugin`, `solution`, `secrets`, `tls`, `fleet`, `lifecycle`, `runtime`)

---

## 6) Why This Separation Exists

Separating **authoritative file/CLI governance (Studio)** from **live runtime visibility & operations (Console)** prevents:

- Configuration drift between disk contracts and running nodes
- Hidden defaults or “blank means off” behavior
- Unvalidated schemas or recursive reactor loops reaching production
- Plaintext credential leaks or untracked topology mutations

And remember the core invariant:

> **AI perceives; math acts.**  
> Models extract and synthesize; deterministic schemas, Horn clauses (`CEL`), and explicit contracts hold all execution authority.

To inspect the live CLI surface of your exact installed binary at any time, run:

```bash
bindu-studio hall
```

---
