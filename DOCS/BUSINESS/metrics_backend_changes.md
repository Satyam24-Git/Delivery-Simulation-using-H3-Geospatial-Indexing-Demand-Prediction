# Network Mode Metrics Backend Implementation

This document outlines the specific implementation changes required in the backend to enhance our metrics tracking capability to support our optimization hypotheses.

## Changes to `metrics.py`

### 1. Add New Metrics Calculations

```python
# Add to existing update_metrics() function

# Rider efficiency metrics
total_active_time = 0.0
total_rider_time = 0.0
for rider_id, stats in metrics['rider_stats'].items():
    # Extract rider active time (when handling orders or repositioning)
    rider_data = riders.get(rider_id, {})
    active_time = stats.get('active_time', 0.0)
    total_time = stats.get('total_time', 0.0)  # Time since rider creation
    
    # Add to running totals
    total_active_time += active_time
    total_rider_time += total_time
    
    # Calculate individual rider utilization
    if total_time > 0:
        stats['utilization_rate'] = (active_time / total_time) * 100.0
    else:
        stats['utilization_rate'] = 0.0

# Calculate overall rider utilization
if total_rider_time > 0:
    metrics['rider_utilization_rate'] = (total_active_time / total_rider_time) * 100.0
else:
    metrics['rider_utilization_rate'] = 0.0

# Calculate empty miles per order
if metrics['completed_orders'] > 0:
    metrics['empty_miles_per_order'] = total_empty / metrics['completed_orders']
else:
    metrics['empty_miles_per_order'] = 0.0

# Calculate earnings per hour
total_earnings = sum(stats.get('total_earnings', 0.0) for stats in metrics['rider_stats'].values())
total_hours = total_rider_time / 3600  # Convert seconds to hours
if total_hours > 0:
    metrics['earnings_per_hour'] = total_earnings / total_hours
else:
    metrics['earnings_per_hour'] = 0.0

# Calculate percentage of total distance that is empty miles
total_distance = total_first + total_last + total_empty
if total_distance > 0:
    metrics['empty_miles_percentage'] = (total_empty / total_distance) * 100.0
else:
    metrics['empty_miles_percentage'] = 0.0

# SLA performance metrics
orders_within_pickup_sla = 0
orders_within_delivery_sla = 0
total_pickup_wait_time = 0.0
total_delivery_time = 0.0

for order_id, order in orders.items():
    if order.get('status') == 'completed':
        # Pickup SLA
        if order.get('pickup_sla_met', False):
            orders_within_pickup_sla += 1
        
        # Delivery SLA
        if order.get('delivery_sla_met', False):
            orders_within_delivery_sla += 1
        
        # Wait times
        pickup_wait_time = order.get('pickup_wait_time', 0.0)
        total_pickup_wait_time += pickup_wait_time
        
        # Total delivery time
        creation_time = order.get('created_time', 0.0)
        completion_time = order.get('completed_time', 0.0)
        if completion_time > creation_time:
            delivery_time = completion_time - creation_time
            total_delivery_time += delivery_time

# Calculate SLA percentages
if metrics['completed_orders'] > 0:
    metrics['pickup_sla_percentage'] = (orders_within_pickup_sla / metrics['completed_orders']) * 100.0
    metrics['delivery_sla_percentage'] = (orders_within_delivery_sla / metrics['completed_orders']) * 100.0
    metrics['avg_pickup_wait_time'] = total_pickup_wait_time / metrics['completed_orders']
    metrics['avg_delivery_time'] = total_delivery_time / metrics['completed_orders']
else:
    metrics['pickup_sla_percentage'] = 0.0
    metrics['delivery_sla_percentage'] = 0.0
    metrics['avg_pickup_wait_time'] = 0.0
    metrics['avg_delivery_time'] = 0.0

# Darkstore metrics
darkstore_coverage = {}
darkstore_queue_length = {}
total_darkstore_wait_time = 0.0
darkstore_visits = 0

for darkstore_id, darkstore in delivery_state.darkstores.items():
    # Count riders at each darkstore
    riders_at_darkstore = [r for r in riders.values() if 
                          r.get('at_darkstore') == darkstore_id or
                          r.get('target_darkstore') == darkstore_id]
    
    darkstore_coverage[darkstore_id] = len(riders_at_darkstore)
    
    # Get queue length
    queue = darkstore.get('queue', [])
    darkstore_queue_length[darkstore_id] = len(queue)
    
    # Accumulate wait times
    for rider_id in queue:
        rider_stats = metrics['rider_stats'].get(rider_id, {})
        darkstore_wait_time = rider_stats.get('darkstore_wait_time', 0.0)
        total_darkstore_wait_time += darkstore_wait_time
        darkstore_visits += 1

# Calculate darkstore metrics
metrics['darkstore_coverage'] = darkstore_coverage
metrics['darkstore_queue_length'] = darkstore_queue_length
if darkstore_visits > 0:
    metrics['avg_darkstore_wait_time'] = total_darkstore_wait_time / darkstore_visits
else:
    metrics['avg_darkstore_wait_time'] = 0.0

# Add total riders created count
metrics['total_riders_created'] = delivery_state.total_riders_created

# Calculate total payments
metrics['total_payments'] = total_earnings
```

### 2. Enhance Rider Stats Tracking

```python
# Add to rider.py when a rider changes state

def update_rider_stats(rider_id, new_status, env):
    """Update rider stats when state changes."""
    
    # Get the current time from the SimPy environment
    current_time = env.now
    
    # Get rider stats from metrics
    rider_stats = delivery_state.metrics['rider_stats'].get(rider_id, {})
    
    # If this is a new rider, initialize stats
    if not rider_stats:
        rider_stats = {
            'created_time': current_time,
            'total_time': 0.0,
            'active_time': 0.0,
            'idle_time': 0.0,
            'state_transitions': [],
            'last_state_change_time': current_time,
            'current_state': new_status,
            'states': {
                'available': 0.0,
                'assigned': 0.0,
                'enroute_to_pickup': 0.0,
                'at_pickup': 0.0,
                'enroute_to_dropoff': 0.0,
                'repositioning': 0.0
            }
        }
    else:
        # Calculate time spent in previous state
        time_in_state = current_time - rider_stats.get('last_state_change_time', current_time)
        prev_state = rider_stats.get('current_state', 'available')
        
        # Update time in the previous state
        if prev_state in rider_stats['states']:
            rider_stats['states'][prev_state] += time_in_state
        
        # Update active time if the rider was doing something productive
        if prev_state != 'available' or rider_stats.get('repositioning', False):
            rider_stats['active_time'] += time_in_state
        else:
            rider_stats['idle_time'] += time_in_state
        
        # Record state transition
        rider_stats['state_transitions'].append({
            'from_state': prev_state,
            'to_state': new_status,
            'time': current_time,
            'duration': time_in_state
        })
        
        # Update current state information
        rider_stats['current_state'] = new_status
        rider_stats['last_state_change_time'] = current_time
    
    # Update total time
    rider_stats['total_time'] = current_time - rider_stats.get('created_time', current_time)
    
    # Save updated stats
    delivery_state.metrics['rider_stats'][rider_id] = rider_stats
```

### 3. Add A/B Testing Framework

```python
# Add to metrics.py

def calculate_percentage_change(network_value, fleet_value):
    """Calculate percentage change from fleet to network mode."""
    if fleet_value == 0:
        return 0.0  # Avoid division by zero
    
    return ((network_value - fleet_value) / fleet_value) * 100.0

def calculate_hypothesis_metrics():
    """Calculate metrics related to our optimization hypotheses."""
    
    # Ensure both mode metrics exist
    if not (delivery_state.fleet_food_metrics and delivery_state.network_food_metrics):
        return None
    
    # Get values for comparison
    fleet_rider_count = delivery_state.fleet_food_metrics.get('total_riders_created', 0)
    network_rider_count = delivery_state.network_food_metrics.get('total_riders_created', 0)
    
    fleet_empty_miles_per_order = 0.0
    if delivery_state.fleet_food_metrics.get('completed_orders', 0) > 0:
        fleet_empty_miles_per_order = delivery_state.fleet_food_metrics.get('total_empty_miles', 0) / delivery_state.fleet_food_metrics.get('completed_orders', 1)
    
    network_empty_miles_per_order = 0.0
    if delivery_state.network_food_metrics.get('completed_orders', 0) > 0:
        network_empty_miles_per_order = delivery_state.network_food_metrics.get('total_empty_miles', 0) / delivery_state.network_food_metrics.get('completed_orders', 1)
    
    fleet_earnings_per_hour = delivery_state.fleet_food_metrics.get('earnings_per_hour', 0)
    network_earnings_per_hour = delivery_state.network_food_metrics.get('earnings_per_hour', 0)
    
    # Calculate percentage changes
    rider_count_change = calculate_percentage_change(network_rider_count, fleet_rider_count)
    empty_miles_change = calculate_percentage_change(network_empty_miles_per_order, fleet_empty_miles_per_order)
    earnings_change = calculate_percentage_change(network_earnings_per_hour, fleet_earnings_per_hour)
    
    # Create hypothesis metrics object
    hypothesis_metrics = {
        'rider_count': {
            'fleet': fleet_rider_count,
            'network': network_rider_count,
            'change_pct': rider_count_change,
            'target_pct': -25.0,  # Negative because we want a reduction
            'progress_pct': min(100, abs(rider_count_change) / 25.0 * 100) if rider_count_change < 0 else 0.0
        },
        'empty_miles_per_order': {
            'fleet': fleet_empty_miles_per_order,
            'network': network_empty_miles_per_order,
            'change_pct': empty_miles_change,
            'target_pct': -30.0,  # Negative because we want a reduction
            'progress_pct': min(100, abs(empty_miles_change) / 30.0 * 100) if empty_miles_change < 0 else 0.0
        },
        'earnings_per_hour': {
            'fleet': fleet_earnings_per_hour,
            'network': network_earnings_per_hour,
            'change_pct': earnings_change,
            'target_pct': 20.0,  # Positive because we want an increase
            'progress_pct': min(100, earnings_change / 20.0 * 100) if earnings_change > 0 else 0.0
        }
    }
    
    return hypothesis_metrics

def send_hypothesis_metrics():
    """Send hypothesis metrics to frontend."""
    hypothesis_metrics = calculate_hypothesis_metrics()
    if hypothesis_metrics:
        socketio.emit('hypothesis_metrics', hypothesis_metrics)
```

### 4. Update WebSocket Events

```python
# Enhance existing socketio.emit in update_metrics function

socketio.emit('metrics_update', {
    'total_orders': metrics['total_orders'],
    'completed_orders': metrics['completed_orders'],
    'active_riders': metrics['active_riders'],
    'available_riders': metrics['available_riders'],
    'idle_riders': metrics['idle_riders'],
    'total_riders_created': metrics['total_riders_created'],
    'avg_orders_per_rider': metrics['avg_orders_per_rider'],
    'avg_first_mile': metrics['avg_first_mile'],
    'avg_last_mile': metrics['avg_last_mile'],
    'avg_empty_mile': metrics['avg_empty_mile'],
    'empty_miles_per_order': metrics['empty_miles_per_order'],
    'empty_miles_percentage': metrics['empty_miles_percentage'],
    'avg_rider_earnings': metrics['avg_rider_earnings'],
    'earnings_per_hour': metrics['earnings_per_hour'],
    'total_payments': metrics['total_payments'],
    'rider_utilization_rate': metrics['rider_utilization_rate'],
    'pickup_sla_percentage': metrics['pickup_sla_percentage'],
    'delivery_sla_percentage': metrics['delivery_sla_percentage'],
    'avg_pickup_wait_time': metrics['avg_pickup_wait_time'],
    'avg_delivery_time': metrics['avg_delivery_time'],
    'rider_stats': metrics['rider_stats'],
    'platform_stats': metrics['platform_stats'],
    'darkstore_coverage': metrics['darkstore_coverage'],
    'darkstore_queue_length': metrics['darkstore_queue_length'],
    'avg_darkstore_wait_time': metrics['avg_darkstore_wait_time']
})
```

## Changes to `server.py`

### 1. Add New API Endpoints

```python
# Add to server.py

@app.route('/api/metrics', methods=['GET'])
def get_metrics():
    """Get current metrics."""
    return jsonify(delivery_state.metrics)

@app.route('/api/metrics/comparison', methods=['GET'])
def get_metrics_comparison():
    """Get A/B test comparison metrics."""
    hypothesis_metrics = calculate_hypothesis_metrics()
    if hypothesis_metrics:
        return jsonify(hypothesis_metrics)
    else:
        return jsonify({'error': 'Comparison metrics not available'}), 404

@app.route('/api/metrics/export', methods=['GET'])
def export_metrics():
    """Export metrics as JSON."""
    data = {
        'timestamp': datetime.now().isoformat(),
        'current_metrics': delivery_state.metrics,
        'fleet_metrics': delivery_state.fleet_food_metrics,
        'network_metrics': delivery_state.network_food_metrics,
        'hypothesis_metrics': calculate_hypothesis_metrics()
    }
    return jsonify(data)
```

### 2. Enhance Simulation Configuration

```python
# Add to server.py configuration handling

@app.route('/api/config/metrics', methods=['POST'])
def configure_metrics():
    """Configure metrics collection."""
    data = request.json
    delivery_state.metrics_config = data
    return jsonify({'success': True})
```

## Changes to Track Distance More Accurately

### 1. Enhance `rider.py` to Track Repositioning Distance

```python
# Add to rider.py when calculating repositioning distance

def update_repositioning_distance(rider_id, distance):
    """Update repositioning distance in rider stats."""
    if rider_id not in delivery_state.metrics['rider_stats']:
        delivery_state.metrics['rider_stats'][rider_id] = {}
    
    stats = delivery_state.metrics['rider_stats'][rider_id]
    repositioning_distance = stats.get('repositioning_distance', 0.0)
    stats['repositioning_distance'] = repositioning_distance + distance
    
    # Also update empty miles since repositioning is empty
    empty_mile_total = stats.get('empty_mile_total', 0.0)
    stats['empty_mile_total'] = empty_mile_total + distance
    
    # Update delivery state
    delivery_state.metrics['rider_stats'][rider_id] = stats
```

### 2. Enhance Earnings Calculation in `rider.py`

```python
# NOTE: This example is outdated. All earnings calculations should now use the earnings.py module
# which serves as the single source of truth for all earnings calculations.

# To calculate earnings for an order, use:
from .earnings import calculate_actual_order_earnings

# Example usage:
earnings = calculate_actual_order_earnings(
    pickup_distance,
    delivery_distance,
    platform,
    tips=0.0,
    weather_condition=None,
    is_peak=None,
    is_late_night=None
)

# To update a rider's earnings:
from .earnings import update_rider_earnings

update_rider_earnings(rider_id, additional_earnings)

# To get a rider's current earnings:
from .earnings import get_rider_earnings

total_earnings = get_rider_earnings(rider_id)
```

## Performance Optimization Considerations

### 1. Efficient Data Storage

```python
# Add to metrics initialization in delivery_state.py

def initialize_metrics():
    """Initialize metrics structures efficiently."""
    metrics = {
        # Core metrics
        'total_orders': 0,
        'completed_orders': 0,
        'active_riders': 0,
        'available_riders': 0,
        'idle_riders': 0,
        'total_riders_created': 0,
        
        # Distance metrics
        'avg_first_mile': 0.0,
        'avg_last_mile': 0.0,
        'avg_empty_mile': 0.0,
        'empty_miles_per_order': 0.0,
        'empty_miles_percentage': 0.0,
        
        # Financial metrics
        'avg_rider_earnings': 0.0,
        'earnings_per_hour': 0.0,
        'total_payments': 0.0,
        
        # Efficiency metrics
        'avg_orders_per_rider': 0.0,
        'rider_utilization_rate': 0.0,
        
        # SLA metrics
        'pickup_sla_percentage': 0.0,
        'delivery_sla_percentage': 0.0,
        'avg_pickup_wait_time': 0.0,
        'avg_delivery_time': 0.0,
        
        # Detailed stats collections
        'rider_stats': {},
        'platform_stats': {},
        'darkstore_coverage': {},
        'darkstore_queue_length': {},
        'avg_darkstore_wait_time': 0.0,
        
        # Snapshots for trend analysis
        'snapshots': [],
        'snapshot_interval': 300  # Take snapshot every 5 minutes
    }
    
    # Use more memory-efficient data structure for high-volume data
    metrics['rider_state_history'] = {}  # Sparse representation of state history
    
    return metrics
```

### 2. Incremental Metrics Calculation

```python
# Add incremental calculation to metrics.py

def update_metrics_incrementally(event_type, data):
    """Update metrics incrementally based on events."""
    metrics = delivery_state.metrics
    
    if event_type == 'order_created':
        metrics['total_orders'] += 1
        
        # Update platform stats
        platform = data.get('platform', 'unknown')
        if platform not in metrics['platform_stats']:
            metrics['platform_stats'][platform] = {
                'total_orders': 0,
                'completed_orders': 0,
                'total_riders': 0,
                'active_riders': 0,
                'available_riders': 0
            }
        metrics['platform_stats'][platform]['total_orders'] += 1
    
    elif event_type == 'order_completed':
        metrics['completed_orders'] += 1
        
        # Update platform stats
        platform = data.get('platform', 'unknown')
        if platform in metrics['platform_stats']:
            metrics['platform_stats'][platform]['completed_orders'] += 1
        
        # Update SLA metrics
        if data.get('pickup_sla_met', False):
            metrics['pickup_sla_count'] = metrics.get('pickup_sla_count', 0) + 1
        
        if data.get('delivery_sla_met', False):
            metrics['delivery_sla_count'] = metrics.get('delivery_sla_count', 0) + 1
        
        # Recalculate SLA percentages
        if metrics['completed_orders'] > 0:
            metrics['pickup_sla_percentage'] = (metrics.get('pickup_sla_count', 0) / metrics['completed_orders']) * 100.0
            metrics['delivery_sla_percentage'] = (metrics.get('delivery_sla_count', 0) / metrics['completed_orders']) * 100.0
    
    # Similar handlers for rider state changes, distance updates, etc.
```

## Testing and Validation

### 1. Unit Tests for Metrics Calculation

```python
# Add to tests directory

# test_metrics.py

import unittest
from datetime import datetime
from backend.metrics import calculate_percentage_change, calculate_hypothesis_metrics

class TestMetrics(unittest.TestCase):
    def test_percentage_change(self):
        # Test percentage change calculation
        self.assertEqual(calculate_percentage_change(100, 80), 25.0)
        self.assertEqual(calculate_percentage_change(80, 100), -20.0)
        self.assertEqual(calculate_percentage_change(100, 0), 0.0)  # Should handle division by zero
    
    def test_hypothesis_metrics(self):
        # Create mock metrics data
        from backend.delivery_state import delivery_state
        
        delivery_state.fleet_food_metrics = {
            'total_riders_created': 100,
            'total_empty_miles': 1000,
            'completed_orders': 500,
            'earnings_per_hour': 200
        }
        
        delivery_state.network_food_metrics = {
            'total_riders_created': 75,
            'total_empty_miles': 600,
            'completed_orders': 500,
            'earnings_per_hour': 240
        }
        
        # Calculate hypothesis metrics
        hypothesis_metrics = calculate_hypothesis_metrics()
        
        # Check rider count reduction (25%)
        self.assertEqual(hypothesis_metrics['rider_count']['change_pct'], -25.0)
        self.assertEqual(hypothesis_metrics['rider_count']['progress_pct'], 100.0)
        
        # Check empty miles reduction (40%)
        self.assertEqual(hypothesis_metrics['empty_miles_per_order']['change_pct'], -40.0)
        self.assertEqual(hypothesis_metrics['empty_miles_per_order']['progress_pct'], 100.0)
        
        # Check earnings increase (20%)
        self.assertEqual(hypothesis_metrics['earnings_per_hour']['change_pct'], 20.0)
        self.assertEqual(hypothesis_metrics['earnings_per_hour']['progress_pct'], 100.0)
```

### 2. Simulation Speed Invariance Tests

```python
# Add to tests directory

# test_speed_invariance.py

import unittest
import time
from backend.metrics import update_metrics
from backend.delivery_state import delivery_state
from backend.simulation import run_simulation

class TestSpeedInvariance(unittest.TestCase):
    def setUp(self):
        # Reset delivery state between tests
        delivery_state.reset()
    
    def test_metrics_speed_invariance(self):
        # Run simulation at 1x speed
        delivery_state.simulation_speed = 1.0
        run_simulation(duration=3600, seed=42)  # 1 hour simulation with fixed seed
        metrics_1x = delivery_state.metrics.copy()
        
        # Reset and run at 5x speed
        delivery_state.reset()
        delivery_state.simulation_speed = 5.0
        run_simulation(duration=3600, seed=42)  # Same duration and seed
        metrics_5x = delivery_state.metrics.copy()
        
        # Reset and run at 20x speed
        delivery_state.reset()
        delivery_state.simulation_speed = 20.0
        run_simulation(duration=3600, seed=42)  # Same duration and seed
        metrics_20x = delivery_state.metrics.copy()
        
        # Compare key metrics
        self.assertEqual(metrics_1x['total_riders_created'], metrics_5x['total_riders_created'])
        self.assertEqual(metrics_1x['total_riders_created'], metrics_20x['total_riders_created'])
        
        self.assertAlmostEqual(metrics_1x['avg_empty_mile'], metrics_5x['avg_empty_mile'], places=1)
        self.assertAlmostEqual(metrics_1x['avg_empty_mile'], metrics_20x['avg_empty_mile'], places=1)
        
        self.assertAlmostEqual(metrics_1x['earnings_per_hour'], metrics_5x['earnings_per_hour'], places=1)
        self.assertAlmostEqual(metrics_1x['earnings_per_hour'], metrics_20x['earnings_per_hour'], places=1)
```

## Next Steps

1. Implement backend changes as outlined above
2. Create unit tests for all new metrics functionality
3. Test simulation speed invariance for all metrics
4. Update frontend to consume new metrics
5. Validate metrics against baseline from fleet mode 