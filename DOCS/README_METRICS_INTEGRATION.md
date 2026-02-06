# Metrics Integration Guide

## Network Metrics Integration

The system now has a single source of truth for all metrics. This document explains how the network mode metrics have been integrated with the central metrics system.

## Architecture Overview

Before:
```
metrics.py <---> network_mode_metrics.py
    |               |
    v               v
delivery_state    frontend
```

After:
```
metrics.py <--- metrics/core.py <--- metrics/registry.py
    |              |
    v              v
metrics/adapters.py  metrics/network.py
    |                   |
    v                   v
network_mode_metrics.py (wrapper)
    |                   |
    v                   v
delivery_state        frontend
```

## Key Components

1. **metrics/registry.py**: The central registry storing all metrics definitions and values
2. **metrics/categories.py**: Standard metric categories and definitions
3. **metrics/core.py**: Core functionality for managing metrics
4. **metrics/network.py**: Integration with network mode metrics
5. **metrics/adapters.py**: Compatibility with legacy code
6. **network_mode_metrics.py**: Wrapper around the new implementation

## How Integration Works

1. All metrics are registered in the central registry through `categories.py`
2. `metrics/network.py` maps central metrics to the network metrics structure
3. The legacy `network_mode_metrics.py` delegates all calls to the new implementation
4. Time series data is maintained by the new system

## API Changes

None! The APIs remain exactly the same for backward compatibility:

- `update_metrics()` - Still works as before
- `update_network_metrics()` - Still works as before
- `get_network_mode_metrics()` - Still works as before

## Implementation Details

The integration uses several techniques to maintain backward compatibility:

1. **Function Forwarding**: Legacy functions forward to new implementations
2. **Data Structure Preservation**: Network metrics structure is preserved
3. **Time Series**: Time series data is managed by the new system
4. **Mapping**: Bidirectional mapping between old and new metric names

## Common Issues and Solutions

### Missing Metrics

If a metric is missing from the network dashboard, check:

1. Is it defined in `categories.py`?
2. Is it mapped in `network.py` in the `NETWORK_TO_CENTRAL_METRICS_MAP`?
3. Is it being calculated in `core.py`?

### Data Inconsistency

If metrics show different values in different places:

1. Check that all code is using the central registry through `get_metric()`
2. Verify that no code is directly modifying `delivery_state.metrics`
3. Ensure all metrics updates go through `update_metric()`

## Adding New Metrics

To add a new metric that should appear in both systems:

1. Add the metric definition to `categories.py`
2. Add any calculator functions to `core.py`
3. Add the mapping to `NETWORK_TO_CENTRAL_METRICS_MAP` in `network.py`

## Technical Debt Reduction

This integration significantly reduces technical debt by:

1. Eliminating duplicate logic for calculating the same metrics
2. Centralizing metric definitions in one place
3. Providing a clean, consistent API for all metrics operations
4. Ensuring consistent values across different parts of the application 