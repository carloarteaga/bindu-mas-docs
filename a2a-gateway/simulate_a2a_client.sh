#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../../.." && pwd)"

cd "$REPO_ROOT"
GOCACHE="${GOCACHE:-/tmp/gocache}" go run "$SCRIPT_DIR/simulate_a2a_client.go" "$@"
