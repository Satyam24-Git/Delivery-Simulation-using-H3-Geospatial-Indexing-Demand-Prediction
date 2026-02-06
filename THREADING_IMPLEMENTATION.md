# Multi-Threading Implementation in FullStackSim

## Overview

This project uses **multiple threading approaches** to handle different types of concurrent operations:

1. **Eventlet (Green Threads)** - For I/O-bound socket operations
2. **Python Threading.Thread** - For background tasks and simulation execution
3. **Free-Threaded Mode (GIL Disabled)** - Enabled in Python 3.14.1 for true CPU parallelism

## Current Threading Architecture

### 1. Eventlet (Green Threads) - I/O Operations

**Location**: `simple_delivery.py` and `backend/socket_manager.py`

**Purpose**: Handle WebSocket connections and HTTP requests efficiently

```python
# simple_delivery.py (line 2-3)
import eventlet
eventlet.monkey_patch()  # Patches standard library for async I/O

# backend/socket_manager.py (line 7)
socketio = SocketIO(
    async_mode='eventlet',  # Use eventlet for async operations
    ...
)
```

**How it works**:
- Eventlet uses **green threads** (lightweight coroutines)
- Perfect for I/O-bound operations (network, file I/O)
- Allows thousands of concurrent connections with minimal overhead
- Automatically switches between tasks when I/O operations block

**Benefits**:
- Efficient handling of multiple WebSocket connections
- Non-blocking HTTP requests
- Low memory overhead compared to OS threads

---

### 2. Python Threading.Thread - Background Tasks

**Purpose**: Run background tasks that don't block the main server

#### A. Status Indicator Thread

**Location**: `simple_delivery.py` (lines 17-52, 68-70)

```python
def show_running_indicator():
    """Show a simple running indicator in the terminal."""
    chars = ['|', '/', '-', '\\']
    i = 0
    
    while True:
        # Update status display
        status = "● Running " + chars[i % len(chars)]
        sys.stdout.write('\r' + status)
        sys.stdout.flush()
        time.sleep(0.5)

# Start the indicator thread
indicator_thread = threading.Thread(target=show_running_indicator)
indicator_thread.daemon = True  # Dies when main program exits
indicator_thread.start()
```

**What it does**:
- Displays a spinning indicator in the terminal
- Shows simulation status (Waiting/Running/Paused/Completed)
- Runs continuously in the background
- Daemon thread (automatically stops when main program exits)

#### B. Simulation Thread

**Location**: `backend/server.py` (lines 154-157) and `backend/simulation.py` (lines 107-109)

```python
# backend/server.py - When user clicks "Start Simulation"
@socketio.on('start_simulation')
def handle_start_simulation():
    # Start simulation process in a separate thread
    import threading
    thread = threading.Thread(target=simulation_thread)
    thread.daemon = True
    thread.start()
```

```python
# backend/simulation.py - The actual simulation function
def simulation_thread():
    """Thread that runs the SimPy simulation."""
    try:
        # Load orders, initialize SimPy environment
        # Run the entire simulation loop
        # Update metrics, handle rider/order processing
    except Exception as e:
        # Error handling
```

**What it does**:
- Runs the entire SimPy simulation in a separate thread
- Prevents blocking the Flask server
- Allows the server to continue handling HTTP/WebSocket requests
- Updates `delivery_state` which is shared across threads

#### C. Metrics Logging Thread (Headless Mode)

**Location**: `run_headless_simulation.py` (lines 45-207, 258-260)

```python
def log_metrics_thread():
    """Thread that periodically logs simulation metrics."""
    while delivery_state.is_running:
        # Get current metrics
        # Print formatted metrics every minute (simulation time)
        # Update progress bar
        time.sleep(0.1)

# Start metrics thread
metrics_thread = threading.Thread(target=log_metrics_thread)
metrics_thread.daemon = True
metrics_thread.start()
```

**What it does**:
- Periodically logs simulation metrics to console
- Updates progress bar
- Only used in headless mode (no web UI)

---

## Free-Threaded Mode (GIL Disabled)

### Current Status: ✅ ACTIVE

**Python Version**: 3.14.1 (built with `--disable-gil` flag)

**Verification**:
```python
import sys
print(sys._is_gil_enabled())  # Returns False
```

### What This Means

**Before (GIL-enabled Python)**:
- Only **one thread** could execute Python code at a time
- Threads would take turns (time-slicing)
- CPU-bound tasks in threads would **not** run in parallel
- Only I/O-bound tasks benefited from threading

**Now (Free-threaded mode)**:
- **Multiple threads** can execute Python code **simultaneously**
- True parallelism for CPU-bound tasks
- Better utilization of multi-core CPUs
- CPU-intensive operations can run in parallel

### Impact on Current Implementation

#### Current Threads (I/O-bound) - No Change Needed

The current threading implementation works the same, but now has potential for improvement:

1. **Eventlet** - Still optimal for I/O operations (no change needed)
2. **Status Indicator** - Still works fine (I/O-bound, minimal CPU)
3. **Simulation Thread** - Now can benefit from free-threaded mode if simulation has CPU-bound parts

#### Potential Improvements (Not Yet Implemented)

With free-threaded mode, you could now parallelize CPU-bound operations:

**Example: Parallel Metrics Calculation**

```python
from concurrent.futures import ThreadPoolExecutor

def calculate_metrics_parallel():
    """Calculate different metrics in parallel threads."""
    with ThreadPoolExecutor(max_workers=4) as executor:
        # These can now run in TRUE parallel (not just time-sliced)
        rider_metrics_future = executor.submit(calculate_rider_metrics)
        order_metrics_future = executor.submit(calculate_order_metrics)
        network_metrics_future = executor.submit(calculate_network_metrics)
        
        # Wait for all to complete
        return {
            'riders': rider_metrics_future.result(),
            'orders': order_metrics_future.result(),
            'network': network_metrics_future.result()
        }
```

**Example: Parallel ML Predictions**

```python
from concurrent.futures import ThreadPoolExecutor

def predict_hotspots_parallel(hex_ids_chunks):
    """Run ML predictions in parallel threads."""
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [
            executor.submit(ml_predictor.predict_demand_for_h3_cells, chunk)
            for chunk in hex_ids_chunks
        ]
        # All predictions run in TRUE parallel
        return [future.result() for future in futures]
```

---

## Thread Safety Considerations

### Shared State

The project uses shared state across threads:

**`delivery_state`** (from `backend/delivery_state.py`):
- Shared between simulation thread and Flask server
- Contains: riders, orders, metrics, simulation status
- Accessed by multiple threads

**Current Implementation**:
- SimPy environment handles its own thread safety
- Flask-SocketIO handles thread-safe message passing
- Most updates happen in the simulation thread
- Read operations from Flask handlers are generally safe

**Potential Issues** (with free-threaded mode):
- If multiple threads write to `delivery_state` simultaneously, you may need locks
- Currently, most writes happen in the simulation thread, so it's safe

**If Adding Parallel CPU-bound Operations**:
```python
import threading

# Use locks for shared data
lock = threading.Lock()
shared_data = {}

def update_shared_data(key, value):
    with lock:  # Thread-safe update
        shared_data[key] = value
```

---

## Thread Execution Flow

### When Server Starts

```
Main Process
├── Flask Server (Eventlet)
│   ├── HTTP Request Handler (Eventlet green thread)
│   ├── WebSocket Handler (Eventlet green thread)
│   └── SocketIO Events (Eventlet green thread)
├── Status Indicator Thread (Python Thread)
│   └── Updates terminal display every 0.5s
└── (Simulation Thread - started on demand)
    └── Runs SimPy simulation loop
```

### When Simulation Starts

```
User clicks "Start Simulation"
    ↓
Flask receives 'start_simulation' event
    ↓
Creates new Thread: simulation_thread()
    ↓
Simulation Thread:
    ├── Loads orders
    ├── Initializes SimPy environment
    ├── Creates rider processes (SimPy processes, not OS threads)
    ├── Processes orders
    ├── Updates delivery_state (shared)
    └── Emits updates via SocketIO (thread-safe)
```

---

## Performance Characteristics

### Current Setup

1. **I/O Operations** (Eventlet):
   - ✅ Highly efficient
   - ✅ Can handle thousands of concurrent connections
   - ✅ Non-blocking

2. **Background Tasks** (Threading.Thread):
   - ✅ Non-blocking (doesn't freeze server)
   - ✅ Simple to implement
   - ⚠️ Limited CPU parallelism (but now improved with free-threaded mode)

### With Free-Threaded Mode

**Benefits**:
- ✅ CPU-bound operations in threads can now run in parallel
- ✅ Better multi-core CPU utilization
- ✅ Potential for 2-4x speedup on CPU-intensive tasks (tested: 3.71x)

**Limitations**:
- ⚠️ Some C extensions may temporarily enable GIL (pandas, h3) - this is expected and safe
- ⚠️ Need to be more careful about thread safety for shared state

---

## Testing Threading

### Verify Free-Threaded Mode

```bash
cd /home/sathyam/FullStackSimSat/FullStackSim/FullStackSim
source venv-py314/bin/activate
python3 test_free_threaded.py
```

This test verifies:
- GIL is disabled
- CPU-bound parallel execution works
- Critical modules function correctly

### Expected Output

```
✓ GIL Status: DISABLED (Free-threaded mode active)
✓ Significant speedup detected - free-threaded mode is working!
  Sequential time: 2.59 seconds
  Parallel time: 0.70 seconds
  Speedup: 3.71x
```

---

## Summary

### Current Implementation

| Component | Threading Type | Purpose | CPU Parallelism |
|-----------|---------------|---------|-----------------|
| Flask Server | Eventlet (green threads) | HTTP/WebSocket I/O | N/A (I/O-bound) |
| Status Indicator | Python Thread | Terminal display | Not needed |
| Simulation | Python Thread | Run SimPy simulation | ✅ Now possible |
| Metrics Logging | Python Thread | Console output | Not needed |

### Free-Threaded Mode Status

- ✅ **Active**: Python 3.14.1 built with `--disable-gil`
- ✅ **Verified**: GIL is disabled
- ✅ **Tested**: 3.71x speedup in parallel CPU-bound tasks
- ⚠️ **Note**: Current code doesn't yet leverage parallel CPU operations (but can be added)

### Future Improvements

With free-threaded mode active, you can now:
1. Use `ThreadPoolExecutor` for parallel metrics calculations
2. Parallelize ML predictions across multiple threads
3. Run multiple CPU-intensive operations simultaneously
4. Better utilize multi-core CPUs for simulation workloads

The foundation is in place - the code just needs to be updated to take advantage of it!



