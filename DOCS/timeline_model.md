# Timeline Model Documentation

This document outlines the standard timeline model for order processing in the simulation system. It defines the expected sequence of events, required timestamps, and guidelines for both food delivery and quick commerce (QC) orders.

## Standard Timeline Sequence

All orders, regardless of type, should follow this sequence of events:

1. **Order Creation** - When the order is first created in the system
2. **Rider Assignment** - When a rider is assigned to the order
3. **Moving to Pickup** - When the rider starts moving toward the pickup location
4. **Arrived at Pickup** - When the rider reaches the pickup location
5. **Pickup Completed** - When the rider has picked up the order
6. **Moving to Dropoff** - When the rider starts moving toward the dropoff location
7. **Arrived at Dropoff** - When the rider reaches the dropoff location
8. **Delivery Completed** - When the order is delivered to the customer
9. **Order Completed** - When all processing for the order is finalized

## Required Timestamps

The following timestamps must be present for all completed orders:

| Event | Timestamp Key | Description |
|-------|--------------|-------------|
| Order Creation | `creation_time` | When the order was created |
| Rider Assignment | `assigned_at` | When a rider was assigned to the order |
| Moving to Pickup | `moving_to_pickup_at` | When the rider started moving to pickup location |
| Arrived at Pickup | `arrived_at_pickup_at` | When the rider arrived at pickup location |
| Pickup Completed | `pickup_time` / `picked_at` | When the order was picked up (both keys used for consistency) |
| Moving to Dropoff | `moving_to_dropoff_at` | When the rider started moving to dropoff location |
| Arrived at Dropoff | `arrived_at_dropoff_at` | When the rider arrived at dropoff location |
| Delivery Completed | `delivery_time` / `delivered_at` | When the order was delivered (both keys used for consistency) |
| Order Completed | `completion_time` | When the order was marked as completed in the system |

## Minimum Time Intervals

To ensure realistic timing and prevent timestamp clustering, the following minimum intervals should be maintained:

| Interval | Minimum Time (seconds) |
|----------|------------------------|
| Order Creation to Rider Assignment | 5 |
| Rider Assignment to Moving to Pickup | 2 |
| Moving to Pickup to Arrived at Pickup | 10 |
| Arrived at Pickup to Pickup Completed | 5 |
| Pickup Completed to Moving to Dropoff | 3 |
| Moving to Dropoff to Arrived at Dropoff | 15 |
| Arrived at Dropoff to Delivery Completed | 5 |
| Delivery Completed to Order Completed | 1 |

## Food vs. QC Order Differences

While both food and QC orders follow the same sequence, there are some differences in timing:

### Food Delivery Orders
- Typically have longer pickup and dropoff times
- Usually involve greater distances between pickup and dropoff
- Pickup and dropoff locations are often different restaurants and residences

### Quick Commerce Orders
- Pickup location is always a dark store
- Pickup process is typically faster
- May have shorter distances and travel times
- Multiple order batching may occur (future feature)

Despite these differences, the timeline sequence and required timestamps remain consistent across both order types, ensuring standardized processing and analysis.

## Timestamp Generation

All timestamps must be generated using the `get_simpy_now_formatted()` function to ensure consistent time management throughout the simulation. Direct use of `datetime.now()` is prohibited in the simulation code.

## Timeline Validation

The system validates timestamps using two primary functions:

1. `validate_timestamp_sequence()` - Ensures timestamps follow the correct chronological order
2. `ensure_required_timestamps()` - Checks for and adds any missing required timestamps

These validation functions run automatically when orders are completed to ensure data consistency.

## UI Representation

The UI visualizes the order timeline using a consistent format for both food and QC orders. Each timestamp generates a visual marker in the timeline with appropriate labeling and platform-specific styling.

## Troubleshooting

Common issues with timelines include:

1. **Missing timestamps** - Check if the rider process is skipping any status updates
2. **Out-of-sequence timestamps** - Verify that the timestamps are being set in the correct order
3. **Timestamp clustering** - Ensure minimum intervals are being respected

When in doubt, the `ensure_required_timestamps()` function can be used to automatically fix most timeline inconsistencies. 