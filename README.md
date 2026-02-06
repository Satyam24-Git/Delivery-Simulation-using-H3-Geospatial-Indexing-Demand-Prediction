## Delivery Simulation using H3 Geospatial Indexing & Demand Prediction

This project is a full‑stack simulation of an on‑demand delivery network.  
It models orders, riders, darkstores, and platforms (e.g. Zepto/Blinkit/Instamart) on a realistic road network using:

- **H3** geospatial indexing for spatial aggregation and hotspot detection
- **OSRM** (Open Source Routing Machine) for road‑network routing
- **SimPy** for discrete‑event simulation
- **ML demand prediction** to generate realistic order patterns
- A **Flask + Socket.IO** backend with a browser UI for monitoring and metrics

---

## Prerequisites

### System & Tooling

- **OS**: Linux or macOS (Windows via WSL recommended)
- **Git**: For cloning and updating the repository
- **Python**: **Python 3.10+ (recommended 3.12)**  
  - Verify with:
    ```bash
    python3 --version
    ```
- **pip**: Python package manager
- **Virtualenv support**: `python3 -m venv` available
- **Docker**: Required for running **OSRM** via Docker image  
  - Verify with:
    ```bash
    docker --version
    ```

### Python Dependencies

Install from `requirements.txt`:

- Web & realtime:
  - `flask`, `flask-socketio`, `python-socketio`, `eventlet`
- Simulation & math:
  - `simpy`, `numpy`, `pandas`, `python-dateutil`
- Geospatial & routing helpers:
  - `h3`, `geopy`, `folium`
- ML / demand prediction:
  - `scikit-learn`, `xgboost`, `tensorflow`
- Utilities:
  - `requests`, `python-dotenv`, `structlog`, `matplotlib`, `openpyxl`, `psycopg2-binary`

Install with:

```bash
python3 -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
```

> If you are on Python 3.12 and hit compatibility issues, prefer `requirements-py314.txt` (tuned for newer Python).

### OSRM (Routing Engine)

- **Docker** must be installed (the scripts use `ghcr.io/project-osrm/osrm-backend:latest`)
- Stable internet connection the first time to download the India central‑zone map (~300–400 MB)

---

## Project Structure (High Level)

- `backend/`
  - `server.py`: Flask + Socket.IO server
  - `simulation.py`: Main simulation orchestration
  - `osrm.py`: OSRM client and routing helpers
  - `metrics/`: Central metrics system (registry, network metrics, time metrics, rider/platform metrics)
  - `rider/`: Rider lifecycle, movement, order handling
- `data/`: Sample order sets and scenario configurations
- `scripts/`:
  - `setup_osrm_map.sh`: Download/build OSRM map data
  - `run_osrm.sh`: Start OSRM container on port 5000
  - `run_simulation.sh`: Start the Flask/Socket.IO app on port 8001
- `static/`, `templates/`: Frontend UI (HTML/CSS/JS)
- `DOCS/`: Design docs, configuration, metrics and fix plans

---

## Quick Start

### 1. Clone and Install Python Dependencies

```bash
git clone https://github.com/Satyam24-Git/Delivery-Simulation-using-H3-Geospatial-Indexing-Demand-Prediction.git
cd Delivery-Simulation-using-H3-Geospatial-Indexing-Demand-Prediction

python3 -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Prepare and Run OSRM (Terminal 1)

First time only – download/build the map:

```bash
chmod +x scripts/*.sh
./scripts/setup_osrm_map.sh
```

Then start OSRM on **port 5000**:

```bash
./scripts/run_osrm.sh
```

Leave this running.

### 3. Run the Simulation Backend + UI (Terminal 2)

```bash
source .venv/bin/activate   # if not already active
./scripts/run_simulation.sh
```

Or run directly with an orders file:

```bash
python simple_delivery.py data/scenario_ordersets/5percent_orders.json
# Headless mode (no UI):
python run_headless_simulation.py data/scenario_ordersets/5percent_orders.json
```

Open the UI at:

```text
http://127.0.0.1:8001
```

Start the simulation from the browser controls.

---

## Configuration

Key configuration references:

- `DOCS/configuration.md`: Simulation parameters (time/speed, darkstores, hotspots, rider & earnings config)
- `backend/constants.py` / `backend/config_rates.py`: Core constants and rates
- Environment variables (optional):
  - `OSRM_DATA_DIR`: Custom OSRM data directory (default: `scripts/osrm_data`)
  - `SIMPY_ORDERS_FILE`: Orders JSON path (default: `data/scenario_ordersets/5percent_orders.json`)
  - `SIMPY_SPEED`: Simulation speed multiplier
  - `SIMPY_PLATFORMS`: Comma‑separated platform list for fleet/network modes

---

## Metrics & Monitoring

- Central metrics system under `backend/metrics/`:
  - Network metrics, rider metrics, time metrics, platform metrics
  - Integrated with network mode via `backend/network_mode_metrics.py`
- Frontend dashboard shows:
  - Order throughput, SLAs, distance breakdowns (first/last/empty mile)
  - Rider utilization, queue stats, and network mode metrics

See `DOCS/README_METRICS_INTEGRATION.md` and `DOCS/available_metrics.md` for details.

---

## Demand Prediction (ML)

- Demand prediction logic lives under:
  - `backend/ml_data_preprocessor.py`
  - `backend/ml_demand_predictor.py`
  - `train_demand_model.py`
- Models are **not** checked into git (see `.gitignore`); place trained models under `models/` as needed.

---

## Running Tests

Tests are written with `pytest`:

```bash
pip install pytest
pytest -vv
```

Look at `test_free_threaded.py` for examples of simulation‑related tests.

