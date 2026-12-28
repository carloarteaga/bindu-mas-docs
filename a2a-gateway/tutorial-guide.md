# Tutorial: Deterministic A2A Gateway & Peer Agent Simulator (`bindu-a2a-plugin`) 🤝🛡️

This step-by-step tutorial deploys a complete **Agent2Agent (A2A)** industrial substation gateway on `bindu-root`:

1. External peer agents (or our Go `a2aclient` simulator powered by `--llm mock` or local **Ollama**) discover your root agent via `/.well-known/agent-card.json`.
2. Incoming tasks over **JSON-RPC** (`/a2a`), **HTTP+JSON REST** (`/a2a/v1`), or **SSE Streaming** become `A2ATaskRequest` facts routed into Google CEL reactors (`a2a-breaker-safety-guard`, `a2a-substation-inspection-guard`).
3. Unsafe setpoints are deterministically clamped (`[13.1, 14.5] kV`) or vetoed (`rejected`), incomplete prompts trigger multi-turn `TASK_STATE_INPUT_REQUIRED`, and every outcome writes an immutable `$correlation_id` lineage trail in `v_messages`.

> [!NOTE]
> Read the operator architecture reference in [`system_a2a_bpr_user_guide.md`](../system_a2a_bpr_user_guide.md) first if you have not configured Ed25519 keys or `bindu-root` host ports yet.

---

## 1. Prerequisites
* Go toolchain (`1.25+`) and a running `bindu-root` instance (never `bindu-node`: A2A is root-only).
* Optional for natural-language mode: local **Ollama** (`ollama pull qwen2.5:7b`, listening on `http://127.0.0.1:11434`).
* An Ed25519 keypair for the external A2A caller (generated with `openssl` or `bindu-studio` tools).

### Quick Ed25519 Keypair Generation (Bash / Python one-liner for Local Dev)

```bash
python3 - <<'EOF'
import base64
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

priv = ed25519.Ed25519PrivateKey.generate()
pub = priv.public_key()
priv_raw = priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
pub_raw = pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
# Go ed25519.PrivateKey is 64 bytes: seed || pub
priv64 = base64.urlsafe_b64encode(priv_raw + pub_raw).decode().rstrip("=")
pub32 = base64.urlsafe_b64encode(pub_raw).decode().rstrip("=")
print("EXPORT PRIVATE KEY (--private-key):", priv64)
print("VAULT PUBLIC KEY (A2A_CLIENT_OPS_PUB):", pub32)
EOF
```

---

## 2. Step 1 — Configure Host Infrastructure (`binduConfig.json`)

Host bind/port/TLS/caller settings belong exclusively to `binduConfig.json` via `bindu-studio system-config a2a-gateway`:

```bash
# 1. Store external caller Ed25519 public key in Bindu encrypted vault
go run ./cmd/bindu-studio secrets set A2A_CLIENT_OPS_PUB --value "<VAULT_PUBLIC_KEY>" --yes

# 2. Enable bindu-a2a-plugin on loopback port 8447 with EdDSA JWT auth
go run ./cmd/bindu-studio system-config a2a-gateway set \
  --enabled=true \
  --bind 127.0.0.1 \
  --port 8447 \
  --endpoint-path /a2a \
  --rest-base-path /a2a/v1 \
  --auth-mode eddsa_jwt \
  --yes

# 3. Authorize external caller ID with fail-closed AgentCard & task scopes
go run ./cmd/bindu-studio system-config a2a-gateway clients add \
  --caller-id agent-ops-01 \
  --public-key-secret A2A_CLIENT_OPS_PUB \
  --scopes a2a:card:read,a2a:tasks:send,a2a:tasks:read,a2a:tasks:cancel \
  --rate-limit-per-min 120 \
  --max-concurrent-tasks 8 \
  --yes

# 4. Restart bindu-root once to spawn bindu-a2a-plugin
go run ./cmd/bindu-studio reset-bindu --auth console:StrongPass123 --yes
```

Wait for `MessageState` (`$producer = 'bindu-a2a-plugin'`) to report running status in `/console/a2a-gateway` or via SQL query:

```bash
curl -s -u console:StrongPass123 -X POST http://localhost:8080/api/v1/messages/sql \
  -H 'Content-Type: application/json' \
  -d '{"sql":"SELECT \"$when\", \"$producer\", fields FROM v_messages WHERE \"$type\"='\''MessageState'\'' AND \"$producer\"='\''bindu-a2a-plugin'\'' ORDER BY \"$arriveTime\" DESC LIMIT 3"}'
```

---

## 3. Step 2 — Certify & Deploy Semantic Artifacts

Run the automated rollout script [`deploy_a2a_tutorial.sh`](./deploy_a2a_tutorial.sh). It executes offline validation, **mandatory `dry-run` certification** across every CEL/AI/A2A artifact (`13.8 kV` accepted, `18.5 kV` clamped, `30.0 kV` rejected, missing `target_node` -> `input_required`, thermal escalation, and AI template hydration), and merges all definitions into `bindu-root`:

```bash
./public/console/docs/a2a-gateway/deploy_a2a_tutorial.sh
```

> [!TIP]
> You can also inspect and hot-reload `poc_a2a_gateway.json` visually inside the Bindu Web Console under **🤝 A2A Gateway** (`/console/index.html#a2a-gateway`), including live `👁️ Preview /.well-known/agent-card.json`.

---

## 4. Step 3 — Run the A2A Client Simulator (`mock` and `Ollama`)

### 4.1 Deterministic CI / Mock Mode (JSON-RPC & REST + SSE)

```bash
# Nominal 13.8 kV over JSON-RPC + SSE streaming + $correlation_id SQL verification
./public/console/docs/a2a-gateway/simulate_a2a_client.sh \
  --base-url https://127.0.0.1:8447 \
  --insecure-tls \
  --private-key "<PRIVATE_KEY>" \
  --caller-id agent-ops-01 \
  --transport jsonrpc \
  --stream \
  --llm mock \
  --root-url http://127.0.0.1:8080 \
  --auth console:StrongPass123 \
  --prompt "Set substation-1 breaker to 13.8 kV"

# Over-limit 18.5 kV (clamped to 14.5 kV) over HTTP+JSON REST
./public/console/docs/a2a-gateway/simulate_a2a_client.sh \
  --base-url https://127.0.0.1:8447 \
  --insecure-tls \
  --private-key "<PRIVATE_KEY>" \
  --caller-id agent-ops-01 \
  --transport rest \
  --llm mock \
  --prompt "Set substation-1 breaker to 18.5 kV"

# Unsafe 30.0 kV -> CEL veto (TASK_STATE_REJECTED)
./public/console/docs/a2a-gateway/simulate_a2a_client.sh \
  --base-url https://127.0.0.1:8447 \
  --insecure-tls \
  --private-key "<PRIVATE_KEY>" \
  --caller-id agent-ops-01 \
  --transport jsonrpc \
  --llm mock \
  --prompt "Set substation-1 breaker to 30.0 kV"
```

### 4.2 Interactive REPL with Multi-Turn `TASK_STATE_INPUT_REQUIRED` & `Ollama`

Omit `--prompt` to launch the interactive REPL (works with both `--llm mock` and `--llm ollama --ollama-model qwen2.5:7b`):

```bash
./public/console/docs/a2a-gateway/simulate_a2a_client.sh \
  --base-url https://127.0.0.1:8447 \
  --insecure-tls \
  --private-key "<PRIVATE_KEY>" \
  --caller-id agent-ops-01 \
  --transport jsonrpc \
  --stream \
  --llm ollama \
  --ollama-model qwen2.5:7b
```

Try entering:
* `Propose breaker 14.0 kV missing node` -> Server returns `TASK_STATE_INPUT_REQUIRED` preserving `context_id`; REPL prompts for `target_node` (`substation-1`) and completes the task in turn 2.
* `Inspect substation-1 with high priority` -> Ollama selects `dispatch_substation_inspection`, receives the deterministic CEL `Artifact`, and summarizes the verified result.

---

## 5. Step 4 — External Orchestrator Integration (Google ADK / LangGraph)

External frameworks discover Bindu purely through standard A2A metadata (`/.well-known/agent-card.json` with `Authorization: Bearer <EdDSA_JWT>` having `a2a:card:read`). Because Bindu sets `capabilities.pushNotifications: false` and declares both `JSONRPC` and `HTTP+JSON` in `supportedInterfaces[]`, any compliant A2A v1.0 client (`A2A-Version: 1.0`) automatically negotiates synchronous `message/send`, SSE `message/stream`, `tasks/get`, and `tasks/cancel` without custom adapters.
