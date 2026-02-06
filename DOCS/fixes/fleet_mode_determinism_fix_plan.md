# Fleet Mode Determinism Fix Plan

## Problem Statement

The simulation currently produces different rider counts in fleet mode when run in different environments:
- Headless mode (`run_headless_simulation.py`) consistently creates 60 riders
- Frontend mode (`simple_delivery.py`) consistently creates 55 riders
- Network mode consistently creates 34 riders in both environments

This inconsistency in fleet mode makes it difficult to compare results between environments and reduces confidence in the simulation's determinism, while potentially affecting business decisions.

## Root Cause Analysis

The inconsistency is likely caused by:

1. **Timing differences in event processing**: At infinite speed (headless) vs normal speed (frontend)
2. **Platform-specific constraints**: Fleet mode restricts riders to their platforms, amplifying timing effects
3. **Tight distance constraints**: Fleet mode uses stricter distance constraints than network mode
4. **Race conditions in rider creation decisions**: "No rider available" vs "create new rider" timing differs

The network mode is consistent because:
- It uses larger rider search radii (3-5km vs 0.2-3km in fleet mode)
- It allows any rider to take any order regardless of platform
- It uses the gravity-based assignment algorithm consistently

## Implementation Plan

### Phase 1: Standardize Event Timing (1-2 days)

- [ ] Implement a standardized simulation step interval for both headless and frontend modes
- [ ] Ensure SimPy event processing order is identical regardless of simulation speed
- [ ] Add explicit event priorities for rider creation decisions in SimPy
- [ ] Standardize the time buffer between rider availability checks and rider creation

```python
# Example implementation for standardized step interval
def simulation_thread():
    """Thread that runs the SimPy simulation."""
    # Previous code...
    
    # Standardize step interval regardless of speed setting
    STANDARD_STEP_INTERVAL = 0.05  # 50ms simulation time step
    
    # Main simulation loop with standard step interval
    while delivery_state.is_running:
        if not delivery_state.is_paused:
            # Always step by the standard interval
            env.step()
            
            # Calculate real-time sleep based on speed
            if delivery_state.speed != float('inf'):
                time_to_sleep = STANDARD_STEP_INTERVAL / delivery_state.speed
                time.sleep(max(0.001, time_to_sleep))  # Minimum sleep time
```

### Phase 2: Fix Rider Creation Decision Logic (1-2 days)

- [ ] Implement a deterministic rider creation decision buffer
- [ ] Standardize the rider search parameters between headless and frontend modes
- [ ] Add explicit synchronization points before rider creation decisions
- [ ] Fix race conditions in platform-specific rider filtering

```python
# Example implementation for deterministic rider creation
def create_rider_safely(env, lat, lng, platform=None, is_qc_rider=False, locked_darkstore=None):
    """Create a rider safely within the SimPy environment context."""
    # Add deterministic buffer time before making creation decision
    yield env.timeout(0.1)  # 100ms buffer
    
    # Make the creation decision at a consistent point
    if should_create_rider(lat, lng, platform):
        rider_id = create_new_rider(lat, lng, platform, is_qc_rider, locked_darkstore)
        return rider_id
    return None

def should_create_rider(lat, lng, platform):
    """Deterministic decision on whether to create a rider."""
    # Standardized decision logic that's consistent across environments
    # ...
```

### Phase 3: Standardize Rider Capacity Logic (1 day)

- [ ] Fix darkstore rider capacity calculations to be consistent between environments
- [ ] Implement deterministic rider locking/unlocking for darkstores
- [ ] Standardize initial rider distribution parameters

```python
# Example implementation for consistent darkstore capacity
def initialize_darkstores():
    """Initialize darkstores with consistent capacities."""
    # Previous code...
    
    # Standardize initial capacity calculations
    for store_id, store in DARK_STORES.items():
        # Set consistent capacity regardless of environment
        store['capacity'] = calculate_store_capacity(store)
        store['locked_riders'] = 0  # Always start with zero locked riders
```

### Phase 4: Add Instrumentation and Debugging (1 day)

- [ ] Add detailed logging for rider creation decisions
- [ ] Track and log rider counts at key simulation milestones
- [ ] Implement event sequence verification to ensure identical order
- [ ] Add comparison tools to verify rider counts match between environments

```python
# Example implementation for enhanced logging
def log_rider_creation_decision(order_id, decision, reason):
    """Log rider creation decisions with detailed context."""
    logger.info(f"Rider creation decision for order {order_id}: {decision} ({reason})")
    
    # Track in metrics for later comparison
    if not hasattr(delivery_state, 'rider_creation_decisions'):
        delivery_state.rider_creation_decisions = []
    
    delivery_state.rider_creation_decisions.append({
        'order_id': order_id,
        'decision': decision,
        'reason': reason,
        'sim_time': delivery_state.env.now,
        'real_time': datetime.now().isoformat()
    })
```

## Testing Approach

1. **Automated Regression Tests**:
   - [ ] Create test comparing rider counts between headless and frontend modes
   - [ ] Add tests for rider creation sequences with different speed settings
   - [ ] Test with various order patterns and initial conditions

2. **Manual Verification**:
   - [ ] Run headless mode with standard test dataset and verify rider count
   - [ ] Run frontend mode with same dataset and verify matching rider count
   - [ ] Verify consistency across multiple runs

3. **Performance Testing**:
   - [ ] Verify the changes don't significantly impact simulation performance
   - [ ] Test with large order datasets to ensure scalability

## Success Criteria

1. **Identical rider counts**: Both headless and frontend modes should produce exactly 60 riders (or whichever is the correct number) in fleet mode
2. **Preserved accuracy**: The simulation should maintain its real-world accuracy for last-mile delivery dynamics
3. **Consistent performance**: The fixes should not significantly impact simulation performance
4. **Maintained flexibility**: The simulation should still work with various order datasets and configurations

## Timeline

- **Phase 1**: 1-2 days
- **Phase 2**: 1-2 days
- **Phase 3**: 1 day
- **Phase 4**: 1 day
- **Testing**: 1-2 days

**Total timeline**: 4-7 days 