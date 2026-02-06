#!/usr/bin/env bash
# Start the delivery simulation (Flask + SocketIO on port 8001).
# Ensure OSRM is running on port 5000 first (./scripts/run_osrm.sh).

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$PROJECT_DIR"

# Optional: orders file relative to data/ (override with env or args)
ORDERS="${SIMPY_ORDERS_FILE:-scenario_ordersets/5percent_orders.json}"
export SIMPY_ORDERS_FILE="$ORDERS"

echo "Starting simulation from $PROJECT_DIR"
echo "Orders file: $SIMPY_ORDERS_FILE"
echo "Frontend will be at: http://127.0.0.1:8001"
echo ""

# Use venv Python if present, otherwise python3
if [[ -x "$PROJECT_DIR/.venv/bin/python" ]]; then
  exec "$PROJECT_DIR/.venv/bin/python" simple_delivery.py "$@"
else
  exec python3 simple_delivery.py "$@"
fi
