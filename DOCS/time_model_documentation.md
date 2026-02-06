# SimPy Time Model Documentation

## Overview

This document describes the time model used in the simulation system. The time model is based on SimPy's discrete event simulation framework, which provides a consistent and reliable way to manage time in the simulation.

## Core Principles

1. **SimPy as the Single Time Authority**: All time-related operations in the simulation are derived from SimPy's `env.now` value, which represents the current simulation time in seconds since the start of the simulation.

2. **Consistent Time Conversions**: All conversions between SimPy time and real-world datetime objects are handled through dedicated utility functions to ensure consistency.

3. **Chronological Integrity**: The system enforces that timestamps follow a logical chronological sequence (e.g., order creation before assignment, assignment before pickup, etc.).

## Key Components

### Time Reference Points

- **simulation_start_reference**: The absolute reference datetime that maps to SimPy's `env.now = 0`. This is typically set to the timestamp of the first order minus a buffer period.
- **current_simulation_time**: The current datetime in the simulation, derived from `env.now`.
- **end_time**: The expected end time of the simulation, used to determine when the simulation should stop.

### Utility Functions

#### `simpy_now_to_datetime(env_now)`
Converts SimPy's `env.now` value to a real-world datetime object.

```python
def simpy_now_to_datetime(env_now):
    """Convert SimPy env.now to a real datetime object using simulation reference time."""
    from .delivery_state import delivery_state
    if delivery_state.simulation_start_reference is None:
        raise ValueError("Simulation reference time not initialized")
    
    return delivery_state.simulation_start_reference + \
           timeout_to_timedelta(env_now)
```

#### `timeout_to_timedelta(timeout)`
Converts a SimPy timeout value to a Python timedelta object.

```python
def timeout_to_timedelta(timeout):
    """Convert a SimPy timeout to a Python timedelta consistently."""
    from datetime import timedelta
    return timedelta(seconds=timeout)
```

#### `get_simpy_now_formatted()`
Gets the current SimPy time as a formatted datetime string.

```python
def get_simpy_now_formatted():
    """Get current SimPy time as a formatted datetime string."""
    from .delivery_state import delivery_state
    if delivery_state.env is None:
        raise ValueError("SimPy environment not initialized")
    
    current_time = simpy_now_to_datetime(delivery_state.env.now)
    return current_time.strftime('%Y-%m-%d %H:%M:%S')
```

#### `validate_timestamp_sequence(order)`
Validates that timestamps in an order follow a logical chronological sequence.

```python
def validate_timestamp_sequence(order):
    """Validate that timestamps in an order follow a logical chronological sequence."""
    # Check that: creation_time <= assigned_at <= pickup_time <= delivery_time
    # Returns (is_valid, error_message)
```

## Time Flow in the Simulation

1. **Initialization**:
   - The simulation starts by loading orders and determining the time range.
   - `simulation_start_reference` is set to the timestamp of the first order minus a buffer.
   - SimPy's `env.now` starts at 0, representing the simulation start reference time.

2. **Simulation Loop**:
   - The simulation advances by calling `env.step()`, which processes the next event in the event queue.
   - After each step, `current_simulation_time` is updated using `simpy_now_to_datetime(env.now)`.
   - UI updates and other time-dependent operations use this current simulation time.

3. **Order Processing**:
   - Orders are processed chronologically based on their timestamps.
   - The simulation waits the appropriate amount of time between orders using `yield env.timeout()`.
   - All timestamps for order events (creation, assignment, pickup, delivery) are set using SimPy time.

4. **Rider Movement**:
   - Rider movement is timed using SimPy time to ensure consistent speed calculations.
   - Movement start and end times are recorded using SimPy time.

## Timestamp Validation

The system includes runtime checks to ensure timestamps follow a logical chronological sequence:

1. Order creation time must be before assignment time.
2. Assignment time must be before pickup time.
3. Pickup time must be before delivery time.

If any inconsistency is detected, a warning is logged, and the issue can be investigated.

## Best Practices

1. **Always use utility functions**: Never use `datetime.now()` directly; instead, use `get_simpy_now_formatted()` or `simpy_now_to_datetime(env.now)`.

2. **Yield control properly**: When using SimPy processes, always yield control back to the environment using `yield env.timeout()` to ensure proper time advancement.

3. **Validate timestamps**: Use `validate_timestamp_sequence()` to check that timestamps follow a logical order.

4. **Handle time conversions consistently**: Use the provided utility functions for all time conversions to ensure consistency.

## Troubleshooting

### Common Issues

1. **Timestamp inconsistencies**: If timestamps are out of order, check that all code paths are using SimPy time utilities.

2. **Simulation freezing**: This can happen if a process doesn't yield control back to the environment. Ensure all processes properly yield using `yield env.timeout()`.

3. **Time skipping**: If time appears to jump forward unexpectedly, check that the simulation speed is set appropriately and that all processes are yielding control at the right times.

### Debugging Tips

1. Log `env.now` values at key points in the simulation to track time progression.
2. Use `validate_timestamp_sequence()` to check for timestamp inconsistencies.
3. Monitor the simulation loop to ensure it's advancing time correctly.

## Future Improvements

1. **Time invariant testing**: Implement tests that verify the simulation produces identical results regardless of speed setting.
2. **More granular timestamp validation**: Add more detailed validation for specific simulation events.
3. **Performance optimization**: Optimize time conversion functions for better performance in high-frequency operations.
