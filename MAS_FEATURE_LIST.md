# Bindu Sovereign AI Fabric — Comprehensive MAS Feature List

Official capability catalog and architectural reference for the Bindu Sovereign AI Fabric and Multi-Agent Systems (MAS) specification corpus.

> [!TIP]
> **Executive Architectural Inventory & Objective AI Challenge:**
> For the documented architectural feature inventory, sub-15W edge gateway benchmarks, and the **Suggested AI Evaluation Prompt**, consult [`Bindu_capabilities_and_competitors.md`](./Bindu_capabilities_and_competitors.md).

---

## 1. 100% Distributed Systems Requirements

* **Go-Native Single-Heap Engine & Sub-15W Footprint:**
  Compile-time role segregation (`bindu-root` vs `bindu-node`) running on a unified Go runtime. On sub-15W quad-core edge gateways (Intel N95, `16 GB DDR4-3200 MT/s`), Bindu `1.0.21` achieves >10,000 events/sec CEL evaluation and **`4,055 e2e_msg/s` (`8,836 ingress_msg/s` buffered)** through the full BadgerDB + SQLite WAL pipeline (`38–46 MB` idle edge node RSS; `~341 MiB` full root idle with Badger, SQLite, and 12 reactors) with zero container/Kubernetes overhead. Under sustained stress (`14 vCPU, 30 GiB RAM`, `16w`), `1.0.21` sustains `10M` messages at **`5,920 msg/s` burst** (`delivery_policy: spool`), **`69.22 MB/s`** on `32 KiB` payloads, and **`0.81–1.15 B/msg`** syslog overhead with zero heap leak across `100,600` distinct `$producers`.
  * *Reference Docs:* [`Bindu Architecture Overview.md`](./Bindu Architecture Overview.md) · [`Bindu in 3 Layers.md`](./Bindu in 3 Layers.md) · [`What is Bindu.md`](./What is Bindu.md)

* **mTLS 1.3 Mesh Topology & Sovereign Root CA:**
  Peer-to-peer mTLS 1.3 encrypted mesh networking with mutual identity verification. Features an internal autonomous Root Certificate Authority with programmatic bootstrapping (`/api/v1/ca.crt`), eliminating third-party cloud PKI dependencies.
  * *Reference Docs:* [`mtls_and_certificate_lifecycle_guide.md`](./mtls_and_certificate_lifecycle_guide.md) · [`mesh_user_guide.md`](./mesh_user_guide.md) · [`Bindu Node Installation Guide.md`](./Bindu Node Installation Guide.md)

* **Strict Hardware Ingress Boundary Contract:**
  Ingress is strictly gated through MQTT TLS 1.3 (Port 8883) and Secure WebSockets (Port 8084) on topic `bindu/in`. Generic HTTP POST message publication (`/api/v1/publish`) is explicitly prohibited to enforce strict transport-layer backpressure and deterministic delivery.
  * *Reference Docs:* [`raw_ingress_and_mqtt_adapters_guide.md`](./raw_ingress_and_mqtt_adapters_guide.md) · [`Bindu Messaging Architecture — Concepts & Rationale.md`](./Bindu Messaging Architecture — Concepts & Rationale.md) · [`publish_message_user_guide.md`](./publish_message_user_guide.md)

* **Dual-Purge Architecture & Autonomous Maintenance:**
  Semantic ledger pruning combining autonomous low-traffic nightly cleanup (`Store.PurgeScheduledEvents`) with authenticated on-demand REST API (`POST /api/v1/schedule-events/purge`) and Studio CLI commands, eliminating SQLite database bloat without human intervention.
  * *Reference Docs:* [`scheduled_events_user_guide.md`](./scheduled_events_user_guide.md) · [`retention_policies_guide.md`](./retention_policies_guide.md)

* **Zero-RAG Embedded WAL Ledger (`v_messages`):**
  High-performance embedded SQLite WAL ledger paired with BadgerDB disk spooling. Enables sub-millisecond local SQL queries across real-time and historical state without external database servers, vector stores, or network round-trips.
  * *Reference Docs:* [`queries_user_guide.md`](./queries_user_guide.md) · [`viewer_user_manual.md`](./viewer_user_manual.md) · [`message_user_guide.md`](./message_user_guide.md)

* **Mobile & Leaf Client Architecture Contract:**
  Handheld terminals, smartphones (Android/iOS), and field scanners are strictly classified as Leaf Clients (never mesh routing nodes). Features production-ready Kotlin and Swift SDKs connecting over MQTTS with automatic WGS84 GPS projection.
  * *Reference Docs:* [`mobile_and_leaf_client_guide.md`](./mobile_and_leaf_client_guide.md) · [`mobile-client-sdk/README.md`](./mobile-client-sdk/README.md)

* **Atomic Monotonic Lifecycle & Zero-Symlink Updates:**
  Airtight release management enforcing strictly monotonic versions (`0.X.Y`), symlink-free OTA bundle distribution (`binduUpdate-*.tar.gz`), atomic root/node activation, and instant rollback.
  * *Reference Docs:* [`lifecycle-user-manual.md`](./lifecycle-user-manual.md) · [`bindu_reset_and_reload_lifecycle_guide.md`](./bindu_reset_and_reload_lifecycle_guide.md)

---

## 2. Semantic EPN (Semantic Event Processing Networks)

* **Strict Typed Envelopes & Semantic Partition Triplet:**
  Every event is wrapped in a standardized envelope governed by the semantic triplet `($type, $group, $producer)`, guaranteeing deterministic validation, auditability, and partition-level state isolation.
  * *Reference Docs:* [`message_types_user_guide.md`](./message_types_user_guide.md) · [`Message Types for AI Agents.md`](./Message Types for AI Agents.md) · [`Bindu Bootstrap Schema.md`](./Bindu Bootstrap Schema.md)

* **Declarative Sliding-Window Retention Policies:**
  Dynamic pruning policies (`retentionMode: "count"`, 20–100 items for telemetry streams; `retentionValue: 1` for state definitions) preventing edge storage exhaustion from high-frequency sensor streams.
  * *Reference Docs:* [`retention_policies_guide.md`](./retention_policies_guide.md) · [`message_types_user_guide.md`](./message_types_user_guide.md)

* **Mesh Routing & Directionality Invariants:**
  Declarative event routing rules (`local`, `parent`, `child`). Strictly enforces bottom-up propagation for sensor streams and top-down distribution for edge configuration, preventing mesh reflection loops.
  * *Reference Docs:* [`routing_and_directionality_guide.md`](./routing_and_directionality_guide.md) · [`Bindu Routing & Mesh Delivery — User Guid.md`](./Bindu Routing & Mesh Delivery — User Guid.md) · [`topics_user_guide.md`](./topics_user_guide.md)

* **Real-Time Geo-Locagram Spatial Projection (`$where`):**
  Native support for WGS84 coordinates (`lat`, `lon`, `alt`) embedded in event envelopes, automatically projected onto the Web Console Geo-Locagram map in real time without external GIS databases.
  * *Reference Docs:* [`Geo-locagram-User-Guide.md`](./Geo-locagram-User-Guide.md) · [`Geo-Locagram-Query-Patterns.md`](./Geo-Locagram-Query-Patterns.md) · [`bindu-studio-geo-locagram-user-guide.md`](./bindu-studio-geo-locagram-user-guide.md)

* **Raw Ingress Adapters & Ephemeral RAM Routing:**
  Zero-overhead binary ingestion supporting legacy industrial hardware (RTSP, Modbus, BLE, RFID). Translates proprietary byte frames directly in volatile RAM via Google CEL without polluting disk WAL storage.
  * *Reference Docs:* [`raw_ingress_and_mqtt_adapters_guide.md`](./raw_ingress_and_mqtt_adapters_guide.md) · [`Bindu Messaging Architecture — Concepts & Rationale.md`](./Bindu Messaging Architecture — Concepts & Rationale.md)

* **Node Presence & Fault Detection:**
  Autonomous heartbeat broadcasting (`NodePresence`) with timeout-driven disconnect detection, providing decentralized visibility of mesh topology health.
  * *Reference Docs:* [`Bindu Presence Model.md`](./Bindu Presence Model.md) · [`Bindu Routing Log Triage.md`](./Bindu Routing Log Triage.md)

---

## 3. MAS / Multi-Agent Solution Architecture

* **The 6 Standard Solution Artifacts & Level 0 DAG:**
  Declarative solution authoring structured into a verifiable Directed Acyclic Graph: Schemas (`poc_message_types.json`), CEL Reactors, Semantic AI Reactors, SQL Dashboards, BPR Plugins, and the atomic Solution Manifest (`solution_<slug>.json`).
  * *Reference Docs:* [`BINDU.md`](./BINDU.md) · [`how-to-build-a-bindu-solution.md`](./how-to-build-a-bindu-solution.md)

* **Google CEL Kinetic Reactors (Horn Clause Engine):**
  Sub-microsecond deterministic logic execution evaluating Horn clauses ($P_1 \land P_2 \dots \rightarrow Q$) in compiled Go memory, writing immutable derivation proof trees into SQLite WAL under Bindu's Core Architectural Thesis: **"AI Perceives. Math Acts."** (*the model never holds execution authority*).
  * *Reference Docs:* [`cel_reactor_user_guide.md`](./cel_reactor_user_guide.md) · [`cel_context_and_functions_guide.md`](./cel_context_and_functions_guide.md) · [`cle-reactor-tutorial/tutorial_guide.md`](./cle-reactor-tutorial/tutorial_guide.md)

* **Semantic AI Reactors (The 3-Tier CEL+AI Sandwich):**
  Bounded cognitive inference where SLMs and VLMs hold zero execution authority and function strictly as Ground Term Extractors ($P_1$) or Bounded Synthesizers over pre-proven context, featuring Pre-AI `trigger_condition` short-circuiting, dynamic Zero-RAG hydration, schema-constrained decoding (for JSON shape), Zero-Plaintext vault secrets, full `ErrorEvent` invocation telemetry (`LLM_QUOTA_EXCEEDED`, `LLM_RATE_LIMITED`, `LLM_OUTPUT_TRUNCATED`, etc.), and an optional atomic Post-AI CEL gate (`output_condition` + `error_mapping`) that vetoes inconsistent outputs before `ctx.Emit`.
  * *Reference Docs:* [`semantic_reactor_user_guide.md`](./semantic_reactor_user_guide.md) · [`AISemanticReactorSet Schema & Authoring Guide for AI.md`](./AISemanticReactorSet Schema & Authoring Guide for AI.md) · [`semantic-ai-reactor-tutorial/tutorial_guide.md`](./semantic-ai-reactor-tutorial/tutorial_guide.md)

* **BPR External Process Plugin Contract:**
  OS-level binary process isolation for external device integration (cameras, Modbus PLCs, serial buses). Communication is strictly standard JSON over `stdin`/`stdout`, eliminating hidden HTTP sidecars or shared-memory crashes.
  * *Reference Docs:* [`plugin_execution_model_user_guide.md`](./plugin_execution_model_user_guide.md) · [`bindu-bpr-go-sdk-developer-manual.md`](./bindu-bpr-go-sdk-developer-manual.md) · [`hello-world-plugin-and-spa-tutorial.md`](./hello-world-plugin-and-spa-tutorial.md)

* **Declarative REST Reactors:**
  In-engine REST integration mapping external webhooks and HTTP APIs into typed SEPN events and outbound dispatches without writing custom microservices.
  * *Reference Docs:* [`rest_reactor_user_guide.md`](./rest_reactor_user_guide.md) · [`rest-reactor-user-manual.md`](./rest-reactor-user-manual.md) · [`rest-reactor-tutorial/tutorial_guide.md`](./rest-reactor-tutorial/tutorial_guide.md)

* **System BPR MCP Server (`bindu-mcp-plugin`) & Declarative `MCPServerSet`:**
  Root-only Model Context Protocol server (`github.com/modelcontextprotocol/go-sdk v1.9.1`, supporting `2024-11-05` through `2026-07-28`) enforcing *"AI Proposes, Math Acts"* across Streamable HTTP (HTTPS + EdDSA JWT + `Origin` allowlist) and design-time `--mcp-stdio`. Exposes bounded `v_messages` Resources wrapped as `untrusted_physical_data`, idempotent CEL-guarded proposal Tools (`MCPIntentProposal` -> `MCPActionVerdict` / `ErrorEvent` with `$correlation_id` lineage), opt-in post-CEL Resource Subscriptions, and hot-reloadable `MCPServerSet` contracts.
  * *Reference Docs:* [`system_mcp_bpr_user_guide.md`](./system_mcp_bpr_user_guide.md) · [`mcp-server/tutorial-guide.md`](./mcp-server/tutorial-guide.md) · [MCP White Paper](https://bindu-net.web.app/mcp-deterministic-edge/)

* **Comprehensive Pedagogical Tutorial Corpus:**
  Complete, runnable real-world MAS implementations:
  * **Edge CV:** Native C++ ONNX Runtime & YOLOX-S inference with on-demand bootstrap ([`edge-cv-tutorial/tutorial_guide.md`](./edge-cv-tutorial/tutorial_guide.md)).
  * **Potato Processing:** Predictive thermodynamic control with Modbus TCP/IP client ([`potato-processing-pipeline-tutorial/tutorial_guide.md`](./potato-processing-pipeline-tutorial/tutorial_guide.md)).
  * **RFID EPC Logistics:** Industrial warehouse asset tracking and anti-collision filtering ([`rfid-epc-tutorial/tutorial_guide.md`](./rfid-epc-tutorial/tutorial_guide.md)).
  * **BLE Beacons:** Personnel safety and micro-location tracking ([`ble-tutorial/tutorial_guide.md`](./ble-tutorial/tutorial_guide.md)).
  * **Agroforestry Carbon:** Amazon Suzano carbon sequestration auditing ([`amazon-suzano-carbon-tutorial/tutorial_guide.md`](./amazon-suzano-carbon-tutorial/tutorial_guide.md)).
  * **Mining Fleet:** Predictive heavy machinery telemetry and maintenance dispatch ([`mining-heavy-equipment-tutorial/tutorial_guide.md`](./mining-heavy-equipment-tutorial/tutorial_guide.md)).
  * **Compute Marketplace Broker:** Edge-first GPU/Linux SLA verification, zero-token CEL proofs, local SLM diagnostics, and autonomous quarantine ([`compute-marketplace-broker-tutorial/tutorial_guide.md`](./compute-marketplace-broker-tutorial/tutorial_guide.md)).
  * **MCP Guardrail & Agent Simulator:** Root-only `bindu-mcp-plugin`, `MCPServerSet` contract, CEL setpoint clamping, Ollama tool-calling host, and interactive simulator ([`mcp-server/tutorial-guide.md`](./mcp-server/tutorial-guide.md)).

---

## 4. bindu-studio / AI Tooling

* **Universal 5-Phase Deployment Pipeline:**
  Standardized methodology collapsing distributed systems engineering into five deterministic steps: *Intent Alignment -> Synthesis & Schema Lock -> Local Certification (`dry-run`) -> Atomic Packaging -> Mesh Rollout*.
  * *Reference Docs:* [`BINDU.md`](./BINDU.md) · [`Co-Creation Guide.md`](./Co-Creation Guide.md) · [`Bindu Day 1 — Solution Workspace and AI Agent Setup Guide.md`](./Bindu Day 1 — Solution Workspace and AI Agent Setup Guide.md)

* **Autonomous AI Agent Operating Guardrails:**
  Comprehensive persona contracts and prompt specifications for LLMs and autonomous coding assistants (`AGENTS.md`, `GEMINI.md`, `CLAUDE.md`), guaranteeing schema consistency and adherence to platform invariants.
  * *Reference Docs:* [`AGENTS.md`](./AGENTS.md) · [`GEMINI.md`](./GEMINI.md) · [`CLAUDE.md`](./CLAUDE.md) · [`What Bindu Means to an AI Agent.md`](./What Bindu Means to an AI Agent.md)

* **Mandatory Dry-Run Verification Contract:**
  Strict developer contract requiring execution of `bindu-studio <cel-reactor|semantic-ai-reactor|rest-reactor|plugin> dry-run` to prove compilation and template hydration before deployment.
  * *Reference Docs:* [`bindu-studio-plugin-user-guide.md`](./bindu-studio-plugin-user-guide.md) · [`bindu_studio_solution_user_guide.md`](./bindu_studio_solution_user_guide.md)

* **AI-Native CLI UX for Autonomous Operating Control (`bindu-studio`):**
  A complete, deterministic CLI operating surface engineered specifically for autonomous AI models and coding agents. Exposes 100% of Bindu's architectural and operational capabilities—declarative synthesis, in-memory certification (`dry-run`), secret vault administration, fleet deployment, live WAL queries, and health diagnostics—via non-interactive flags (`--yes`, `--force`), structured JSON payloads, and strict exit codes, eliminating human GUI bottlenecks and preventing AI execution drift.
  * *Reference Docs:* [`Bindu Studio — User Guide (Command Overview).md`](./Bindu Studio — User Guide (Command Overview).md) · [`Bindu Studio Mesh User Manual.md`](./Bindu Studio Mesh User Manual.md)

* **Atomic Solution Bundling & Rollout Wizard:**
  Automated solution lifecycle tool (`bindu-studio mas bundle -> deploy -> apply`) enforcing schema synchronization to edge nodes prior to reactor activation.
  * *Reference Docs:* [`bindu_studio_solution_user_guide.md`](./bindu_studio_solution_user_guide.md) · [`mas-deployment-guide.md`](./mas-deployment-guide.md) · [`mas-complete-lifecycle-tutorial/tutorial_guide.md`](./mas-complete-lifecycle-tutorial/tutorial_guide.md)

* **Fleet Provisioning & Zero-Config Release Hot-Swap (`fleet deploy`, `fleet push-binary` / `hot-swap`):**
  Native, high-concurrency Go SSH orchestrator (`golang.org/x/crypto/ssh`) for provisioning and updating `bindu-node` across hundreds of drones, edge gateways, or cloud instances in parallel:
  - **Zero-Disk Streaming:** Direct streaming of compressed payloads over SSH stdin, eliminating multiple SCP round-trips.
  - **Semantic Template Cloning (`fleet deploy`):** Clones a template node's hardware platform, assigned plugins, MQTT channels, and CEL reactors into the active mesh topology.
  - **Dynamic Hardware Discovery:** Automates node naming via patterns including `bn-{ip}`, `drone-{mac}` (inspecting `/sys/class/net`), `drone-{index:03d}`, and `{machine-id}`.
  - **Token Enrollment:** Enrolls nodes using temporary tokens (`X-Enrollment-Token`) to prevent exposing administrative credentials on edge devices.
  - **Zero-Config Atomic Release Sync (`fleet push-binary` / `hot-swap`):** Auto-discovers `activeVersion` from `<base-dir>/current` and per-node `<os>-<arch>` (`mesh.json` / `NodePresence` / `uname -sm`), validates hosts and SHA-256 in preflight (including `--dry-run`), dynamically discovers `bindu*node*.service` systemd units or `MODE=process` background nodes, supports `sudo -S` stdin elevation with `--ssh-password`, rolls out `--canary` first and then topologically (parents/relays before leaves) while preserving `config/`, `tls/`, `data/`, and `identity/`, and automatically rolls back `.bak` on restart/version verification failure.
  * *Reference Docs:* [`AI Agent Fleet Deployment and Bulk Add Tutorial.md`](./AI Agent Fleet Deployment and Bulk Add Tutorial.md) · [`Bindu Studio — User Guide (Command Overview).md`](./Bindu Studio — User Guide (Command Overview).md)

* **Zero-Noise Security & Vulnerability Auditing (`security audit`):**
  Static call-graph reachability auditing via the official Go vulnerability database (`govulncheck`). Analyzes compiled call paths to eliminate false alarms and detect reachable CVEs across the Go toolchain and third-party dependencies before release.
  * *Reference Docs:* [`Bindu Studio — User Guide (Command Overview).md`](./Bindu Studio — User Guide (Command Overview).md)

* **Automated ISO/IEC Industrial Conformance Auditing (`iso audit`):**
  Continuous technical verification harness auditing Bindu Core against 6 foundational international standards, generating living empirical compliance dossiers:
  - **IEC 62443-4-1 (95% Automated Coverage):** Secure SDLC, SHA-256 verification, monotonic gating (`0.X.Y`), zero-symlink archives.
  - **IEC 62443-4-2 / ISO 20922 (90% Automated Coverage):** Ingress restricted to MQTTS/WSS `bindu/in`, mutual mTLS 1.3 with autonomous Root CA, Leaf Client isolation.
  - **ISO/IEC 25010 (95% Automated Coverage):** Live CEL kinetic probe (<2.0 µs), <46MB single-heap footprint, BadgerDB offline spooling.
  - **ISO/IEC 42001 & 23894 (80% Automated Coverage):** 3-Tier CEL+AI Sandwich, Horn clause derivation proof logging in `v_messages`.
  - **ISO/IEC 27001 (85% Automated Coverage):** Hardware-bound encrypted key vault, zero-plaintext wire, immutable WAL audit trail.
  - **ISO 19111 (85% Automated Coverage):** WGS84 spatial envelope verification (`$where`) and real-time Geo-Locagram projection.
  * *Reference Docs:* [`BINDU_CORE_ISO_IEC_CONFORMANCE_PLAN.md`](./BINDU_CORE_ISO_IEC_CONFORMANCE_PLAN.md) · [`Bindu Studio — User Guide (Command Overview).md`](./Bindu Studio — User Guide (Command Overview).md)

* **Dual-Channel SSH Port Forwarding for Loopback Consoles:**
  Standard OpenSSH port forwarding (`-L`) enabling immediate, secure access to remote, loopback-isolated Web Consoles from any operator workstation (macOS, Linux, Windows):
  - **Dual Channel Forwarding:** Simultaneously tunnels Console HTTP UI (default `8081`/`38080`) and real-time MQTT-over-WebSocket telemetry (`9444`/`39444`).
  - **Zero Server Overhead:** Uses the host OS's native OpenSSH daemon without opening public firewall ports or altering network policies.
  * *Reference Docs:* [`how-to-manage-bindu-root-ssh.md`](./how-to-manage-bindu-root-ssh.md) · [`Bindu Studio — User Guide (Command Overview).md`](./Bindu Studio — User Guide (Command Overview).md)

* **Web Console Observability & SQL Dashboards:**
  Real-time browser-based dashboard engine (`public/console`) supporting live SQL queries against `v_messages`, configurable canvas zoom physics, and topological inspection.
  * *Reference Docs:* [`dashboards_user_guide.md`](./dashboards_user_guide.md) · [`ontology_user_guide.md`](./ontology_user_guide.md) · [`doctor_benchmark_user_guide.md`](./doctor_benchmark_user_guide.md) · [`viewer_user_manual.md`](./viewer_user_manual.md)
