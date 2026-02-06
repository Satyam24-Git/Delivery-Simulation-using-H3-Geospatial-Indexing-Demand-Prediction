# SimPy Simulation Memory Offloading Plan

## Current Memory Challenge

The simulation currently faces memory constraints as all data is stored in-memory:

1. **Order History**: Complete history of 40,000+ orders and their state changes
2. **Rider History**: Location and state history for all riders
3. **Metrics Data**: Accumulated metrics and statistics
4. **Network State**: Complete graph representation of the delivery network

As the simulation runs, memory usage grows continuously as new orders, rider movements, and metrics are accumulated. This leads to:
- Increased memory usage over time
- Risk of out-of-memory errors during long simulations
- Performance degradation due to large in-memory data structures

## Memory Offloading Strategy

We can implement a tiered storage approach that maintains recent/active data in memory while offloading historical data to disk:

### 1. Data Classification

Classify data into three tiers:
- **Hot Data**: Active orders, active riders, current metrics (stays in memory)
- **Warm Data**: Recently completed orders, rider history for last hour (in memory with periodic offloading)
- **Cold Data**: Older completed orders, historical rider data (stored on disk)

### 2. Disk Storage Design

#### File-based Storage
- **JSON Files**: Store completed orders and rider history in JSON files
  - Structure: `orders_TIMESTAMP.json`, `riders_TIMESTAMP.json`
  - Group data in time-based chunks (e.g., hourly files)

#### Database Approach
- **SQLite Database**: Lightweight, file-based database requiring no server
  - Tables: `orders`, `order_events`, `rider_locations`, `metrics_snapshots`
  - Indexes on time, order/rider IDs for efficient retrieval
  - Benefits: ACID compliance, SQL querying, smaller storage footprint

### 3. Implementation Plan

#### Phase 1: Data Offloading Framework

1. **Create Persistent Storage Manager**
   ```python
   class StorageManager:
       def __init__(self, simulation_id, storage_dir="./simulation_data"):
           self.simulation_id = simulation_id
           self.storage_dir = f"{storage_dir}/{simulation_id}"
           self.db_path = f"{self.storage_dir}/simulation.db"
           self.setup_storage()
           
       def setup_storage(self):
           # Create directories and initialize database if using SQLite
           
       def offload_orders(self, orders_to_offload):
           # Write orders to disk storage
           
       def offload_rider_data(self, rider_data_to_offload):
           # Write rider history to disk storage
           
       def load_orders(self, time_range=None, order_ids=None):
           # Load orders from disk based on criteria
           
       def load_rider_data(self, time_range=None, rider_ids=None):
           # Load rider data from disk based on criteria
   ```

2. **Modify Delivery State to Support Tiered Storage**
   ```python
   class DeliveryState:
       def __init__(self):
           # Existing initialization
           self.storage_manager = StorageManager(simulation_id=str(uuid.uuid4()))
           self.memory_threshold = 1000  # Max number of completed orders in memory
           
       def check_memory_threshold(self):
           """Check if memory threshold reached and offload if needed"""
           completed_orders = [o for o in self.orders.values() if o['status'] == 'completed']
           if len(completed_orders) > self.memory_threshold:
               # Find oldest completed orders to offload
               orders_to_offload = self._select_orders_to_offload(500)  # Offload in batches
               self.storage_manager.offload_orders(orders_to_offload)
               
               # Remove from memory but keep references
               self._remove_from_memory(orders_to_offload)
   ```

#### Phase 2: Data Access Layer

1. **Create Data Access Layer for Frontend Queries**
   ```python
   class DataAccessLayer:
       def __init__(self, delivery_state):
           self.delivery_state = delivery_state
           self.storage_manager = delivery_state.storage_manager
           
       def get_orders(self, start_time=None, end_time=None, status=None, limit=None):
           """Get orders matching criteria from both memory and disk"""
           # First get matching in-memory orders
           memory_orders = self._get_memory_orders(start_time, end_time, status)
           
           # Then check if we need to fetch from disk
           if start_time and self._needs_disk_access(start_time):
               disk_orders = self.storage_manager.load_orders(
                   time_range=(start_time, end_time),
                   status=status
               )
               return self._merge_and_limit_results(memory_orders, disk_orders, limit)
           
           return memory_orders[:limit] if limit else memory_orders
   ```

2. **Modify Socket API to Use Data Access Layer**
   ```python
   # In backend/socket.py
   @socketio.on('get_orders')
   def handle_get_orders(data):
       # Create data access layer if not exists
       if not hasattr(delivery_state, 'data_access'):
           delivery_state.data_access = DataAccessLayer(delivery_state)
           
       # Use data access layer to get orders
       orders = delivery_state.data_access.get_orders(
           start_time=data.get('start_time'),
           end_time=data.get('end_time'),
           status=data.get('status'),
           limit=data.get('limit', 1000)
       )
       
       return orders
   ```

#### Phase 3: Background Processing

1. **Implement Background Offloading Thread**
   ```python
   class BackgroundOffloader:
       def __init__(self, delivery_state):
           self.delivery_state = delivery_state
           self.running = False
           self.thread = None
           
       def start(self):
           self.running = True
           self.thread = threading.Thread(target=self._offload_loop)
           self.thread.daemon = True
           self.thread.start()
           
       def stop(self):
           self.running = False
           if self.thread:
               self.thread.join(timeout=5)
               
       def _offload_loop(self):
           while self.running:
               # Check memory thresholds and offload if needed
               self.delivery_state.check_memory_threshold()
               # Offload rider history if needed
               self._check_rider_history()
               # Sleep to avoid thrashing
               time.sleep(10)
   ```

2. **Add Configuration Options for Memory Management**
   ```python
   # In config.py
   MEMORY_MANAGEMENT = {
       'enabled': True,
       'max_orders_in_memory': 5000,
       'max_rider_history_points': 10000,
       'offload_batch_size': 500,
       'check_interval_seconds': 10,
       'storage_type': 'sqlite',  # or 'json'
       'storage_dir': './simulation_data'
   }
   ```

### 4. Frontend Integration

1. **Update Frontend API Calls**
   - Modify frontend to handle paginated data loading
   - Implement "load more" functionality for historical data
   - Add time range selectors for data filtering

2. **Add Loading Indicators**
   - Show loading state when retrieving disk-based data
   - Implement progressive loading for large datasets

3. **Optimize Data Transfer**
   - Compress responses for large historical datasets
   - Implement data transformations on the server side

### 5. Performance Considerations

1. **Asynchronous Disk Operations**
   - Use background threads for disk I/O
   - Implement write batching to minimize I/O operations

2. **Caching Layer**
   - Add LRU cache for frequently accessed historical data
   - Preload data based on predicted user queries

3. **Data Compression**
   - Compress archived data to reduce disk usage
   - Consider columnar storage formats for analytical queries

4. **Incremental Updates**
   - Send only delta updates to frontend when possible
   - Maintain last-accessed timestamps to optimize loading

## Implementation Timeline

### Week 1: Framework Development
- Develop StorageManager class
- Implement basic offloading mechanism
- Add SQLite integration

### Week 2: Data Access Integration
- Create DataAccessLayer
- Modify API endpoints to use tiered storage
- Implement basic data retrieval from disk

### Week 3: Frontend Integration
- Update frontend to handle paginated data
- Add loading indicators and time filters
- Test with large datasets

### Week 4: Optimization
- Performance testing with full-scale simulation
- Optimize query patterns and indexing
- Add compression and caching

## Expected Benefits

1. **Reduced Memory Usage**
   - Keep only active data in memory
   - Scale to much larger simulations without memory issues

2. **Improved Stability**
   - Eliminate out-of-memory crashes
   - Ensure consistent performance during long runs

3. **Enhanced Data Analysis**
   - Retain complete historical data for analysis
   - Support post-simulation data exploration

4. **Simulation Performance**
   - Reduce garbage collection overhead
   - Maintain fast access to active data

## Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Disk I/O bottlenecks | Slower simulation | Background thread with batching, SSD storage |
| Data retrieval latency | Frontend responsiveness | Caching, preloading, progressive loading |
| Data consistency issues | Incorrect visualization | ACID transactions, atomic file operations |
| Increased complexity | Maintenance burden | Clear abstraction layers, comprehensive documentation |

## Monitoring and Validation

- Add memory usage tracking to simulation dashboard
- Implement metrics for disk I/O operations
- Track data retrieval times
- Compare performance with and without disk offloading

This memory offloading plan provides a comprehensive approach to maintaining full simulation history while managing memory constraints. By implementing a tiered storage system with efficient data access patterns, the simulation can scale to handle much larger datasets while still providing the frontend with complete historical data for visualization and analysis. 