# Multi-Threading in Python 3.14

## Overview

Python 3.14 introduces **free-threaded mode** (GIL-less), which allows true parallel execution of threads for CPU-bound tasks. This is different from traditional Python threading where the GIL limits parallelism.

## Two Threading Modes in Python 3.14

### 1. Standard Threading (GIL-enabled) - Default
- Uses Global Interpreter Lock (GIL)
- Only one thread executes Python code at a time
- Good for I/O-bound tasks (network, file operations)
- Limited benefit for CPU-bound tasks

### 2. Free-Threaded Mode (GIL-less) - New in 3.14
- No GIL - true parallelism
- Multiple threads can execute Python code simultaneously
- Better for CPU-bound tasks
- Requires building Python with `--disable-gil` flag

## How to Use Standard Threading (Current Setup)

Your project already uses threading in some places:

```python
import threading

# Example: Background indicator thread
indicator_thread = threading.Thread(target=show_running_indicator)
indicator_thread.daemon = True
indicator_thread.start()

# Example: Simulation thread
simulation_thread_obj = threading.Thread(target=simulation_thread)
simulation_thread_obj.daemon = True
simulation_thread_obj.start()
```

## How to Use Free-Threaded Mode in Python 3.14

### Option 1: Build Python 3.14 with --disable-gil

```bash
# Rebuild Python 3.14.1 with free-threaded support
export PYENV_ROOT="$HOME/.pyenv"
export PATH="$PYENV_ROOT/bin:$PATH"
eval "$(pyenv init -)"

# Uninstall current 3.14.1
pyenv uninstall -f 3.14.1

# Install with --disable-gil flag
PYTHON_CONFIGURE_OPTS="--disable-gil" pyenv install 3.14.1
```

### Option 2: Use Standard Threading (Works Now)

Even without free-threaded mode, you can use threading for:
- I/O-bound tasks (network requests, file operations)
- Background tasks that don't need CPU parallelism
- Tasks that release the GIL (some C extensions do this)

## Where Multi-Threading Could Help in Your Project

### 1. ML Predictions (CPU-bound)
```python
from concurrent.futures import ThreadPoolExecutor
import threading

def predict_hotspots_parallel(hex_ids_chunks):
    """Run ML predictions in parallel threads."""
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = []
        for chunk in hex_ids_chunks:
            future = executor.submit(ml_predictor.predict_demand_for_h3_cells, chunk)
            futures.append(future)
        
        results = []
        for future in futures:
            results.extend(future.result())
        return results
```

### 2. Metrics Calculations (CPU-bound)
```python
def calculate_metrics_parallel():
    """Calculate different metrics in parallel threads."""
    with ThreadPoolExecutor(max_workers=3) as executor:
        # Run different metric calculations in parallel
        rider_metrics_future = executor.submit(calculate_rider_metrics)
        order_metrics_future = executor.submit(calculate_order_metrics)
        network_metrics_future = executor.submit(calculate_network_metrics)
        
        # Wait for all to complete
        rider_metrics = rider_metrics_future.result()
        order_metrics = order_metrics_future.result()
        network_metrics = network_metrics_future.result()
        
        return {
            'riders': rider_metrics,
            'orders': order_metrics,
            'network': network_metrics
        }
```

### 3. Route Calculations (I/O-bound)
```python
def get_routes_parallel(route_requests):
    """Get multiple routes in parallel."""
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {
            executor.submit(get_route, req['start'], req['end']): req['id']
            for req in route_requests
        }
        
        results = {}
        for future in futures:
            route_id = futures[future]
            results[route_id] = future.result()
        return results
```

## Example: ThreadPoolExecutor Usage

```python
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

# Example: Process multiple orders in parallel
def process_orders_parallel(orders):
    def process_single_order(order):
        # CPU or I/O intensive work
        return process_order(order)
    
    with ThreadPoolExecutor(max_workers=4) as executor:
        # Submit all tasks
        futures = {
            executor.submit(process_single_order, order): order['id']
            for order in orders
        }
        
        # Collect results as they complete
        results = {}
        for future in as_completed(futures):
            order_id = futures[future]
            try:
                results[order_id] = future.result()
            except Exception as e:
                print(f"Error processing order {order_id}: {e}")
        
        return results
```

## Thread Safety Considerations

When using multiple threads, be careful with shared state:

```python
import threading

# Use locks for shared data
lock = threading.Lock()
shared_data = {}

def update_shared_data(key, value):
    with lock:  # Thread-safe update
        shared_data[key] = value

# Use thread-safe data structures
from queue import Queue
task_queue = Queue()  # Thread-safe queue
```

## Current Project Status

**✅ Free-threaded mode is ACTIVE** - Python 3.14.1 is built with `--disable-gil` flag.

Your project already uses:
- ✅ **Eventlet (green threads)**: For I/O-bound socket operations
- ✅ **Threading.Thread**: For background tasks (indicator, simulation)
- ❌ **ThreadPoolExecutor**: Not currently used (could help with ML/metrics)
- ✅ **Free-threaded mode**: GIL disabled, enabling true parallelism for CPU-bound tasks

## Recommendations

### For I/O-bound tasks (current setup is good):
- Keep using eventlet for socket operations
- Use threading.Thread for background tasks

### For CPU-bound tasks (could improve):
- Use ThreadPoolExecutor for parallel ML predictions
- Use ThreadPoolExecutor for parallel metrics calculations
- Consider free-threaded Python 3.14 build for better CPU parallelism

## Free-Threaded Mode Status

**✅ ACTIVE** - Python 3.14.1 has been rebuilt with `--disable-gil` flag.

### Benefits (Now Active)
- ✅ True parallelism for CPU-bound tasks
- ✅ Better utilization of multi-core CPUs
- ✅ Faster ML predictions (can run in parallel)
- ✅ Tested: 3.71x speedup in parallel CPU-bound execution

### Known Limitations
- ⚠️ Some C extensions (pandas, h3) may temporarily enable GIL during module loading (expected and safe)
- ⚠️ TensorFlow still not available for Python 3.14
- ⚠️ psycopg2-binary requires PostgreSQL development libraries to build

### Verify Free-Threaded Mode

Check GIL status:
```bash
source venv-py314/bin/activate
python3 -c "import sys; print('GIL disabled:', not sys._is_gil_enabled())"
```

Run comprehensive test:
```bash
python3 test_free_threaded.py
```

## Next Steps

Free-threaded mode is now active! You can:
1. **Use ThreadPoolExecutor** for parallel ML predictions and metrics calculations
2. **Leverage true parallelism** for CPU-bound tasks in your code
3. **Monitor performance** - expect significant speedup for multi-threaded CPU workloads




