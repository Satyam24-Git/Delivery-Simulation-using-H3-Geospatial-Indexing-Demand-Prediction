# Rider Metrics Tab Implementation Plan

## Metrics to Implement

Based on the Advanced Metrics Dashboard image, we need to implement the following metrics in the rider tab:

1. **Idle Vs Occupied Percentage**
   - Display: Line graph/chart showing percentage comparison
   - Current value displayed as: `[object Object] %`

2. **Riders Spawned Per Hour**
   - Display: Value of 0
   - Message: "This metric doesn't have meaningful data variation yet."
   - Current value: 0

3. **Riders Logged Off Per Hour**
   - Display: Value of 0
   - Message: "This metric doesn't have meaningful data variation yet."
   - Current value: 0

4. **Active Full Time Riders Per Hour**
   - Display: Value of 0
   - Message: "This metric doesn't have meaningful data variation yet."
   - Current value: 0

5. **Active Part Time Riders Per Hour**
   - Display: Value of 0
   - Message: "This metric doesn't have meaningful data variation yet."
   - Current value: 0

6. **Total Full Time Riders**
   - Display: Value of 0

7. **Total Part Time Riders**
   - Display: Value of 0

## Implementation Checklist

### 1. Define Rider Metrics in Metrics System

- [ ] **Add rider type attributes to riders in the system**
  - Add a rider type attribute (full_time, part_time) to track rider shift type
  - Default riders to "full_time" if not specified

- [ ] **Add rider active/idle tracking**
  - Track when riders are active vs. idle for the idle/occupied metric
  - Implement timestamp tracking for when riders become active/idle

- [ ] **Add rider spawn/log off tracking**
  - Track when new riders are spawned
  - Track when riders log off or end shifts
  - Store timestamp information

### 2. Implement Core Metric Calculations

- [ ] **Implement `idle_vs_occupied_percentage` calculation**
  - Calculate percentage of riders that are idle vs. occupied
  - Track this over time for the chart visualization
  - Format: `{ idle: 50.0, occupied: 50.0 }` (percentages)

- [ ] **Implement `riders_spawned_per_hour` calculation**
  - Count number of riders created in each hour window
  - Store in time series for trend analysis

- [ ] **Implement `riders_logged_off_per_hour` calculation**
  - Count riders that became inactive in each hour window
  - Handle different log-off scenarios (shift end, app close, etc.)

- [ ] **Implement `active_full_time_riders_per_hour` calculation**
  - Count active full-time riders (10-hour shifts) per hour
  - Track hourly fluctuations

- [ ] **Implement `active_part_time_riders_per_hour` calculation**
  - Count active part-time riders (4-hour shifts) per hour
  - Track hourly fluctuations

- [ ] **Implement `total_full_time_riders` calculation**
  - Keep cumulative count of all full-time riders created

- [ ] **Implement `total_part_time_riders` calculation**
  - Keep cumulative count of all part-time riders created

### 3. Update Time Series Data Structure

- [ ] **Add time series tracking for each metric that needs a graph**
  - `idle_vs_occupied_percentage` (both idle and occupied values)
  - `riders_spawned_per_hour`
  - `riders_logged_off_per_hour`
  - `active_full_time_riders_per_hour`
  - `active_part_time_riders_per_hour`

- [ ] **Update time series processing**
  - Ensure proper timestamp tracking for hourly metrics
  - Apply correct formatting for time-based aggregation

### 4. Create Integration with Network Metrics

- [ ] **Update `network.py` with mapping for rider metrics**
  - Map centralized metrics to network dashboard format
  - Define proper time series structure for charts

- [ ] **Implement export function for rider metrics**
  - Format metrics for dashboard consumption
  - Handle special formats (like `idle_vs_occupied_percentage` object)

### 5. Integrate with Time Model

- [ ] **Implement proper time-based aggregation**
  - Use SimPy time model as described in time_model_documentation.md
  - Ensure consistent hour windows for "per hour" metrics
  - Properly track timestamps for rider events

### 6. Fix Frontend Issues

- [ ] **Fix `[object Object] %` display issue**
  - Update frontend rendering to handle complex metrics
  - Correctly display percentages for idle vs. occupied

- [ ] **Implement proper chart rendering**
  - Create visualization for idle vs. occupied percentage
  - Show time series data when available

### 7. Testing

- [ ] **Create test metrics data**
  - Generate sample metrics with realistic values
  - Test with various rider activity patterns

- [ ] **Test hourly aggregation**
  - Verify hourly metrics correctly aggregate
  - Test edge cases (hour boundaries, etc.)

- [ ] **Test idle vs. occupied calculation**
  - Verify percentages sum to 100%
  - Test with various rider mixes

## Implementation Details

### Rider Type Tracking

Add a `rider_type` field to the rider data structure:

```python
# When creating a rider
rider = {
    "id": rider_id,
    "rider_type": "full_time",  # or "part_time"
    "shift_length": 10,  # hours for full_time, 4 for part_time
    # ...other rider attributes
}
```

### Idle vs. Occupied Calculation

```python
def calculate_idle_vs_occupied():
    total_riders = len(delivery_state.riders)
    if total_riders == 0:
        return {"idle": 0.0, "occupied": 0.0}
    
    idle_riders = sum(1 for rider in delivery_state.riders if rider["status"] == "idle")
    occupied_riders = total_riders - idle_riders
    
    idle_percentage = (idle_riders / total_riders) * 100
    occupied_percentage = (occupied_riders / total_riders) * 100
    
    return {
        "idle": round(idle_percentage, 1),
        "occupied": round(occupied_percentage, 1)
    }
```

### Hour-based Metrics Tracking

```python
def track_hourly_metrics(current_time):
    # Get current hour
    current_hour = current_time.replace(minute=0, second=0, microsecond=0)
    
    # Initialize counters for this hour if not existing
    if current_hour not in hourly_metrics:
        hourly_metrics[current_hour] = {
            "riders_spawned": 0,
            "riders_logged_off": 0,
            "active_full_time_riders": 0,
            "active_part_time_riders": 0
        }
    
    # Count active riders by type
    active_full_time = sum(1 for rider in delivery_state.riders 
                          if rider["status"] != "idle" and rider["rider_type"] == "full_time")
    active_part_time = sum(1 for rider in delivery_state.riders 
                          if rider["status"] != "idle" and rider["rider_type"] == "part_time")
    
    # Update hourly metrics
    hourly_metrics[current_hour]["active_full_time_riders"] = active_full_time
    hourly_metrics[current_hour]["active_part_time_riders"] = active_part_time
```

## Next Steps

1. First implement the basic rider type tracking
2. Then implement the core metric calculations
3. Add proper time series tracking
4. Finally connect to the dashboard display

This implementation will provide a complete view of rider metrics, helping optimize rider management and utilization. 