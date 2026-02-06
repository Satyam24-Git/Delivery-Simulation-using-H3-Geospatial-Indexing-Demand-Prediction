# SimPy Delivery Simulation API Documentation

## 1. HTTP API Endpoints

### GET `/`
- **Description**: Serves the main application page
- **Response**: HTML page (simple_delivery.html)

### GET `/export-excel`
- **Description**: Exports simulation data to Excel
- **Parameters**:
  - `auto` (query, optional): Set to "true" for automatic download
- **Response**: Excel file download
- **Example**: `/export-excel?auto=true`

### GET `/api/metrics`
- **Description**: Retrieves current simulation metrics
- **Response**: JSON object containing metrics data
  ```json
  {
    "rider_efficiency": { ... },
    "order_metrics": { ... },
    "time_metrics": { ... },
    "distance_metrics": { ... },
    "financial_metrics": { ... }
  }
  ```

### GET `/api/metrics/comparison`
- **Description**: Retrieves comparative metrics between simulation runs
- **Response**: JSON object with comparison data
  ```json
  {
    "current": { ... },
    "previous": { ... },
    "percentage_changes": { ... }
  }
  ```

### GET `/api/metrics/export`
- **Description**: Exports metrics data in JSON format
- **Response**: JSON file with all metrics data

### GET/POST `/api/metrics/config`
- **Description**: Gets or updates metrics configuration
- **Request** (POST): JSON object with configuration settings
- **Response**: Current configuration as JSON

### GET `/api/metrics/network`
- **Description**: Gets network-specific metrics
- **Response**: JSON object with network mode metrics

### GET `/api/metrics/refresh`
- **Description**: Triggers metrics recalculation
- **Response**: Status indicator
  ```json
  { "success": true, "message": "Metrics refreshed" }
  ```

## 2. WebSocket Events (Server to Client)

### `rider_update`
- **Description**: Updates rider position, status, and information
- **Payload**:
  ```json
  {
    "rider_id": "R123",
    "lat": 12.9716,
    "lon": 77.5946,
    "status": "busy",
    "task": "Moving to pickup for order O123",
    "phase": "ASSIGNED",
    "current_order": "O123",
    "current_speed": 15.5,
    "avg_speed": 18.2,
    "logged_time": 3600,
    "earnings_total": 350.5,
    "earnings_per_order": 87.6
  }
  ```

### `simulation_time_update`
- **Description**: Updates the simulation clock
- **Payload**:
  ```json
  {
    "timestamp": "2023-05-15 14:30:00",
    "end_time": "2023-05-15 18:00:00"
  }
  ```

### `new_order`
- **Description**: Notifies of a new order in the system
- **Payload**:
  ```json
  {
    "id": "O123",
    "pickup_lat": 12.9716,
    "pickup_lon": 77.5946,
    "dropoff_lat": 12.9352,
    "dropoff_lon": 77.6245,
    "timestamp": "2023-05-15 14:30:00",
    "status": "active",
    "assigned_to": null,
    "platform": "food",
    "creation_time": "2023-05-15 14:30:00"
  }
  ```

### `order_completed`
- **Description**: Notifies when an order is completed
- **Payload**:
  ```json
  {
    "order_id": "O123",
    "timestamp": "2023-05-15 15:15:00",
    "rider_id": "R456",
    "earnings": 75.5,
    "first_mile_distance": 2.3,
    "last_mile_distance": 1.8,
    "total_distance": 4.1
  }
  ```

### `order_update`
- **Description**: Updates order information
- **Payload**:
  ```json
  {
    "order_id": "O123",
    "assigned_to": "R456",
    "status": "in_progress",
    "first_mile_distance": 2.3,
    "last_mile_distance": 1.8,
    "total_distance": 4.1,
    "earnings": 75.5
  }
  ```

### `new_route`
- **Description**: Creates a new route for visualization
- **Payload**:
  ```json
  {
    "route_id": "R123_O456_1621345678",
    "coordinates": [[12.9716, 77.5946], [12.9634, 77.6088], [12.9352, 77.6245]],
    "rider_id": "R123",
    "status": "moving_to_pickup",
    "route_type": "pickup"
  }
  ```

### `remove_route`
- **Description**: Removes a route from visualization
- **Payload**: 
  ```json
  { "route_id": "R123_O456_1621345678" }
  ```

### `dark_stores`
- **Description**: Updates all dark store information
- **Payload**: Array of dark store objects
  ```json
  [
    {
      "id": "DS1",
      "lat": 12.9716,
      "lon": 77.5946,
      "name": "Indiranagar Store",
      "queue_length": 5,
      "utilization": 0.8
    },
    ...
  ]
  ```

### `new_darkstore`
- **Description**: Adds a new dark store
- **Payload**: Dark store object (as above)

### `darkstore_stats_update`
- **Description**: Updates dark store statistics
- **Payload**:
  ```json
  {
    "store_id": "DS1",
    "stats": {
      "orders_processed": 150,
      "average_wait_time": 300
    }
  }
  ```

### `darkstore_queue_update`
- **Description**: Updates dark store queue information
- **Payload**:
  ```json
  {
    "store_id": "DS1",
    "queue_length": 8,
    "utilization": 0.85
  }
  ```

### `darkstore_forecast_update`
- **Description**: Updates dark store demand forecast
- **Payload**:
  ```json
  {
    "store_id": "DS1",
    "hourly_demand": [10, 15, 20, 18, 12],
    "max_queue_length": 25,
    "current_demand": 15
  }
  ```

### `darkstore_rider_count_update`
- **Description**: Updates rider count at dark store
- **Payload**:
  ```json
  {
    "store_id": "DS1",
    "count": 12
  }
  ```

### `simulation_started`
- **Description**: Notifies that simulation has started
- **Payload**: Empty object `{}`

### `simulation_paused`
- **Description**: Notifies that simulation has paused
- **Payload**: Empty object `{}`

### `simulation_resumed`
- **Description**: Notifies that simulation has resumed
- **Payload**: Empty object `{}`

### `simulation_error`
- **Description**: Notifies of simulation error
- **Payload**:
  ```json
  { "error": "Error message" }
  ```

### `mode_updated`
- **Description**: Notifies of simulation mode change
- **Payload**:
  ```json
  { "mode": "network" }
  ```

### `speed_updated`
- **Description**: Notifies of simulation speed change
- **Payload**:
  ```json
  { "speed": 2.5 }
  ```

### `metrics_update`
- **Description**: Updates metrics display
- **Payload**: Object with metrics data
  ```json
  {
    "total_orders": 250,
    "completed_orders": 180,
    "active_riders": 45,
    "available_riders": 20,
    "rider_stats": { ... }
  }
  ```

### `network_mode_metrics_update`
- **Description**: Provides detailed network mode metrics
- **Payload**:
  ```json
  {
    "metrics": {
      "rider_efficiency": { ... },
      "time_metrics": { ... },
      "distance_metrics": { ... }
    },
    "time_series": {
      "rider_count": { ... },
      "order_rate": { ... }
    }
  }
  ```

### `download_excel`
- **Description**: Triggers automatic Excel download
- **Payload**:
  ```json
  {
    "url": "/export-excel?auto=true",
    "filename": "simulation_data_20230515_143000.xlsx"
  }
  ```

## 3. WebSocket Commands (Client to Server)

### `set_mode`
- **Description**: Sets simulation mode
- **Parameters**:
  - `mode`: String, either "network" or "fleet"
- **Example**:
  ```javascript
  socket.emit('set_mode', { mode: 'network' });
  ```

### `set_platforms`
- **Description**: Sets platform selection for fleet mode
- **Parameters**:
  - `platforms`: String, comma-separated platform names
- **Example**:
  ```javascript
  socket.emit('set_platforms', 'food,qc');
  ```

### `get_simulation_state`
- **Description**: Requests current simulation state
- **Parameters**: None
- **Example**:
  ```javascript
  socket.emit('get_simulation_state', (state) => {
    console.log('Simulation state:', state);
  });
  ```

### `start_simulation`
- **Description**: Starts the simulation
- **Parameters**: None
- **Example**:
  ```javascript
  socket.emit('start_simulation');
  ```

### `stop_simulation`
- **Description**: Stops the simulation
- **Parameters**: None
- **Example**:
  ```javascript
  socket.emit('stop_simulation');
  ```

### `pause_simulation`
- **Description**: Pauses the simulation
- **Parameters**: None
- **Example**:
  ```javascript
  socket.emit('pause_simulation');
  ```

### `resume_simulation`
- **Description**: Resumes the simulation
- **Parameters**: None
- **Example**:
  ```javascript
  socket.emit('resume_simulation');
  ```

### `set_speed`
- **Description**: Sets simulation speed
- **Parameters**:
  - `speed`: Number, simulation speed multiplier
- **Example**:
  ```javascript
  socket.emit('set_speed', 2.5);
  ```

### `get_predicted_hotspots`
- **Description**: Requests predicted hotspot data
- **Parameters**: None
- **Example**:
  ```javascript
  socket.emit('get_predicted_hotspots');
  ```

### `get_network_metrics`
- **Description**: Requests network metrics data
- **Parameters**: None
- **Example**:
  ```javascript
  socket.emit('get_network_metrics');
  ```

## 4. Frontend Integration

### Connecting to WebSocket
```javascript
const socket = io({
    reconnection: true,
    reconnectionAttempts: Infinity,
    reconnectionDelay: 1000,
    reconnectionDelayMax: 5000,
    timeout: 20000,
    pingTimeout: 60000,
    pingInterval: 25000,
    forceNew: false,
    transports: ['websocket', 'polling'],
    upgrade: true,
    autoConnect: true
});
```

### Handling Rider Updates
```javascript
socket.on('rider_update', (data) => {
    // Update rider marker on map
    updateRiderMarker(data.rider_id, data.lat, data.lon, data.status);
    
    // Update rider information in sidebar
    updateRiderInfo(data);
});
```

### Starting the Simulation
```javascript
document.getElementById('startButton').addEventListener('click', () => {
    if (!simulationRunning) {
        socket.emit('start_simulation');
    } else if (simulationPaused) {
        socket.emit('resume_simulation');
    } else {
        socket.emit('pause_simulation');
    }
});
```

### Exporting Excel Data
```javascript
document.getElementById('exportExcelBtn').addEventListener('click', () => {
    // Create download link
    const link = document.createElement('a');
    link.href = '/export-excel';
    link.download = 'simulation_data.xlsx';
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
});
```

### Getting Metrics
```javascript
fetch('/api/metrics')
    .then(response => response.json())
    .then(data => {
        updateMetricsDisplay(data);
    })
    .catch(err => {
        console.error("Error fetching metrics:", err);
    });
``` 