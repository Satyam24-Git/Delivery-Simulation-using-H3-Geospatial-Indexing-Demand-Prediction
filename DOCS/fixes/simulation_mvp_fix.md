# SimPy Simulation MVP Fix Plan

This document outlines a minimal viable plan to fix the most critical issues in the current last-mile delivery simulation without a complete rewrite.

## 1. Critical Issues and Fixes

### SimPy Integration Issues
- **Problem**: Inconsistent yield patterns disrupting SimPy's event loop
- **Fix**: 
  - Review all simulation process functions and ensure they properly yield to SimPy's environment
  - Standardize on `yield env.timeout()` pattern for time progression
  - Fix the `process_orders` function to properly yield control back to the environment

### Time Management
- **Problem**: Multiple time concepts making simulation behavior unpredictable
- **Fix**:
  - Make SimPy's `env.now` the authoritative source of simulation time
  - Refactor `setup_simulation_time` to properly initialize the SimPy environment
  - Eliminate direct manipulation of the simulation clock
  - **Fix timestamp inconsistencies**: Address the issue where order assignment timestamps (e.g., 12:54:30 PM) appear before order creation timestamps (e.g., 12:58:10 PM)
  - Ensure order lifecycle events follow correct chronological sequence

### Deterministic Behavior
- **Problem**: Pre-determined decisions being inconsistent with actual simulation state
- **Fix**:
  - Move rider creation decisions into the SimPy process flow
  - Ensure random seed is consistent between simulation runs
  - Fix the rider creation logic to be event-driven

## 2. Implementation Approach

### Phase 1: Fix Time Management (1-2 days)
1. Refactor `simulation_thread` function to properly initialize SimPy environment
2. Standardize all time calculations to use SimPy's `env.now`
3. Fix the simulation speed adjustment mechanism 
4. Implement proper time synchronization for UI updates
5. **Fix timestamp synchronization**: Ensure all order lifecycle timestamps maintain proper chronological sequence

### Phase 2: Fix Process Yield Patterns (2-3 days)
1. Review and fix `process_orders` function to use proper SimPy yields
2. Fix `run_fleet_mode` and `run_network_mode` to ensure proper process flow
3. Implement proper event sequencing for rider and order management
4. Fix the `check_idle_riders_process` to avoid blocking the main simulation

### Phase 3: Fix State Management (1-2 days)
1. Add proper synchronization to shared state access
2. Fix the rider creation decision logic to be event-driven
3. Implement proper error handling and recovery mechanisms
4. Add logging to track simulation state transitions

## 3. Targeted Code Changes

### In `simulation.py`:

1. **Fix `run_simulation`**:
```python
def run_simulation(mode):
    """Run the simulation for the specified mode."""
    cleanup_simulation_state()  # Reset previous data
    
    # Reset random variations with explicit seed for reproducibility
    reset_random_variations(seed=42)
    
    # Initialize darkstores before starting simulation
    initialize_darkstores()
    
    # Start the simulation thread (all setup moved into the thread)
    start_simulation_thread(mode)
```

2. **Fix `process_orders`**:
```python
def process_orders(orders, mode):
    """Process orders based on the given mode."""
    env = delivery_state.env
    
    # Process orders chronologically
    for i, order in enumerate(orders):
        # Extract order time
        order_time = datetime.strptime(order['timestamp'], '%Y-%m-%d %H:%M:%S')
        sim_start_time = delivery_state.current_simulation_time
        
        # Calculate seconds to wait until this order
        seconds_to_wait = (order_time - sim_start_time).total_seconds()
        
        if seconds_to_wait > 0:
            # Properly yield back to SimPy environment until order time
            yield env.timeout(seconds_to_wait)
        
        # Now process this order at the right simulation time
        order_id = f"O{i+1}"
        
        # Process order according to its type and mode
        # ... existing logic ...
        
        # Yield control back to SimPy environment between operations
        yield env.timeout(0)
```

3. **Fix `simulation_thread`**:
```python
def simulation_thread():
    """Thread that runs the SimPy simulation."""
    try:
        # Create a new SimPy environment
        env = simpy.Environment()
        delivery_state.env = env
        
        # Load orders and setup initial time
        orders = load_combined_orders()
        setup_simulation_time(orders)
        
        # Create a single simulation process that manages everything
        env.process(simulation_process())
        
        # Use the step method for controlled execution
        while delivery_state.is_running:
            if not delivery_state.is_paused:
                # Run exactly one step
                env.step()
                
                # Update real-time displays based on simulation time
                update_displays(env.now)
                
                # Control the step rate based on simulation speed
                control_step_rate()
            else:
                time.sleep(0.1)  # Sleep while paused
                
    except Exception as e:
        logger.error(f"Simulation thread error: {str(e)}")
        logger.exception(e)
        delivery_state.is_running = False
```

### In `order.py`:

4. **Fix order timestamp assignment**:
```python
def find_nearest_rider(order):
    """Find the nearest available rider for an order."""
    # ... existing logic ...
    
    if nearest_rider:
        # Assign rider to order
        rider = delivery_state.riders[nearest_rider]
        rider['status'] = 'busy'
        rider['current_order'] = order['id']
        order['assigned_to'] = nearest_rider
        
        # Ensure assigned_at is always after order creation time
        order_time = datetime.strptime(order['timestamp'], '%Y-%m-%d %H:%M:%S')
        current_time = delivery_state.current_simulation_time
        
        # Assigned time should be at least the order time
        if current_time <= order_time:
            current_time = order_time + timedelta(seconds=1)  # Ensure it's at least 1 second after
            
        order['assigned_at'] = current_time
        
        # ... rest of assignment logic ...
    
    return nearest_rider
```

## 4. Testing Strategy

1. Create regression tests for baseline functionality
2. Test with varying simulation speeds to ensure consistent results
3. Verify that orders are processed at the correct simulation times
4. Test edge cases with different order patterns and rider behaviors
5. Test error recovery and handling of unexpected states
6. **Add specific tests** to verify order lifecycle timestamps maintain proper chronological sequence

## 5. Risk Assessment

- **Medium Risk**: Time management fixes might affect simulation behavior
- **Low Risk**: Yield pattern fixes might introduce timing bugs
- **Low Risk**: State management fixes might cause regression in UI
- **Medium Risk**: Timestamp fixes might impact order assignment logic

## 6. Implementation Timeline

- Total Effort: 4-7 days
- Phase 1 (Time Management): Days 1-2
- Phase 2 (Process Yields): Days 3-5 
- Phase 3 (State Management): Days 6-7
- Testing & Validation: Throughout

## 7. Success Criteria

- Simulation produces consistent results regardless of speed setting
- Orders are processed at the correct simulation times
- Rider creation/assignment logic works correctly in both modes
- No unexpected freezes or timing issues during simulation
- UI updates remain smooth and accurate
- **All event timestamps follow a logical chronological sequence**, with order creation always preceding assignment 