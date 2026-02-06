# Rider Shift System in SimPy Delivery Simulation

## Overview

The rider shift system provides a realistic simulation of delivery rider work patterns in India. The system models different categories of riders, their working hours, and behavior at shift end. This document explains the implementation details, configuration options, and how the system integrates with the broader simulation environment.

## Rider Types and Distribution

The implementation features four categories of riders, each with different shift patterns:

| Rider Type | Percentage | Description |
|------------|------------|-------------|
| Full-time  | 45%        | Work 8-10 hour shifts in morning, afternoon, or evening blocks |
| Part-time  | 30%        | Work 4-6 hour shifts during peak demand periods |
| Peak-only  | 15%        | Work short 2.5-3.5 hour shifts during highest demand periods |
| Weekend    | 10%        | Primarily work weekends with longer hours; shorter shifts on weekdays |

## Shift Time Configuration

Each rider type follows a specific shift pattern:

### Full-time Riders
- **Shift Duration**: 8-10 hours (average 9 hours) with natural variation
- **Shift Patterns**:
  - Morning shift: 7 AM - 4 PM (±30 minutes variation)
  - Afternoon shift: 11 AM - 8 PM (±60 minutes variation)
  - Evening shift: 4 PM - 1 AM (±90 minutes variation)
- **Pattern Selection**: Time-of-day weighted selection creates realistic distribution

### Part-time Riders
- **Shift Duration**: 4-6 hours (average 5 hours) with variation
- **Shift Patterns**:
  - Lunch rush: 11 AM - 3 PM 
  - Dinner rush: 6 PM - 11 PM
- **Pattern Selection**: Based on current simulation time

### Peak-only Riders
- **Shift Duration**: 2.5-3.5 hours with minimal variation
- **Shift Patterns**:
  - Breakfast peak: 7-10 AM
  - Lunch peak: 12-3 PM
  - Dinner peak: 7-11 PM
- **Pattern Selection**: Based on current simulation time

### Weekend Riders
- **Weekend Shifts**: 8-12 hours (average 10 hours)
- **Weekday Shifts**: 4-6 hours (if they work)
- **Pattern Selection**: Based on day of week (Friday-Sunday considered weekend)

## Implementation Details

### Rider Creation Logic

When a new rider is created in the simulation (in `create_new_rider()`), the system:

1. Assigns a rider type using weighted random selection
2. Determines appropriate shift timing based on:
   - Current simulation time
   - Day of week
   - Rider type
3. Sets a realistic shift duration with small variations
4. Calculates shift end time
5. Initializes rider with shift metadata

```python
# Rider type selection with weighted probabilities
rider_types = {
    'full_time': 0.45,  # 45% chance
    'part_time': 0.30,  # 30% chance
    'peak_only': 0.15,  # 15% chance
    'weekend': 0.10,    # 10% chance
}

rider_type = random.choices(
    population=list(rider_types.keys()),
    weights=list(rider_types.values()),
    k=1
)[0]
```

### Shift Enforcement

The `check_rider_shifts()` process runs continuously in the background to enforce shift times:

1. Checks every minute of simulation time
2. Identifies riders whose shifts have ended
3. Handles riders in the middle of deliveries:
   - Marks riders with shifts ending within 15 minutes
   - Provides grace period to complete current order
   - Extends shift by up to 30 minutes if needed
4. Logs off riders whose shifts have ended
5. Updates metrics after logging off riders

```python
# Example of grace period logic for riders with active orders
if rider.get('status') != 'available' and rider.get('current_order'):
    if not rider.get('shift_extended_for_completion'):
        # Extend shift by up to 30 minutes to complete current order
        logger.info(f"Extending rider {rider_id}'s shift to complete current order")
        rider['shift_extended_for_completion'] = True
        # Skip logging off this rider for now
        continue
```

## Realistic Behaviors

The shift system implements several features to enhance realism:

1. **Time-based distribution**: Rider type and shift pattern selection is weighted based on time of day
2. **Natural variation**: Shift durations include small random variations rounded to half hours
3. **Grace periods**: Riders complete their final delivery even if their shift ends
4. **Early warning**: Riders within 15 minutes of shift end don't receive new orders
5. **Day-of-week awareness**: Weekend riders have different patterns than weekday riders

## Integration Points

The shift system integrates with other components of the simulation:

- **Order Assignment**: Rider availability for order assignment depends on shift status
- **Metrics Tracking**: Records shift durations and utilization rates by rider type
- **UI Updates**: Communicates shift status to the frontend via SocketIO
- **Repositioning Logic**: Ensures rider repositioning accounts for remaining shift time

## Customization Options

To modify shift patterns, you can adjust the following parameters in `rider.py`:

1. **Rider type distribution**: Change the percentage allocation in the `rider_types` dictionary
2. **Shift durations**: Modify the `base_hours` and `variation` values for each rider type
3. **Shift patterns**: Adjust time ranges for morning/afternoon/evening or peak periods
4. **Grace period behavior**: Modify the extension logic in `check_rider_shifts()`

## Real-world Basis

This implementation is modeled after actual delivery rider patterns in India, accounting for:

- **Multiple engagement models**: Mix of full-time employees and gig workers
- **Peak-hour focus**: Higher rider availability during meal times
- **Urban traffic patterns**: Shift timing accounts for traffic conditions in Indian cities
- **Weekend behavior**: Different patterns for weekend vs. weekday operations

## Future Enhancements

Potential improvements to the shift system could include:

1. **Dynamic shift adjustment**: Riders could extend shifts during high-demand periods
2. **Fatigue modeling**: Decreased performance for riders nearing shift end
3. **Shift preference learning**: Riders could develop shift preferences based on earnings
4. **Rider loyalty patterns**: Long-term simulation of rider retention and shift preferences
5. **Regional variations**: Different shift patterns based on city/region characteristics

## Conclusion

The rider shift system provides a realistic foundation for simulating last-mile delivery operations in India. By modeling different rider types with appropriate shift patterns, the simulation can accurately represent workforce availability and behavior throughout the day and week. 