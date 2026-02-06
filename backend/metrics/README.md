# Metrics System - Single Source of Truth

This directory implements a centralized metrics system for the simulation, providing a single source of truth for all metrics. The system is designed to be maintainable, auditable, and consistent across different parts of the application.

## Architecture

The metrics system is structured as follows:

- **Registry**: A singleton registry that stores all metric definitions, current values, and history
- **Categories**: Standard metric categories and definitions
- **Core**: Core functionality for metrics management, including initialization and updates
- **Network**: Integration with the network mode metrics system
- **Adapters**: Compatibility layer for existing code

## Key Components

### `registry.py`

The metrics registry provides a central store for all metrics:

- **Registration**: Define metrics with metadata (description, unit, etc.)
- **Updates**: Record new metric values with timestamps
- **History**: Track historical values for each metric
- **Calculations**: Calculate derived metrics based on dependencies

### `categories.py`

Defines standard metric categories and individual metric definitions:

- **Categories**: Logical groupings like 'basic', 'rider', 'time', 'distance', etc.
- **Definitions**: Standard metrics with metadata and dependencies

### `core.py`

Core functionality for the metrics system:

- **Initialization**: Set up all standard metrics
- **Updates**: Collect and calculate all metrics from the simulation state
- **Formatting**: Format metrics for different consumers (UI, API, etc.)

### `network.py`

Integration with the network mode metrics system:

- **Mapping**: Maps central metrics to network metrics structure
- **Time Series**: Tracks metrics over time for visualization
- **Compatibility**: Ensures backward compatibility with the network mode dashboard

### `adapters.py`

Provides compatibility with legacy code:

- **Legacy Functions**: Implements functions with the same signatures as the original metrics system
- **Data Mapping**: Maps new metrics format to legacy format when needed

## Usage

### Basic Usage

```python
from backend.metrics import update_all_metrics, get_metric

# Update all metrics
update_all_metrics()

# Get a specific metric value
rider_utilization = get_metric('rider_utilization_rate')
```

### Network Metrics

```python
from backend.metrics import update_network_metrics, get_network_mode_metrics

# Update network metrics
network_metrics = update_network_metrics()

# Get network metrics for the dashboard
dashboard_data = get_network_mode_metrics()
```

### Legacy Code Support

```python
from backend.metrics import update_metrics

# Use the legacy function signature
metrics = update_metrics()
```

## Time Series Data

The system automatically tracks metrics over time for visualization and analysis. Time series data is collected every time metrics are updated and is available through the `get_network_mode_metrics()` function.

## Extending the System

### Adding a New Metric

1. Add the metric definition to `categories.py`:

```python
METRICS_DEFINITIONS = {
    # ...
    'my_new_metric': {
        'category': 'my_category',
        'description': 'Description of my new metric',
        'unit': 'units',
        'default_value': 0.0,
        'dependencies': ['metric1', 'metric2']  # Optional
    }
}
```

2. If the metric is derived from other metrics, add a calculator function in `core.py`:

```python
def _register_calculators(self):
    # ...
    self._registry._calculators['my_new_metric'] = lambda metric1, metric2: (
        calculation_logic_here(metric1, metric2)
    )
```

3. If it's a direct metric that needs to be collected from the simulation state, update the `update_all()` method in `core.py`:

```python
def update_all(self):
    # ...
    # Calculate the new metric
    new_metric_value = calculate_from_simulation_state()
    # Update the metric
    update_metric('my_new_metric', new_metric_value)
```

## Maintainability Guidelines

1. **Single Source of Truth**: Never define the same metric in multiple places
2. **Clear Ownership**: Each metric should have a clear owner in the code
3. **Documentation**: All metrics should have clear descriptions and units
4. **Testing**: Critical metrics should have automated tests
5. **Consistency**: Use consistent naming and unit conventions

## Integration with Legacy Systems

This metrics system has been designed to integrate seamlessly with the existing codebase:

1. **Legacy APIs**: The system provides the same function signatures as the original metrics code
2. **Network Mode**: The network metrics system is fully integrated through the `network.py` module
3. **Data Structures**: The system preserves all data structures needed by existing code

## System Critical Considerations

This metrics system is mission-critical. Changes should:

1. Maintain backward compatibility
2. Be thoroughly tested
3. Preserve data integrity
4. Maintain performance characteristics
5. Be reviewed by someone familiar with the metrics system 