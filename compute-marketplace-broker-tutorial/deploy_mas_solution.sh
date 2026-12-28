#!/usr/bin/env bash
# ==============================================================================
# 🚀 Compute Marketplace Broker MAS — Autonomous Delivery & Verification Script
# ==============================================================================
# Executes the step-by-step deployment sequence for the Compute Marketplace Broker
# (QuotaGuard) Autonomous Linux & GPU Compute Verification Multi-Agent System.
#
# Sequential Execution Pipeline:
#   Phase 1: Merge Message Types (Level 0 - poc_message_types.json)
#   Phase 2: Certify & Package Standalone BPR Probe (Level 1 - bpr_quotaguard_probe)
#   Phase 3: Merge Deterministic CEL Horn Clause Kinetics (Level 2 - root + edge)
#   Phase 4: Merge Semantic AI SLM Diagnostic Reactor (Level 2 - poc_semantic_reactor_config.json)
#   Phase 5: Merge Real-Time Operational Dashboards (Level 2 - poc_dashboards.json)
#   Phase 6: Stage & Apply Plugin to Target Node (Level 3 - quotaguard-probe-1.0.0.tar.gz)
#   Phase 7: Universal Runtime OTA Triptych (Level 4 - baseline accept -> desired commit -> update wizard)
#   Phase 8: Register MAS Solution Manifest (Level 5 - compute_marketplace_broker_mas_solution.json)
#   Phase 9: Post-Deployment Audit & Cluster Ledger Verification
# ==============================================================================

set -euo pipefail

# ------------------------------------------------------------------------------
# Terminal ANSI Color & Formatting Palette
# ------------------------------------------------------------------------------
BOLD="\033[1m"
DIM="\033[2m"
CYAN="\033[36m"
GREEN="\033[32m"
YELLOW="\033[33m"
BLUE="\033[34m"
RED="\033[31m"
RESET="\033[0m"

# ------------------------------------------------------------------------------
# Environment Resolution & Defaults
# ------------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../../../.." && pwd)"

STUDIO_BIN_DEFAULT="${REPO_ROOT}/.e2e-root/current/bin/bindu-studio"
STUDIO_BIN="${STUDIO_BIN:-${STUDIO_BIN_DEFAULT}}"

BASE_DIR_DEFAULT="${REPO_ROOT}/.e2e-root/current"
BASE_DIR="${BASE_DIR:-${BASE_DIR_DEFAULT}}"

AUTH_DEFAULT="console:StrongPass123"
AUTH="${AUTH:-${AUTH_DEFAULT}}"

ROOT_URL_DEFAULT="http://127.0.0.1:8080"
ROOT_URL="${ROOT_URL:-${ROOT_URL_DEFAULT}}"

TARGET_DEFAULT="all"
TARGET="${TARGET:-${TARGET_DEFAULT}}"

AUTO_MODE=false
DRY_RUN=false

# ------------------------------------------------------------------------------
# Argument Parsing
# ------------------------------------------------------------------------------
while [[ $# -gt 0 ]]; do
  case "$1" in
    --studio-bin)
      STUDIO_BIN="$2"
      shift 2
      ;;
    --base-dir)
      BASE_DIR="$2"
      shift 2
      ;;
    --auth)
      AUTH="$2"
      shift 2
      ;;
    --root-url)
      ROOT_URL="$2"
      shift 2
      ;;
    --target)
      TARGET="$2"
      shift 2
      ;;
    -y|--yes|--auto)
      AUTO_MODE=true
      shift
      ;;
    --dry-run|--show)
      DRY_RUN=true
      shift
      ;;
    -h|--help)
      cat << EOF
Usage: $0 [options]

Compute Marketplace Broker (QuotaGuard) MAS Deployment Script

Options:
  --studio-bin <path>  Path to bindu-studio binary (default: \${STUDIO_BIN} or ${STUDIO_BIN_DEFAULT})
  --base-dir <dir>     Bindu base directory (default: \${BASE_DIR} or ${BASE_DIR_DEFAULT})
  --auth <user:pass>   Cluster HTTP credentials (default: \${AUTH} or ${AUTH_DEFAULT})
  --root-url <url>     Root gateway endpoint (default: \${ROOT_URL} or ${ROOT_URL_DEFAULT})
  --target <target>    Target node: root | all | <node-id> (default: \${TARGET} or ${TARGET_DEFAULT})
  -y, --yes, --auto    Run non-interactively without stage pauses
  --dry-run, --show    Preview commands without executing
  -h, --help           Show this help manual
EOF
      exit 0
      ;;
    *)
      echo -e "${RED}Unknown option: $1${RESET}"
      exit 1
      ;;
  esac
done

# If STUDIO_BIN not found in default path, fallback to PATH or go run
if [[ ! -x "${STUDIO_BIN}" ]] && [[ "${DRY_RUN}" = false ]]; then
  if command -v bindu-studio >/dev/null 2>&1; then
    STUDIO_BIN="$(command -v bindu-studio)"
  else
    echo -e "${YELLOW}⚠️  Binary ${STUDIO_BIN} not found. Falling back to 'go run ./cmd/bindu-studio'${RESET}"
    STUDIO_BIN="go run ./cmd/bindu-studio"
  fi
fi

# ------------------------------------------------------------------------------
# Helper Functions
# ------------------------------------------------------------------------------
pause_stage() {
  local prompt_text="$1"
  if [[ "${AUTO_MODE}" = false && "${DRY_RUN}" = false ]]; then
    echo ""
    echo -e "${DIM}───────────────────────────────────────────────────────────────────────────────${RESET}"
    echo -e "${CYAN}👉 [ENTER]${RESET} ${prompt_text} (or ${RED}Ctrl+C${RESET} to abort)..."
    read -r
  fi
}

log_header() {
  local step_num="$1"
  local step_title="$2"
  local artifact_name="$3"
  echo ""
  echo -e "${BLUE}╔══════════════════════════════════════════════════════════════════════════════╗${RESET}"
  echo -e "${BLUE}║${RESET} ${BOLD}${step_num}:${RESET} ${GREEN}${step_title}${RESET}"
  echo -e "${BLUE}║${RESET} ${DIM}Artifact:${RESET} ${YELLOW}${artifact_name}${RESET}"
  echo -e "${BLUE}╚══════════════════════════════════════════════════════════════════════════════╝${RESET}"
}

run_cmd() {
  local cmd_str="$1"
  echo -e "${CYAN}▶ Executing Command:${RESET}"
  echo -e "${BOLD}${cmd_str}${RESET}"
  echo ""
  if [[ "${DRY_RUN}" = true ]]; then
    echo -e "${YELLOW}ℹ [DRY-RUN / SHOW] Command simulated.${RESET}"
    return 0
  fi
  eval "${cmd_str}"
}

# ------------------------------------------------------------------------------
# Banner
# ------------------------------------------------------------------------------
echo -e "${CYAN}"
echo "==============================================================================="
echo "  COMPUTE MARKETPLACE BROKER (QUOTAGUARD) — MAS DEPLOYMENT PIPELINE"
echo "==============================================================================="
echo -e "${RESET}"
echo -e "${BOLD}Target System:${RESET} Compute Marketplace Broker Autonomous Linux & GPU Verification MAS"
echo -e "${BOLD}Solution ID:${RESET}   compute-marketplace-broker"
echo -e "${BOLD}Studio Tool:${RESET}   ${GREEN}${STUDIO_BIN}${RESET}"
echo -e "${BOLD}Base Dir:${RESET}      ${BASE_DIR}"
echo -e "${BOLD}Root Endpoint:${RESET} ${ROOT_URL}"
echo -e "${BOLD}Target Nodes:${RESET}  ${TARGET}"
echo -e "${BOLD}Auth User:${RESET}     ${AUTH%%:*}"
echo -e "${DIM}───────────────────────────────────────────────────────────────────────────────${RESET}"

pause_stage "Proceed to Phase 1: Level 0 Schema Ontology Ingestion"

# ==============================================================================
# PHASE 1: Schema Ontology Ingestion (Level 0 - Schemas First)
# ==============================================================================
log_header "PHASE 1 (Level 0)" "Ingest & Merge Message Types Ontology" "poc_message_types.json"
CMD_PHASE1="${STUDIO_BIN} message-types merge \
  --in-path ${SCRIPT_DIR}/poc_message_types.json \
  --all \
  --yes \
  --base-dir ${BASE_DIR} \
  --auth ${AUTH} \
  --root-url ${ROOT_URL}"
run_cmd "${CMD_PHASE1}"
echo -e "${GREEN}✓ Phase 1 Completed: 5 compute verification schemas active.${RESET}"

pause_stage "Proceed to Phase 2: Level 1 BPR Native Probe Certification"

# ==============================================================================
# PHASE 2: Standalone BPR Probe Certification (Level 1)
# ==============================================================================
log_header "PHASE 2 (Level 1)" "Certify & Package Standalone BPR Probe" "bpr_quotaguard_probe"
mkdir -p "${SCRIPT_DIR}/dist"
CMD_PHASE2="${STUDIO_BIN} plugin certify \
  --source ${SCRIPT_DIR}/bpr_quotaguard_probe \
  --config ${SCRIPT_DIR}/poc_message_types.json \
  --targets-from-mesh \
  --out ${SCRIPT_DIR}/dist/quotaguard-probe-1.0.0.tar.gz \
  --base-dir ${BASE_DIR}"
run_cmd "${CMD_PHASE2}"
echo -e "${GREEN}✓ Phase 2 Completed: Certified quotaguard-probe-1.0.0.tar.gz generated.${RESET}"

pause_stage "Proceed to Phase 3: Level 2 Deterministic CEL Kinetics Ingestion"

# ==============================================================================
# PHASE 3: Deterministic CEL Horn Clause Kinetics (Level 2)
# ==============================================================================
log_header "PHASE 3 (Level 2)" "Merge Google CEL Horn Clause Kinetics" "poc_cel_reactor_config.json"
CMD_PHASE3="${STUDIO_BIN} cel-reactor merge \
  --file ${SCRIPT_DIR}/poc_cel_reactor_config.json \
  --yes \
  --allow-duplicate \
  --base-dir ${BASE_DIR} \
  --auth ${AUTH} \
  --root-url ${ROOT_URL}"
run_cmd "${CMD_PHASE3}"

if [[ "${TARGET}" != "root" ]]; then
  echo -e "${CYAN}▶ Symmetrical Edge CEL Deployment: Merging quotaguard-edge-anomaly-sifter to worker nodes...${RESET}"
  CMD_PHASE3_EDGE="${STUDIO_BIN} cel-reactor merge \
    --file ${SCRIPT_DIR}/poc_cel_edge_reactor_config.json \
    --yes \
    --allow-duplicate \
    --base-dir ${BASE_DIR} \
    --auth ${AUTH} \
    --root-url ${ROOT_URL}"
  run_cmd "${CMD_PHASE3_EDGE}"
fi
echo -e "${GREEN}✓ Phase 3 Completed: CEL edge sifter, certifier & quarantine enforcer active.${RESET}"

pause_stage "Proceed to Phase 4: Level 2 Semantic AI SLM Diagnostic Reactor Ingestion"

# ==============================================================================
# PHASE 4: Semantic AI SLM Diagnostic Reactor (Level 2)
# ==============================================================================
log_header "PHASE 4 (Level 2)" "Merge Semantic AI SLM Diagnostic Reactor" "poc_semantic_reactor_config.json"
CMD_PHASE4="${STUDIO_BIN} semantic-ai-reactor merge \
  --file ${SCRIPT_DIR}/poc_semantic_reactor_config.json \
  --yes \
  --base-dir ${BASE_DIR} \
  --auth ${AUTH} \
  --root-url ${ROOT_URL}"
run_cmd "${CMD_PHASE4}"
echo -e "${GREEN}✓ Phase 4 Completed: quotaguard-anomaly-diagnostician reactor active.${RESET}"

pause_stage "Proceed to Phase 5: Level 2 SQL Operational Dashboards Ingestion"

# ==============================================================================
# PHASE 5: Real-Time SQL Operational Dashboards (Level 2)
# ==============================================================================
log_header "PHASE 5 (Level 2)" "Merge Real-Time Operational Dashboards" "poc_dashboards.json"
CMD_PHASE5="${STUDIO_BIN} dashboard merge \
  --file ${SCRIPT_DIR}/poc_dashboards.json \
  --yes \
  --base-dir ${BASE_DIR} \
  --auth ${AUTH} \
  --root-url ${ROOT_URL}"
run_cmd "${CMD_PHASE5}"
echo -e "${GREEN}✓ Phase 5 Completed: SLA Monitor, Live Capture, Trajectory & Quarantine Audit dashboards merged.${RESET}"

pause_stage "Proceed to Phase 6: Level 3 Staging & Node Assignment"

# ==============================================================================
# PHASE 6: Staging & Target Node Assignment (Level 3)
# ==============================================================================
log_header "PHASE 6 (Level 3)" "Stage & Apply Plugin to Target Node" "quotaguard-probe-1.0.0.tar.gz"
if [[ "${TARGET}" == "root" ]]; then
  CMD_PHASE6="${STUDIO_BIN} plugin apply \
    --bundle ${SCRIPT_DIR}/dist/quotaguard-probe-1.0.0.tar.gz \
    --target root \
    --base-dir ${BASE_DIR} \
    --auth ${AUTH} \
    --root-url ${ROOT_URL}"
elif [[ "${TARGET}" == "all" ]]; then
  CMD_PHASE6="${STUDIO_BIN} plugin apply \
    --bundle ${SCRIPT_DIR}/dist/quotaguard-probe-1.0.0.tar.gz \
    --target all \
    --base-dir ${BASE_DIR} \
    --auth ${AUTH} \
    --root-url ${ROOT_URL}"
else
  CMD_PHASE6="${STUDIO_BIN} plugin apply \
    --bundle ${SCRIPT_DIR}/dist/quotaguard-probe-1.0.0.tar.gz \
    --target node \
    --node ${TARGET} \
    --base-dir ${BASE_DIR} \
    --auth ${AUTH} \
    --root-url ${ROOT_URL}"
fi
run_cmd "${CMD_PHASE6}"
echo -e "${GREEN}✓ Phase 6 Completed: quotaguard-probe staged and assigned to ${TARGET}.${RESET}"

pause_stage "Proceed to Phase 7: Level 4 Universal Runtime OTA Triptych"

# ==============================================================================
# PHASE 7: Universal Runtime OTA Triptych (Level 4)
# ==============================================================================
log_header "PHASE 7 (Level 4)" "Execute Universal Runtime OTA Triptych" "Physical OS Activation"
CMD_PHASE7_1="${STUDIO_BIN} runtime baseline accept --yes --base-dir ${BASE_DIR}"
run_cmd "${CMD_PHASE7_1}"

CMD_PHASE7_2="${STUDIO_BIN} runtime desired commit --note 'Deploy Compute Marketplace Broker probe' --base-dir ${BASE_DIR}"
run_cmd "${CMD_PHASE7_2}" || echo -e "${YELLOW}ℹ Desired snapshot staged.${RESET}"

if [[ "${TARGET}" != "root" ]]; then
  if [[ "${TARGET}" == "all" ]]; then
    CMD_PHASE7_3="${STUDIO_BIN} runtime update wizard --yes --base-dir ${BASE_DIR} --auth ${AUTH} --root-url ${ROOT_URL}"
  else
    CMD_PHASE7_3="${STUDIO_BIN} runtime update wizard --nodes ${TARGET} --yes --base-dir ${BASE_DIR} --auth ${AUTH} --root-url ${ROOT_URL}"
  fi
  run_cmd "${CMD_PHASE7_3}"
fi
echo -e "${GREEN}✓ Phase 7 Completed: Runtime state synchronized.${RESET}"

pause_stage "Proceed to Phase 8: Level 5 Solution Registration & Preflight Gate"

# ==============================================================================
# PHASE 8: MAS Virtual Scope Registration & Preflight Validation Gate (Level 5)
# ==============================================================================
log_header "PHASE 8 (Level 5)" "Register MAS Manifest & Execute Preflight Validation" "compute_marketplace_broker_mas_solution.json"
CMD_PHASE8="${STUDIO_BIN} solution register \
  --file ${SCRIPT_DIR}/compute_marketplace_broker_mas_solution.json \
  --yes \
  --base-dir ${BASE_DIR} \
  --auth ${AUTH} \
  --root-url ${ROOT_URL}"
run_cmd "${CMD_PHASE8}"
echo -e "${GREEN}✓ Phase 8 Completed: Preflight Validation Gate PASSED. Solution registered.${RESET}"

pause_stage "Proceed to Phase 9: Post-Deployment Audit & Ledger Query"

# ==============================================================================
# PHASE 9: Post-Deployment Verification & Cluster Ledger Auditing
# ==============================================================================
log_header "PHASE 9" "Operational Health & Cluster Ledger Auditing" "v_messages"
run_cmd "${STUDIO_BIN} solution list --auth ${AUTH} --root-url ${ROOT_URL}"
run_cmd "${STUDIO_BIN} cel-reactor list --auth ${AUTH} --root-url ${ROOT_URL}"

if [[ "${DRY_RUN}" = false ]]; then
  echo -e "${CYAN}▶ Querying recent ledger activity (POST /api/v1/messages/sql)${RESET}"
  curl -s -k -u "${AUTH}" \
    -X POST "${ROOT_URL}/api/v1/messages/sql" \
    -H "Content-Type: application/json" \
    -d '{"sql": "SELECT \"$when\" AS timestamp, \"$type\" AS message_type, \"$producer\" AS producer FROM v_messages WHERE \"$type\" IN ('\''MASSolutionSet'\'', '\''CELReactorSet'\'', '\''AISemanticReactorSet'\'', '\''DashboardDefinitionSet'\'') ORDER BY \"$when\" DESC LIMIT 4;"}' || true
  echo ""
fi

echo ""
echo -e "${GREEN}╔══════════════════════════════════════════════════════════════════════════════╗${RESET}"
echo -e "${GREEN}║${RESET}  ${BOLD}Compute Marketplace Broker MAS Deployment Completed!${RESET}                        ${GREEN}║${RESET}"
echo -e "${GREEN}╚══════════════════════════════════════════════════════════════════════════════╝${RESET}"
echo -e "  • ${BOLD}Schemas:${RESET}     ComputeNodeTelemetry, ComputeAnomalyAlert, ComputeHealthProof, ComputeAnomalyDiagnostic, ComputeNodeQuarantine"
echo -e "  • ${BOLD}CEL:${RESET}         quotaguard-edge-anomaly-sifter, quotaguard-steady-state-certifier, quotaguard-quarantine-enforcer"
echo -e "  • ${BOLD}Semantic AI:${RESET} quotaguard-anomaly-diagnostician (Zero-RAG SQLite WAL prompt hydration)"
echo -e "  • ${BOLD}Dashboards:${RESET}  quotaguard-node-telemetry-live, quotaguard-cluster-sla-monitor, quotaguard-quarantine-audit, quotaguard-sla-health-trajectory"
echo -e "  • ${BOLD}BPR Probe:${RESET}   quotaguard-probe@1.0.0"
echo -e "  • ${BOLD}MAS Scope:${RESET}   compute-marketplace-broker (${GREEN}active${RESET})"
echo ""
echo -e "To simulate telemetry and test Horn clause deduction, run:"
echo -e "  ${CYAN}${SCRIPT_DIR}/simulate_compute_broker.sh --fault thermal --count 1 --dry-run${RESET}"
echo ""
