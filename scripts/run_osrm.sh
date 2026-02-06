#!/usr/bin/env bash
# Start OSRM routing server on port 5000 (required by the simulation).
# Run setup_osrm_map.sh first if you have not built the map yet.

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
DATA_DIR="${OSRM_DATA_DIR:-$SCRIPT_DIR/osrm_data}"

# Detect OSRM dataset built via MLD pipeline.
# Newer OSRM versions may output `*.osrm.fileIndex` (without a base `*.osrm` file),
# but `osrm-routed` still expects the dataset name ending in `.osrm`.
OSRM_DATASET_BASENAME=""
for f in "$DATA_DIR"/*.osrm.fileIndex; do
  if [[ -f "$f" ]]; then
    OSRM_DATASET_BASENAME="$(basename "${f%.osrm.fileIndex}")"
    break
  fi
done

if [[ -z "$OSRM_DATASET_BASENAME" ]]; then
  echo "No OSRM data found in $DATA_DIR"
  echo "Run one-time setup first: ./scripts/setup_osrm_map.sh"
  exit 1
fi

echo "Starting OSRM on http://127.0.0.1:5000 (dataset: $OSRM_DATASET_BASENAME.osrm)"
docker run --rm -p 5000:5000 -v "$DATA_DIR:/data" ghcr.io/project-osrm/osrm-backend:latest \
  osrm-routed --algorithm mld "/data/$OSRM_DATASET_BASENAME.osrm" --max-table-size 10000
