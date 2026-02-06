# Running OSRM and the Simulation

The simulation uses **OSRM** (Open Source Routing Machine) on **port 5000** for road routing. The **Flask app** runs on **port 8001**.

## Quick start (two terminals)

### 1. Start OSRM (Terminal 1)

**First time only** – download and build the map (India central zone, ~328MB; takes a few minutes):

```bash
cd FullStackSim
chmod +x scripts/*.sh
./scripts/setup_osrm_map.sh
```

Then start the OSRM server:

```bash
./scripts/run_osrm.sh
```

Leave this running. You should see OSRM listening on port 5000.

### 2. Start the simulation (Terminal 2)

```bash
cd FullStackSim
./scripts/run_simulation.sh
```

Or with an explicit orders file and options:

```bash
python simple_delivery.py data/scenario_ordersets/5percent_orders.json
# Or headless (no UI):
python run_headless_simulation.py data/scenario_ordersets/5percent_orders.json
```

Open **http://127.0.0.1:8001** in your browser, then start the simulation from the UI.

## Requirements

- **Docker** – for OSRM (`ghcr.io/project-osrm/osrm-backend:latest`)
- **Python 3** with dependencies: `pip install -r requirements.txt`
- **Port 5000** – OSRM  
- **Port 8001** – Flask/SocketIO frontend

## Optional

- **OSRM_DATA_DIR** – custom directory for map data (default: `scripts/osrm_data`)
- **SIMPY_ORDERS_FILE** – orders JSON (default: `data/scenario_ordersets/5percent_orders.json`)
- **SIMPY_SPEED** – simulation speed multiplier
- **SIMPY_PLATFORMS** – comma-separated platforms for fleet mode

## Without OSRM

If OSRM is not running, the app still starts but routing falls back to straight-line distance and you’ll see “OSRM connection test failed” in the logs.
