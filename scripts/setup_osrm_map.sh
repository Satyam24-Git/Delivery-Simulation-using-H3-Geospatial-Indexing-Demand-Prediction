#!/usr/bin/env bash
# One-time setup: download OSM map and build OSRM data for India (Pune region).
# Run this once before using run_osrm.sh. Requires Docker and ~2GB disk.

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="${OSRM_DATA_DIR:-$SCRIPT_DIR/osrm_data}"
mkdir -p "$DATA_DIR"
cd "$DATA_DIR"

# Use India central-zone (includes Pune); smaller than full India
MAP_URL="${OSRM_MAP_URL:-https://download.geofabrik.de/asia/india/central-zone-latest.osm.pbf}"
MAP_FILE="${MAP_FILE:-central-zone-latest.osm.pbf}"

echo "OSRM map data directory: $DATA_DIR"
if [[ ! -f "$MAP_FILE" ]]; then
  echo "Downloading map from $MAP_URL ..."
  wget -q --show-progress -O "$MAP_FILE" "$MAP_URL" || {
    echo "Download failed. Try manually: wget $MAP_URL -O $DATA_DIR/$MAP_FILE"
    exit 1
  }
else
  echo "Map file already exists: $MAP_FILE"
fi

echo "Extracting (this may take several minutes)..."
docker run -t -v "$DATA_DIR:/data" ghcr.io/project-osrm/osrm-backend:latest \
  osrm-extract -p /opt/car.lua "/data/$MAP_FILE"

# Determine .osrm base name (strip .osm.pbf)
BASE="${MAP_FILE%.osm.pbf}"

echo "Partitioning..."
docker run -t -v "$DATA_DIR:/data" ghcr.io/project-osrm/osrm-backend:latest \
  osrm-partition "/data/$BASE.osrm"

echo "Customizing..."
docker run -t -v "$DATA_DIR:/data" ghcr.io/project-osrm/osrm-backend:latest \
  osrm-customize "/data/$BASE.osrm"

echo "Done. Start OSRM with: ./scripts/run_osrm.sh"
echo "Or: OSRM_DATA_DIR=$DATA_DIR ./scripts/run_osrm.sh"
