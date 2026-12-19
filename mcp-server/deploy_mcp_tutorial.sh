#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../../.." && pwd)"
cd "$REPO_ROOT"

AUTH="${BINDU_STUDIO_AUTH:-console:StrongPass123}"
BASE_DIR="${BINDU_BASE_DIR:-$REPO_ROOT}"

echo "=== [1/4] Offline Validation (Law of Artifact Compilation) ==="
go run ./cmd/bindu-studio message-types validate --base-dir "$BASE_DIR" --config "$SCRIPT_DIR/poc_message_types.json"
go run ./cmd/bindu-studio cel-reactor validate --base-dir "$BASE_DIR" --file "$SCRIPT_DIR/poc_cel_reactor_config.json" --message-types "$SCRIPT_DIR/poc_message_types.json"
go run ./cmd/bindu-studio mcp-server validate --base-dir "$BASE_DIR" --file "$SCRIPT_DIR/poc_mcp_server.json"
go run ./cmd/bindu-studio solution validate --base-dir "$BASE_DIR" --file "$SCRIPT_DIR/solution_mcp_guardrail.json"

echo "=== [2/4] Mandatory Dry-Run Certification (CEL Guardrail & MCPServerSet) ==="
go run ./cmd/bindu-studio mcp-server dry-run --base-dir "$BASE_DIR" --file "$SCRIPT_DIR/poc_mcp_server.json"
for kv in 13.8 18.5 30.0; do
  echo "--- Testing proposed target_kv=${kv} ---"
  go run ./cmd/bindu-studio cel-reactor dry-run \
    --base-dir "$BASE_DIR" \
    --file "$SCRIPT_DIR/poc_cel_reactor_config.json" \
    --message-types "$SCRIPT_DIR/poc_message_types.json" \
    --payload '{"$type":"MCPIntentProposal","tool_name":"propose_breaker_setpoint","caller_id":"sim-agent","target_node":"substation-1","target_action":"propose_breaker_setpoint","proposed_fields":{"target_kv":'"${kv}"'}}'
done

echo "=== [3/4] Merge MessageTypes, CEL Reactors, MCPServerSet, Dashboard & Register MAS Solution ==="
go run ./cmd/bindu-studio message-types merge --in-path "$SCRIPT_DIR/poc_message_types.json" --base-dir "$BASE_DIR" --all --yes --auth "$AUTH"
go run ./cmd/bindu-studio cel-reactor merge --file "$SCRIPT_DIR/poc_cel_reactor_config.json" --base-dir "$BASE_DIR" --all --yes --auth "$AUTH"
go run ./cmd/bindu-studio mcp-server merge --file "$SCRIPT_DIR/poc_mcp_server.json" --base-dir "$BASE_DIR" --yes --auth "$AUTH"
go run ./cmd/bindu-studio dashboard merge --file "$SCRIPT_DIR/poc_dashboards.json" --base-dir "$BASE_DIR" --yes --auth "$AUTH"
go run ./cmd/bindu-studio solution register --file "$SCRIPT_DIR/solution_mcp_guardrail.json" --base-dir "$BASE_DIR" --yes --force --auth "$AUTH"

echo "=== [4/4] MCP Server Tutorial Artifacts Deployed ==="
echo "Next: enable host bind/port/TLS/clients via 'bindu-studio system-config mcp-server set ...', inspect '/console/mcp-server', and run simulate_mcp_agent.sh"
