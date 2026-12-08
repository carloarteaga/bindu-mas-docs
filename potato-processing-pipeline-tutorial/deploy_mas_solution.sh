#!/usr/bin/env bash
# Universal Deployment Script for Potato Processing Pipeline MAS Solution
# Edge Vision (llava-phi3:latest on bindu-minis) + Root CEL Kinetics & Modbus PLC Control
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../../.." && pwd)"

AUTH_CLI=""
ROOT_URL_CLI=""
USER_CLI=""
PASS_CLI=""
BASE_DIR_CLI=""
AUTO_CONFIRM=false

while [[ "$#" -gt 0 ]]; do
  case "$1" in
    -h|--help|help)
      echo "Usage: $0 [options]"
      echo ""
      echo "Deploys the Potato Processing Thermodynamic Pipeline MAS solution"
      echo "(Semantic AI on bindu-minis, CEL Kinetics + Modbus BPR Plugin on root)."
      echo ""
      echo "Options:"
      echo "  --base-dir <dir>       Bindu base directory (default: auto-detected ./.e2e-root/current or repo root)"
      echo "  --root-url <url>       Bindu Root API endpoint (default: http://127.0.0.1:8080)"
      echo "  --auth <user:pass>     Basic auth credentials (default: console:StrongPass123)"
      echo "  --user <user>          Basic auth username"
      echo "  --pass <pass>          Basic auth password"
      echo "  -y, --yes              Confirm execution without interactive prompting"
      echo "  -h, --help             Show this help message"
      exit 0
      ;;
    --base-dir) BASE_DIR_CLI="$2"; shift 2 ;;
    --root-url) ROOT_URL_CLI="$2"; shift 2 ;;
    --auth) AUTH_CLI="$2"; shift 2 ;;
    --user) USER_CLI="$2"; shift 2 ;;
    --pass) PASS_CLI="$2"; shift 2 ;;
    -y|--yes) AUTO_CONFIRM=true; shift ;;
    *)
      echo "Unknown argument: $1"
      echo "Use --help for usage information."
      exit 1
      ;;
  esac
done

# Resolve Base Dir
BASE_DIR="${BASE_DIR_CLI:-${BASE_DIR:-}}"
if [ -z "${BASE_DIR}" ]; then
  if [ -d "${REPO_ROOT}/.e2e-root/current" ]; then
    BASE_DIR="${REPO_ROOT}/.e2e-root/current"
  else
    BASE_DIR="${REPO_ROOT}"
  fi
fi

BASE_DIR_FLAG=()
if [ -n "${BASE_DIR}" ]; then
  BASE_DIR_FLAG=("--base-dir" "${BASE_DIR}")
fi

run_studio() {
  if [ -x "${BASE_DIR}/bin/bindu-studio" ]; then
    "${BASE_DIR}/bin/bindu-studio" "$@"
  else
    go run ./cmd/bindu-studio "$@"
  fi
}

REPORT_FILE=""
if [ -n "${BASE_DIR}" ]; then
  RUN_PARENT="$(readlink -f "${BASE_DIR}" | sed 's#/root$##')"
  if [ -f "${RUN_PARENT}/report.txt" ]; then
    REPORT_FILE="${RUN_PARENT}/report.txt"
  fi
fi

report_value() {
  local file="$1"
  local key="$2"
  if [[ -n "$file" && -f "$file" ]]; then
    awk -F= -v key="${key}" '$1 == key { sub(/^[^=]*=/, "", $0); value=$0 } END { print value }' "${file}"
  fi
}

# Resolve Auth
AUTH="${AUTH_CLI:-${AUTH:-}}"
if [ -z "${AUTH}" ]; then
  if [ -n "${USER_CLI}" ] && [ -n "${PASS_CLI}" ]; then
    AUTH="${USER_CLI}:${PASS_CLI}"
  elif [ -n "${REPORT_FILE}" ]; then
    REP_USER="$(report_value "${REPORT_FILE}" "console_user")"
    REP_PASS="$(report_value "${REPORT_FILE}" "console_password")"
    if [ -n "${REP_USER}" ] && [ -n "${REP_PASS}" ]; then
      AUTH="${REP_USER}:${REP_PASS}"
    else
      REP_LOGIN="$(report_value "${REPORT_FILE}" "root_console_login")"
      if [ -n "${REP_LOGIN}" ]; then
        AUTH="${REP_LOGIN}"
      fi
    fi
  fi
fi
if [ -z "${AUTH}" ]; then
  AUTH="console:StrongPass123"
fi

# Resolve Root URL
ROOT_URL="${ROOT_URL_CLI:-${ROOT_URL:-}}"
if [ -z "${ROOT_URL}" ] && [ -n "${REPORT_FILE}" ]; then
  REP_CONSOLE_URL="$(report_value "${REPORT_FILE}" "root_console_url")"
  if [ -n "${REP_CONSOLE_URL}" ]; then
    ROOT_URL="${REP_CONSOLE_URL}"
  fi
fi
if [ -z "${ROOT_URL}" ]; then
  ROOT_URL="http://127.0.0.1:8080"
fi

echo "================================================================="
echo "🥔 BINDU MAS DEPLOYMENT: POTATO PROCESSING THERMODYNAMIC PIPELINE"
echo "   (Semantic AI on bindu-minis | CEL Kinetics & Modbus BPR on root)"
echo "================================================================="
echo "Target BaseDir: ${BASE_DIR}"
echo "Target RootURL: ${ROOT_URL}"
echo "Auth Principal: ${AUTH%%:*}:******"
echo "-----------------------------------------------------------------"

cd "$REPO_ROOT"

# Step 0: Mandatory Offline Preflight Validation Gate & Vault Provisioning
echo "🔍 Step 0: Running Mandatory Preflight Validation Gate & Vault Check..."

# 0a. Integration Secrets Preflight & Provisioning (accessControlConfig.brs on root)
if ! run_studio access-control secrets get POTATO_VISION_API_KEY "${BASE_DIR_FLAG[@]}" >/dev/null 2>&1; then
    echo "  • Provisioning default POTATO_VISION_API_KEY into root vault..."
    run_studio access-control secrets set POTATO_VISION_API_KEY --value "ollama-local" --yes "${BASE_DIR_FLAG[@]}"
fi

if ! run_studio access-control secrets get minio_media_secret "${BASE_DIR_FLAG[@]}" >/dev/null 2>&1; then
    echo "  • Provisioning default minio_media_secret into root vault..."
    run_studio access-control secrets set minio_media_secret --value "bindu-media-123" --yes "${BASE_DIR_FLAG[@]}"
fi

run_studio access-control secrets validate "${BASE_DIR_FLAG[@]}"

# 0b. Deterministic Retention & Routing Advisor (Offline)
echo "  • Auditing MessageTypes retention & routing against reactors and dashboards..."
run_studio message-types advise \
    --file "$SCRIPT_DIR/potato_message_types.json" \
    --reactors-file "$SCRIPT_DIR/poc_cel_reactor_config.json" \
    --reactors-file "$SCRIPT_DIR/poc_semantic_reactor_config.json" \
    --reactors-file "$SCRIPT_DIR/poc_dashboards.json" \
    --reactors-file "$SCRIPT_DIR/potato_mas_solution.json" \
    --reactors-file "$SCRIPT_DIR/bindu-modbus-plugin/plugin.json" \
    "${BASE_DIR_FLAG[@]}"

# 0c. Plugin Static & Build Certification Dry-Run
echo "  • Certifying bindu-modbus-plugin (dry-run)..."
run_studio plugin certify \
    --source "$SCRIPT_DIR/bindu-modbus-plugin" \
    --config "$SCRIPT_DIR/potato_message_types.json" \
    --dry-run \
    "${BASE_DIR_FLAG[@]}"

# 0d. Offline Reactor, Kinetics Dry-Run & Dashboard Validation
echo "  • Validating & dry-running CEL reactors..."
run_studio cel-reactor validate \
    --file "$SCRIPT_DIR/poc_cel_reactor_config.json" \
    --message-types "$SCRIPT_DIR/potato_message_types.json" \
    "${BASE_DIR_FLAG[@]}"
run_studio cel-reactor dry-run \
    --file "$SCRIPT_DIR/poc_cel_reactor_config.json" \
    --message-types "$SCRIPT_DIR/potato_message_types.json" \
    --reactor-id potato-quarantine-scheduler \
    --payload '{"lot_id":"lot-potato-cold-001","reducing_sugar_index_crs":0.41}' \
    "${BASE_DIR_FLAG[@]}"
run_studio cel-reactor dry-run \
    --file "$SCRIPT_DIR/poc_cel_reactor_config.json" \
    --message-types "$SCRIPT_DIR/potato_message_types.json" \
    --reactor-id potato-plc-readback-verifier \
    --payload '{"command_id":"cmd-preflight-1","target_device":"fryer_controller","register_address":200,"written_value":1785,"status":"SUCCESS","timestamp":"2026-10-04T12:00:01Z"}' \
    "${BASE_DIR_FLAG[@]}"

echo "  • Validating Semantic AI reactor (bindu-minis)..."
run_studio semantic-ai-reactor validate \
    --file "$SCRIPT_DIR/poc_semantic_reactor_config.json" \
    --config "$SCRIPT_DIR/potato_message_types.json" \
    "${BASE_DIR_FLAG[@]}"

echo "  • Validating & dry-running Dashboard definitions..."
run_studio dashboard validate \
    --file "$SCRIPT_DIR/poc_dashboards.json" \
    --message-types "$SCRIPT_DIR/potato_message_types.json" \
    "${BASE_DIR_FLAG[@]}"
run_studio dashboard dry-run \
    --file "$SCRIPT_DIR/poc_dashboards.json" \
    --message-types "$SCRIPT_DIR/potato_message_types.json" \
    --strict \
    "${BASE_DIR_FLAG[@]}"

echo "  └── ✅ Preflight Validation Gate Passed!"

# Phase 1: Register Ontology & Message Types (Level 0 - Schemas First)
echo "📜 Phase 1: Merging potato processing application message schemas into Root..."
run_studio message-types merge \
    --in-path "$SCRIPT_DIR/potato_message_types.json" \
    --all \
    --yes \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

# Phase 2: Binary Certification & Native Packaging (Level 1)
echo "📦 Phase 2: Certifying and packaging bindu-modbus-plugin..."
run_studio plugin certify \
    --source "$SCRIPT_DIR/bindu-modbus-plugin" \
    --config "$SCRIPT_DIR/potato_message_types.json" \
    --out "$SCRIPT_DIR/bindu-modbus-plugin.tar.gz" \
    --target linux/amd64 \
    "${BASE_DIR_FLAG[@]}"

# Phase 3: Declarative Application & Solution Deployment (Level 3)
echo "🚀 Phase 3: Staging plugin, merging reactors/dashboards & applying solution..."
echo "  • Staging BPR Plugin on root..."
run_studio plugin apply \
    --bundle "$SCRIPT_DIR/bindu-modbus-plugin.tar.gz" \
    --target root \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

# Remove stale root placement if migrating potato-llava-optical-analyzer from root -> bindu-minis
echo "  • Ensuring stale potato-llava-optical-analyzer is removed from root..."
run_studio semantic-ai-reactor delete \
    --node root \
    --reactor potato-llava-optical-analyzer \
    --yes \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}" || true

echo "  • Merging Semantic AI (bindu-minis), CEL Kinetics (root) & Dashboards..."
run_studio semantic-ai-reactor merge \
    --file "$SCRIPT_DIR/poc_semantic_reactor_config.json" \
    --yes \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

run_studio cel-reactor merge \
    --file "$SCRIPT_DIR/poc_cel_reactor_config.json" \
    --yes \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

run_studio dashboard merge \
    --file "$SCRIPT_DIR/poc_dashboards.json" \
    --yes \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

echo "  • Registering solution manifest, exporting & validating bundle..."
run_studio solution register "$SCRIPT_DIR/potato_mas_solution.json" \
    --yes \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

mkdir -p "$SCRIPT_DIR/bundles"
run_studio solution export \
    --file "$SCRIPT_DIR/potato_mas_solution.json" \
    --out "$SCRIPT_DIR/bundles/potato_mas_solution.bundle.json" \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

run_studio solution validate \
    --file "$SCRIPT_DIR/bundles/potato_mas_solution.bundle.json" \
    --strict \
    "${BASE_DIR_FLAG[@]}"

echo "  • Applying solution bundle to cluster..."
run_studio solution apply \
    --file "$SCRIPT_DIR/bundles/potato_mas_solution.bundle.json" \
    --yes \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

# Phase 4: The Universal Runtime OTA Triptych (Level 4 - Mandatory for Physical OS Delivery)
echo "⚡ Phase 4: Executing Universal Runtime OTA Triptych..."
run_studio runtime baseline accept \
    --yes \
    "${BASE_DIR_FLAG[@]}"

run_studio runtime desired commit \
    --note "Deploy Potato Processing Pipeline (AI on bindu-minis, CEL+Modbus on root)" \
    "${BASE_DIR_FLAG[@]}"

run_studio runtime update wizard \
    --yes \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

# Phase 5: Initial ModbusConfig Dispatch & Live Advisor Verification
echo "🔌 Phase 5: Publishing initial ModbusConfig and running live advisors..."
PUBLISHER_GO="${REPO_ROOT}/public/console/docs/semantic-ai-reactor-tutorial/publish_mqtt.go"
if [ -f "${PUBLISHER_GO}" ] && [ -f "$SCRIPT_DIR/poc_modbus_config.json" ]; then
  MQTT_HOST="127.0.0.1"
  MQTT_PORT="38190"
  if [ -n "${REPORT_FILE}" ]; then
    REP_MQTT="$(report_value "${REPORT_FILE}" "root_mqtt_integration")"
    if [ -n "${REP_MQTT}" ]; then
      MQTT_HOST="${REP_MQTT%%:*}"
      MQTT_PORT="${REP_MQTT##*:}"
    fi
  fi
  CONFIG_PAYLOAD="$(cat "$SCRIPT_DIR/poc_modbus_config.json")"
  GOCACHE=/tmp/gocache go run "${PUBLISHER_GO}" \
    -host "${MQTT_HOST}" \
    -port "${MQTT_PORT}" \
    -user "${AUTH%%:*}" \
    -pass "${AUTH##*:}" \
    -topic "bindu/in" \
    -msg "${CONFIG_PAYLOAD}" && \
    echo "  └── ✅ ModbusConfig published to bindu/in (${MQTT_HOST}:${MQTT_PORT})"
fi

run_studio message-types advise \
    --solution potato-processing-solution \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

run_studio reactors advise \
    --solution potato-processing-solution \
    --auth "$AUTH" \
    --root-url "$ROOT_URL" \
    "${BASE_DIR_FLAG[@]}"

echo "================================================================="
echo "✅ DEPLOYMENT COMPLETE! Schemas, plugin, AI (bindu-minis), CEL & dashboards live."
echo "================================================================="
