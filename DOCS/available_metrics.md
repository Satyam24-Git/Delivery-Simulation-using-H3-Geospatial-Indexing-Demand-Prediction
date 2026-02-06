# Available Metrics

This document lists all available metrics in the system, organized by category, including their origin, calculation method, and frontend usage.

⚠️ = Metric defined but not currently being calculated in the system

## Metrics System Architecture

The metrics system follows a centralized architecture:

1. **Definition**: All metrics are defined in `backend/metrics/categories.py`
2. **Registration**: Metrics are registered in `backend/metrics/registry.py` with metadata
3. **Calculation**: Core calculations happen in `backend/metrics/core.py` 
4. **Network Integration**: Network metrics mapping in `backend/metrics/network.py`
5. **Frontend Delivery**: Metrics are formatted for frontend in `export_for_frontend()` in `core.py`
6. **API Access**: Available at endpoints `/api/metrics` and `/api/metrics/network`

## Frontend Integration

The frontend expects metrics data in two main panels:

### Basic Stats Panel

The basic stats panel shows key performance indicators with HTML element IDs:

| Frontend Element ID      | Backend Metric             | Format            |
|--------------------------|----------------------------|-------------------|
| `totalOrders`            | `total_orders`             | Number            |
| `completedOrders`        | `completed_orders`         | Number            |
| `activeRiders`           | `active_riders`            | Number            |
| `availableRiders`        | `available_riders`         | Number            |
| `idleRiders`             | `idle_riders`              | Number            |
| `totalRidersCreated`     | `total_riders_created`     | Number            |
| `avgOrdersPerRider`      | `orders_per_rider`         | Number (1 decimal)|
| `avgFirstMile`           | `avg_first_mile`           | Number (2 decimal)|
| `avgLastMile`            | `avg_last_mile`            | Number (2 decimal)|
| `avgEmptyMile`           | `avg_empty_mile`           | Number (2 decimal)|
| `avgRiderEarnings`       | `avg_rider_earnings`       | Currency ₹ (2 decimal) |
| `emptyMilesPerOrder`     | `empty_miles_per_order`    | Number (2 decimal)|
| `riderUtilization`       | `rider_utilization_rate`   | Percentage        |
| `earningsPerHour`        | `earnings_per_hour`        | Currency ₹/hr     |
| `emptyMilesPercentage`   | `empty_miles_percentage`   | Percentage        |
| `pickupSlaPercentage`    | `pickup_sla_percentage`    | Percentage        |
| `deliverySlaPercentage`  | `delivery_sla_percentage`  | Percentage        |
| `avgPickupWaitTime`      | `pickup_wait_time`         | Time format (MM:SS)|
| `avgDeliveryTime`        | `avg_delivery_time`        | Time format (MM:SS)|
| `totalPayments`          | `total_earnings`           | Currency ₹ (2 decimal) |
| `avgFoodPickupTime`      | `food_pickup_time`         | Time format (MM:SS)|
| `avgQCPickupTime`        | `qc_pickup_time`           | Time format (MM:SS)|
| `Zepto`                  | `zepto_riders`             | Number            |
| `Blinkit`                | `blinkit_riders`           | Number            |
| `Instamart`              | `instamart_riders`         | Number            |
| `Zomato`                 | `zomato_riders`            | Number            |
| `Swiggy`                 | `swiggy_riders`            | Number            |
| `Others`                 | `others_riders`            | Number            |

### Advanced Metrics Dashboard

The advanced metrics dashboard organizes metrics by categories:

1. **Rider Efficiency**
   - `rider_utilization_rate` - Displayed with percentage
   - `orders_per_rider` - Displayed as number
   - `rider_time_distribution` - Displayed as pie chart
   - `active_rider_percentage` - Displayed with percentage
   - `total_rider_count` - Shows the same as `total_riders_created`

2. **Distance Metrics**
   - `first_mile_efficiency` - Displayed in km
   - `last_mile_efficiency` - Displayed in km
   - `empty_miles_per_order` - Displayed in km
   - `empty_miles_percentage` - Displayed with percentage
   - `total_distance_per_order` - Displayed in km
   - `distance_to_nearest_rider` - Displayed with time series chart
   - `duration_to_nearest_rider` - Displayed with time series chart
   - `avg_rider_first_mile` - Displayed in km
   - `avg_rider_last_mile` - Displayed in km
   - `avg_rider_empty_mile` - Displayed in km

3. **Time Metrics**
   - `order_creation_to_assignment` - Displayed with time series chart
   - `first_mile_time` - Displayed with time series chart
   - `pickup_wait_time` - Displayed with time series chart
   - `last_mile_time` - Displayed with time series chart
   - `final_mile_drop_time` - Displayed with time series chart
   - `wait_time_between_orders` - Displayed with time series chart (placeholder)
   - `wait_until_reposition_or_assignment` - Displayed with time series chart (placeholder)
   - `avg_rider_idle_time` - Displayed with time series chart

4. **Financial Metrics**
   - `earnings_per_kilometer` - Displayed as ₹/km
   - `earnings_per_order` - Displayed as ₹
   - `earnings_per_hour` - Displayed as ₹/hr
   - `earnings_per_day_per_rider` - Displayed as ₹/day
   - `earnings_per_km_all` - Displayed with time series chart
   - `earnings_per_km_fm_lm` - Displayed with time series chart

5. **Service Level Metrics**
   - `pickup_sla_percentage` - Displayed as percentage
   - `delivery_sla_percentage` - Displayed as percentage
   - `sla_compliance` - Displayed as percentage

6. **Darkstore Metrics**
   - `darkstore_coverage` - Displayed as percentage
   - `avg_darkstore_queue` - Displayed as number
   - `darkstore_wait_time` - Displayed in minutes

7. **Order Metrics**
   - `order_inflow_rate` - Displayed with time series chart
   - `active_orders` - Displayed with time series chart
   - `order_density_heatmap` - Placeholder heatmap
   - `rider_supply_heatmap` - Placeholder heatmap

8. **Environmental Metrics**
   - `co2_emissions_total` - Displayed in grams
   - `co2_emissions_per_order` - Displayed in grams/order

## Basic Metrics

- `total_orders` - Total number of orders in the system
  - **Origin**: Calculated in `core.py:update_all()` from delivery state
  - **Calculation**: Direct count from `delivery_state.orders` dictionary
  - **Frontend**: Displayed in main dashboard KPI section as `totalOrders`

- `completed_orders` - Number of completed orders
  - **Origin**: Calculated in `core.py:update_all()` from delivery state
  - **Calculation**: Count of orders with 'completed' status
  - **Frontend**: Displayed in main dashboard KPI cards as `completedOrders`

- `active_riders` - Number of riders currently active
  - **Origin**: Calculated in `core.py:update_all()` from delivery state
  - **Calculation**: Count of riders with active status
  - **Frontend**: Displayed in riders section of dashboard as `activeRiders`

- `available_riders` - Number of riders available for assignments
  - **Origin**: Calculated in `core.py:update_all()` from delivery state
  - **Calculation**: Count of riders with 'AVAILABLE' state
  - **Frontend**: Used in capacity planning section as `availableRiders`

- `idle_riders` - Number of riders currently idle
  - **Origin**: Calculated in `core.py:update_all()` from delivery state
  - **Calculation**: Count of riders with idle status but not logged off
  - **Frontend**: Used in rider efficiency section as `idleRiders`

- `total_riders_created` - Total number of riders created during simulation
  - **Origin**: Calculated in `core.py:update_all()` from delivery state
  - **Calculation**: Cumulative count tracked in delivery state
  - **Frontend**: Used in capacity planning charts as `totalRidersCreated`
  - **Network Mapping**: Maps to `rider_efficiency.total_rider_count` in network dashboard

- `simulation_mode` - Current simulation mode (network/fleet)
  - **Origin**: Direct property of `delivery_state` 
  - **Calculation**: Not calculated, just a configuration value
  - **Frontend**: Used to switch dashboard views

## Distance Metrics

- `avg_first_mile` - Average distance to pickup point
  - **Origin**: Calculated in `core.py:update_all()` as a derived metric
  - **Calculation**: `total_first_mile / total_orders` if orders > 0
  - **Frontend**: Displayed in distance metrics card as `avgFirstMile`
  - **Network Mapping**: Maps to `distance_movement.first_mile_efficiency`

- `avg_last_mile` - Average distance from pickup to dropoff
  - **Origin**: Calculated in `core.py:update_all()` as a derived metric
  - **Calculation**: `total_last_mile / total_orders` if orders > 0
  - **Frontend**: Displayed in distance metrics chart as `avgLastMile`
  - **Network Mapping**: Maps to `distance_movement.last_mile_efficiency`

- `avg_empty_mile` - Average distance traveled without an order
  - **Origin**: Calculated in `core.py:update_all()` as a derived metric
  - **Calculation**: `total_empty_miles / total_orders` if orders > 0
  - **Frontend**: Displayed in efficiency metrics section as `avgEmptyMile`

- `empty_miles_per_order` - Distance traveled empty per order
  - **Origin**: Calculated in `core.py:calculate_derived()`
  - **Calculation**: `total_empty_miles / total_orders` if orders > 0
  - **Frontend**: Key KPI in dashboard as `emptyMilesPerOrder`
  - **Network Mapping**: Maps to `distance_movement.empty_miles_per_order`

- `empty_miles_percentage` - Percentage of total distance that is empty miles
  - **Origin**: Calculated in `core.py:calculate_derived()`
  - **Calculation**: `(total_empty_miles / total_distance) * 100` if distance > 0
  - **Frontend**: Displayed as percentage in efficiency charts as `emptyMilesPercentage`
  - **Network Mapping**: Maps to `distance_movement.empty_miles_percentage`

- `total_distance_per_order` - Average total distance per completed order
  - **Origin**: Calculated via calculator function in `core.py:_register_calculators()`
  - **Calculation**: `total_distance / completed_orders` if completed_orders > 0
  - **Frontend**: Used in cost efficiency calculations in advanced metrics dashboard
  - **Network Mapping**: Maps to `distance_movement.total_distance_per_order`

- `total_distance_per_rider` - Average total kilometers traveled per rider
  - **Origin**: Calculated via calculator function in `core.py:_register_calculators()`
  - **Calculation**: `total_distance / total_riders_created` if riders > 0
  - **Frontend**: Used in rider efficiency section of advanced metrics dashboard

- `distance_to_nearest_rider` - Distance to nearest rider at pickup
  - **Origin**: Updated in `core.py:update_all()` from delivery state
  - **Calculation**: Latest value from nearest rider distances list
  - **Frontend**: Used in time series charts in distance section of advanced dashboard
  - **Network Mapping**: Maps to `distance.distance_to_nearest_rider`

- `duration_to_nearest_rider` - Travel time for nearest rider to reach pickup
  - **Origin**: Updated in `core.py:update_all()` from delivery state
  - **Calculation**: Latest value from nearest rider durations list (in minutes)
  - **Frontend**: Used in assignment efficiency charts in advanced dashboard
  - **Network Mapping**: Maps to `distance.duration_to_nearest_rider`

- ⚠️ `first_mile_efficiency` - Average distance to pickup point
  - **Status**: Duplicate of `avg_first_mile`, defined but not directly calculated
  - **Frontend**: Expected in distance section of advanced dashboard

- ⚠️ `last_mile_efficiency` - Average distance from pickup to dropoff
  - **Status**: Duplicate of `avg_last_mile`, defined but not directly calculated
  - **Frontend**: Expected in distance section of advanced dashboard

- ⚠️ `repositioning_distance` - Distance traveled for strategic repositioning
  - **Status**: Defined but not implemented in current calculation logic
  - **Frontend**: Expected in distance section of advanced dashboard

## Time Metrics

- `avg_pickup_time` - Average time from order creation to pickup
  - **Origin**: From delivery state time metrics in `core.py:update_all()`
  - **Calculation**: Average across all orders
  - **Frontend**: Not directly displayed in basic dashboard

- `avg_delivery_time` - Average time from order creation to delivery
  - **Origin**: From delivery state time metrics in `core.py:update_all()`
  - **Calculation**: Average of full delivery time across all orders
  - **Frontend**: Key KPI formatted as MM:SS as `avgDeliveryTime`
  - **Network Mapping**: Maps to `service_level.avg_delivery_time`

- `pickup_wait_time` - Time spent waiting at pickup location
  - **Origin**: From delivery state time metrics in `core.py:update_all()`
  - **Calculation**: Average wait time at pickup across all orders
  - **Frontend**: Used in restaurant/store experience charts as `avgPickupWaitTime`

- `first_mile_time` - Time taken to reach pickup location
  - **Origin**: From delivery state time metrics in `core.py:update_all()`
  - **Calculation**: Average time from assignment to pickup arrival
  - **Frontend**: Used in time breakdown charts in advanced dashboard

- `last_mile_time` - Time taken to reach dropoff location
  - **Origin**: From delivery state time metrics in `core.py:update_all()`
  - **Calculation**: Average time from pickup completion to dropoff
  - **Frontend**: Used in time breakdown charts in advanced dashboard

- `final_mile_drop_time` - Time from arrival at dropoff to order completion
  - **Origin**: From delivery state time metrics in `core.py:update_all()`
  - **Calculation**: Average time from dropoff arrival to completion
  - **Frontend**: Used in time breakdown charts in advanced dashboard

- `order_creation_to_assignment` - Time from order creation to rider assignment
  - **Origin**: From delivery state time metrics in `core.py:update_all()`
  - **Calculation**: Average time between order creation and rider assignment
  - **Frontend**: Used in order lifecycle charts in advanced dashboard

- `total_time` - Total time in the system
  - **Origin**: Calculated in `core.py:update_all()`
  - **Calculation**: Sum of active and idle time
  - **Frontend**: Used in utilization calculations (not directly displayed)

- `active_time` - Time spent actively handling orders
  - **Origin**: Calculated in `core.py:update_all()`
  - **Calculation**: Total time riders spent on active tasks
  - **Frontend**: Used in rider utilization calculations (not directly displayed)

- `idle_time` - Time spent idle
  - **Origin**: Calculated in `core.py:update_all()`
  - **Calculation**: Total time riders spent in idle state
  - **Frontend**: Used in efficiency calculations (not directly displayed)

- ⚠️ `avg_rider_idle_time` - Average total rider idle time
  - **Status**: Defined but not directly calculated in current implementation
  - **Expected Calculation**: `idle_time / total_riders_created`
  - **Frontend**: Expected in time metrics section of advanced dashboard

- ⚠️ `wait_time_between_orders` - Average wait time between orders
  - **Status**: Defined but not currently calculated in core implementation
  - **Frontend**: Expected in time metrics section with time series chart

- ⚠️ `wait_until_reposition_or_assignment` - Wait time until reposition or order assignment
  - **Status**: Defined but not currently calculated in core implementation
  - **Frontend**: Expected in time metrics section with time series chart

## Service Level Metrics

- `pickup_sla_percentage` - Percentage of orders picked up within SLA time
  - **Origin**: From delivery state SLA metrics in `core.py:update_all()`
  - **Calculation**: (Orders picked up within SLA time / Total orders) × 100%
  - **Frontend**: Displayed in service level section as `pickupSlaPercentage`

- `delivery_sla_percentage` - Percentage of orders delivered within SLA time
  - **Origin**: From delivery state SLA metrics in `core.py:update_all()`
  - **Calculation**: (Orders delivered within SLA time / Total orders) × 100%
  - **Frontend**: Displayed in service level section as `deliverySlaPercentage`

- `sla_compliance` - Overall SLA compliance rate
  - **Origin**: From delivery state SLA metrics in `core.py:update_all()`
  - **Calculation**: Combined SLA compliance across all SLA types
  - **Frontend**: Used as key KPI in service level section of advanced dashboard

- ⚠️ `order_acceptance_rate` - Percentage of orders accepted by riders
  - **Status**: Defined but not currently calculated in the system
  - **Expected Calculation**: (Orders accepted / Orders assigned) × 100%
  - **Frontend**: Expected in advanced dashboard service level section

- ⚠️ `pickup_sla_performance` - Percentage of orders picked up within SLA time
  - **Status**: Duplicate of `pickup_sla_percentage`, network mapping defined but redundant
  - **Frontend**: Not expected separately from `pickup_sla_percentage`

- ⚠️ `delivery_sla_performance` - Percentage of orders delivered within SLA time
  - **Status**: Duplicate of `delivery_sla_percentage`, network mapping defined but redundant
  - **Frontend**: Not expected separately from `delivery_sla_percentage`

## Financial Metrics

- `avg_rider_earnings` - Average earnings per rider
  - **Origin**: Calculated via calculator in `core.py:_register_calculators()`
  - **Calculation**: `total_earnings / total_riders_created` if riders > 0
  - **Frontend**: Displayed with currency symbol in earnings section as `avgRiderEarnings`

- `earnings_per_hour` - Average earnings per hour
  - **Origin**: Calculated in `core.py:calculate_derived()`
  - **Calculation**: `total_earnings / (total_time / 3600)` (convert seconds to hours)
  - **Frontend**: Displayed with currency in riders section as `earningsPerHour`
  - **Network Mapping**: Maps to `financial.rider_earnings_per_hour`

- `earnings_per_order` - Average earnings per order
  - **Origin**: Calculated via calculator in `core.py:_register_calculators()`
  - **Calculation**: `total_earnings / completed_orders` if completed_orders > 0
  - **Frontend**: Used in financial metrics section of advanced dashboard
  - **Network Mapping**: Maps to `financial.earnings_per_order`

- `total_earnings` - Total earnings across all riders
  - **Origin**: Calculated in `core.py:update_all()`
  - **Calculation**: Currently uses `total_distance * 100.0` as a placeholder
  - **Frontend**: Displayed as total payments with ID `totalPayments`

- `earnings_per_km` - Average earnings per kilometer
  - **Origin**: Calculated via calculator in `core.py:_register_calculators()`
  - **Calculation**: `total_earnings / total_distance` if distance > 0
  - **Frontend**: Used in financial metrics section of advanced dashboard

- ⚠️ `cost_efficiency` - Earnings per order relative to distance
  - **Status**: Calculator defined but not fully implemented in UI displays
  - **Calculation**: `earnings_per_order / total_distance_per_order`
  - **Frontend**: Expected in financial section of advanced dashboard

- ⚠️ `earnings_per_day_per_rider` - Average earnings per day per rider
  - **Status**: Defined but not currently calculated
  - **Frontend**: Expected in financial section of advanced dashboard

- ⚠️ `earnings_per_hour_per_rider` - Average earnings per hour per rider
  - **Status**: Defined but not directly calculated, similar to `earnings_per_hour`
  - **Frontend**: Expected in financial section of advanced dashboard

- ⚠️ `earnings_per_km_all` - Average earnings per km (all kilometers)
  - **Status**: Duplicate of `earnings_per_km`, not separately calculated
  - **Frontend**: Expected in financial section with time series chart

- ⚠️ `earnings_per_km_fm_lm` - Average earnings per km (first mile + last mile only)
  - **Status**: Defined but not currently calculated
  - **Frontend**: Expected in financial section with time series chart

- ⚠️ `platform_earnings_comparison` - Earnings breakdown by platform
  - **Status**: Defined but not currently populated with actual data
  - **Frontend**: Expected in financial section of advanced dashboard

## Rider Efficiency Metrics

- `rider_utilization_rate` - Percentage of time riders are actively handling orders
  - **Origin**: Calculated in `core.py:calculate_derived()`
  - **Calculation**: `(active_time / total_time) * 100` if total_time > 0
  - **Frontend**: Key KPI displayed as percentage with ID `riderUtilization`
  - **Network Mapping**: Maps to `rider_efficiency.rider_utilization_rate`

- `orders_per_rider` - Average number of orders completed per rider
  - **Origin**: Defined in `categories.py` with dependencies
  - **Calculation**: `completed_orders / total_riders_created` if riders > 0
  - **Frontend**: Used in rider efficiency section as `avgOrdersPerRider`
  - **Network Mapping**: Maps to `rider_efficiency.orders_per_rider`

- ⚠️ `avg_orders_per_rider` - Average number of orders per rider
  - **Status**: Duplicate of `orders_per_rider`, not separately calculated
  - **Frontend**: Same as `orders_per_rider`, displayed as `avgOrdersPerRider`

- ⚠️ `total_rider_count` - Number of riders needed to fulfill all orders
  - **Status**: Defined but not separately calculated from `total_riders_created`
  - **Frontend**: Expected in rider efficiency section of advanced dashboard

- ⚠️ `platform_specific_rider_count` - Number of riders by platform
  - **Status**: Defined but not currently calculated in core metrics
  - **Frontend**: Expected in rider efficiency section of advanced dashboard

- `rider_time_distribution` - Breakdown of rider time spent in different states
  - **Origin**: Special calculation in `network.py:update_network_metrics()`
  - **Calculation**: Percentages of time in idle, moving, waiting, delivering states
  - **Frontend**: Displayed as pie chart in rider efficiency section of advanced dashboard

- ⚠️ `total_full_time_riders` - Total full time riders created (10-hour shifts)
  - **Status**: Defined but not currently tracked separately from total riders
  - **Frontend**: Expected in rider efficiency section of advanced dashboard

- ⚠️ `total_part_time_riders` - Total part time riders created (4-hour shifts)
  - **Status**: Defined but not currently tracked separately from total riders
  - **Frontend**: Expected in rider efficiency section of advanced dashboard

- ⚠️ `active_full_time_riders_per_hour` - Active full time riders per hour
  - **Status**: Defined but not currently calculated in the system
  - **Frontend**: Expected in rider metrics section with time series chart

- ⚠️ `active_part_time_riders_per_hour` - Active part time riders per hour
  - **Status**: Defined but not currently calculated in the system
  - **Frontend**: Expected in rider metrics section with time series chart

- ⚠️ `idle_vs_occupied_percentage` - Idle vs occupied rider percentage
  - **Status**: Defined but not directly calculated in current implementation
  - **Frontend**: Expected in rider metrics section with time series chart

- ⚠️ `riders_logged_off_per_hour` - Number of riders logged off in an hour
  - **Status**: Defined but not currently calculated in the system
  - **Frontend**: Expected in rider metrics section with time series chart

- ⚠️ `riders_spawned_per_hour` - Number of new riders created per hour
  - **Status**: Defined but not currently calculated in the system
  - **Frontend**: Expected in rider metrics section with time series chart

## Order Metrics

- `active_orders` - Number of active orders in the system
  - **Origin**: Calculated in `core.py:update_all()` from delivery state
  - **Calculation**: Count of orders not in terminal states
  - **Frontend**: Used in real-time metrics in advanced dashboard with time series chart
  - **Network Mapping**: Maps to `order_metrics.active_orders`

- `order_inflow_rate` - Number of orders per hour
  - **Origin**: Calculated in network-specific logic
  - **Calculation**: Orders created in last hour window
  - **Frontend**: Displayed in time series chart in order metrics section
  - **Network Mapping**: Maps to `order_metrics.order_inflow_rate`

- ⚠️ `order_density_heatmap` - Heatmap of order density
  - **Status**: Defined but placeholder in frontend, no actual data yet
  - **Frontend**: Expected as heatmap visualization in order metrics section

- ⚠️ `rider_supply_heatmap` - Heatmap of rider supply
  - **Status**: Defined but placeholder in frontend, no actual data yet
  - **Frontend**: Expected as heatmap visualization in order metrics section

- `order_status_counts` - Count of orders by status
  - **Origin**: Tracked in delivery state
  - **Calculation**: Counts orders grouped by current status
  - **Frontend**: Used in order breakdown charts in advanced dashboard

## Darkstore Metrics

- `darkstore_coverage` - Average number of riders covering each darkstore
  - **Origin**: From darkstore metrics in `core.py:update_all()`
  - **Calculation**: Sum of riders at darkstores / Number of darkstores
  - **Frontend**: Used in darkstore operations section of advanced dashboard
  - **Network Mapping**: Maps to `darkstore.darkstore_coverage`

- `avg_darkstore_queue` - Average number of riders in queue at darkstores
  - **Origin**: From darkstore metrics in `core.py:update_all()`
  - **Calculation**: Sum of queue lengths / Number of darkstores
  - **Frontend**: Used in darkstore operations charts of advanced dashboard
  - **Network Mapping**: Maps to `darkstore.darkstore_queue_length`

- `darkstore_wait_time` - Average time riders spend waiting at darkstores
  - **Origin**: From darkstore metrics in `core.py:update_all()`
  - **Calculation**: Total wait time / Number of darkstore visits
  - **Frontend**: Used in darkstore efficiency charts of advanced dashboard

- ⚠️ `darkstore_order_fulfillment` - Percentage of QC orders fulfilled by riders at darkstores
  - **Status**: Defined but not currently calculated in the system
  - **Frontend**: Expected in darkstore section of advanced dashboard

## Environmental Metrics

- `co2_emissions_total` - Total CO2 emissions in grams
  - **Origin**: Calculated in `core.py:update_all()`
  - **Calculation**: `total_distance * 100.0` (Assuming 100g CO2 per km)
  - **Frontend**: Used in environmental impact section of advanced dashboard
  - **Network Mapping**: Maps to `environmental_metrics.total_co2_emissions`

- `co2_emissions_per_order` - CO2 emissions per completed order
  - **Origin**: Derived calculator metric
  - **Calculation**: `co2_emissions_total / completed_orders` if orders > 0
  - **Frontend**: Used in environmental impact KPIs of advanced dashboard
  - **Network Mapping**: Maps to `environmental_metrics.co2_per_order`

## Prediction Metrics

- ⚠️ `demand_forecast_accuracy` - Accuracy of demand forecasting by time and location
  - **Status**: Defined but not currently calculated in the system
  - **Frontend**: Expected in prediction section of advanced dashboard

- ⚠️ `hotspot_prediction_accuracy` - Accuracy of predicted vs. actual hotspots
  - **Status**: Defined but not currently calculated in the system
  - **Frontend**: Expected in prediction section of advanced dashboard

- ⚠️ `rider_positioning_efficiency` - Effectiveness of rider positioning near demand
  - **Status**: Defined but not currently calculated in the system
  - **Frontend**: Expected in prediction section of advanced dashboard

## Other Metrics

- `rider_state_metrics` - Metrics about rider states
  - **Origin**: Tracked in delivery state
  - **Calculation**: Complex structure tracking rider state statistics
  - **Frontend**: Used in rider analytics views

- `rider_stats` - Detailed rider statistics
  - **Origin**: Tracked in delivery state
  - **Calculation**: Complex structure with per-rider metrics
  - **Frontend**: Used in rider detail views

- `platform_stats` - Platform-specific statistics
  - **Origin**: Tracked in delivery state
  - **Calculation**: Platform grouping of key metrics
  - **Frontend**: Used in platform comparison views, accessed via `platform_stats`

## Platform-Specific Metrics

- `zepto_riders` - Number of riders in the Zepto platform
  - **Origin**: Calculated in `platform_metrics.py:update_platform_metrics()`
  - **Calculation**: Count of riders with 'Zepto' platform attribute
  - **Frontend**: Displayed in Platform Riders section as `Zepto`

- `blinkit_riders` - Number of riders in the Blinkit platform
  - **Origin**: Calculated in `platform_metrics.py:update_platform_metrics()`
  - **Calculation**: Count of riders with 'Blinkit' platform attribute
  - **Frontend**: Displayed in Platform Riders section as `Blinkit`

- `instamart_riders` - Number of riders in the Instamart platform
  - **Origin**: Calculated in `platform_metrics.py:update_platform_metrics()`
  - **Calculation**: Count of riders with 'Instamart' platform attribute
  - **Frontend**: Displayed in Platform Riders section as `Instamart`

- `zomato_riders` - Number of riders in the Zomato platform
  - **Origin**: Calculated in `platform_metrics.py:update_platform_metrics()`
  - **Calculation**: Count of riders with 'Zomato' platform attribute
  - **Frontend**: Displayed in Platform Riders section as `Zomato`

- `swiggy_riders` - Number of riders in the Swiggy platform
  - **Origin**: Calculated in `platform_metrics.py:update_platform_metrics()`
  - **Calculation**: Count of riders with 'Swiggy' platform attribute
  - **Frontend**: Displayed in Platform Riders section as `Swiggy`

- `others_riders` - Number of riders in unspecified platforms
  - **Origin**: Calculated in `platform_metrics.py:update_platform_metrics()`
  - **Calculation**: Count of riders with 'Others' platform attribute or missing platform attribute
  - **Frontend**: Displayed in Platform Riders section as `Others`

- `zepto_avg_earnings` - Average earnings per Zepto rider
  - **Origin**: Calculated in `platform_metrics.py:calculate_platform_efficiency_metrics()`
  - **Calculation**: Sum of earnings for Zepto riders divided by number of Zepto riders
  - **Frontend**: Used in platform comparison charts in advanced dashboard

- `blinkit_avg_earnings` - Average earnings per Blinkit rider
  - **Origin**: Calculated in `platform_metrics.py:calculate_platform_efficiency_metrics()`
  - **Calculation**: Sum of earnings for Blinkit riders divided by number of Blinkit riders
  - **Frontend**: Used in platform comparison charts in advanced dashboard

## Specialized Time Metrics

- `food_pickup_time` - Average time spent waiting at restaurant pickups
  - **Origin**: Calculated in `time_metrics.py:calculate_pickup_time_by_type()`
  - **Calculation**: Average pickup wait time for orders with food/restaurant type 
  - **Frontend**: Displayed as formatted MM:SS time in `avgFoodPickupTime`

- `qc_pickup_time` - Average time spent waiting at quick commerce pickups
  - **Origin**: Calculated in `time_metrics.py:calculate_pickup_time_by_type()`
  - **Calculation**: Average pickup wait time for orders with QC/quickcommerce type
  - **Frontend**: Displayed as formatted MM:SS time in `avgQCPickupTime`

- `food_first_mile_time` - Average first mile time for food orders
  - **Origin**: Calculated in `time_metrics.py:calculate_first_mile_by_type()`
  - **Calculation**: Average time from assignment to pickup arrival for food orders
  - **Frontend**: Used in order type comparison in advanced dashboard

- `qc_first_mile_time` - Average first mile time for quick commerce orders
  - **Origin**: Calculated in `time_metrics.py:calculate_first_mile_by_type()`
  - **Calculation**: Average time from assignment to pickup arrival for QC orders
  - **Frontend**: Used in order type comparison in advanced dashboard

- `food_last_mile_time` - Average last mile time for food orders
  - **Origin**: Calculated in `time_metrics.py:calculate_last_mile_by_type()`
  - **Calculation**: Average time from pickup completion to dropoff for food orders
  - **Frontend**: Used in order type comparison in advanced dashboard

- `qc_last_mile_time` - Average last mile time for quick commerce orders
  - **Origin**: Calculated in `time_metrics.py:calculate_last_mile_by_type()`
  - **Calculation**: Average time from pickup completion to dropoff for QC orders
  - **Frontend**: Used in order type comparison in advanced dashboard

## Integration Flow

The complete flow of metrics through the system:

1. Raw data collected in `delivery_state` during simulation
2. `update_all_metrics()` called from server.py API endpoints
3. Core calculations performed in `MetricsManager.update_all()`
4. Specialized calculators called: `update_platform_metrics()` and `update_specialized_time_metrics()`
5. Values stored in central registry via `update_metric()`
6. Derived metrics calculated via calculator functions
7. For network view, `update_network_metrics()` maps central metrics to network format
8. Frontend receives metrics via API endpoints:
   - `/api/metrics` - Basic flat structure from `export_for_frontend()`
   - `/api/metrics/network` - Category-organized structure with time series
9. Frontend renders metrics in various dashboard components with proper formatting:
   - Time values in MM:SS format via `_format_time()`
   - Numbers with appropriate decimal places
   - Currency values with ₹ symbol

## Adding New Metrics

To add a new metric to the system, follow these steps:

1. **Define the metric** in `categories.py` with metadata:
   ```python
   'new_metric_name': {
       'category': 'appropriate_category',
       'description': 'Description of what the metric measures',
       'unit': 'appropriate_unit',
       'default_value': 0,
       'dependencies': ['dependency1', 'dependency2']  # Optional
   }
   ```

2. **Implement the calculation** using one of these approaches:
   - Add direct calculation in `core.py:update_all()` for metrics based on raw data
   - Add a calculator function in `core.py:_register_calculators()` for derived metrics:
     ```python
     self._registry._calculators['new_metric_name'] = lambda dep1, dep2: (
         calculation_formula_using_dependencies
     )
     ```
   - Create a specialized calculator in a separate module (like `platform_metrics.py` or `time_metrics.py`)

3. **Add frontend mapping** in `core.py:export_for_frontend()`:
   ```python
   'frontendElementId': format_appropriately(all_metrics.get('new_metric_name', default_value)),
   ```

4. **Update the documentation** in `available_metrics.md`:
   - Add the metric to the appropriate section
   - Document its origin, calculation method, and frontend usage
   - Update the frontend mapping table if it appears in the basic stats panel

5. **Add tests** in `test_metrics_integration.py` to verify:
   - Correct calculation of the new metric
   - Proper formatting for frontend display
   - Correct integration with dependent metrics

### Example: Adding a New Time-Based Metric

For example, to add a new metric that tracks average preparation time at restaurants:

1. **Define in categories.py**:
   ```python
   'restaurant_prep_time': {
       'category': 'time_metrics',
       'description': 'Average food preparation time at restaurants',
       'unit': 'seconds',
       'default_value': 0
   }
   ```

2. **Implement calculation in time_metrics.py**:
   ```python
   def calculate_restaurant_prep_time() -> float:
       """Calculate average restaurant preparation time."""
       prep_times = []
       
       with delivery_state._orders_lock:
           for order in delivery_state.orders.values():
               if order.get('status') in ['completed', 'delivering']:
                   if order.get('type') == 'food':
                       # Prep time is from order received to food ready
                       order_received = order.get('restaurant_received_time', 0)
                       food_ready = order.get('food_ready_time', 0)
                       
                       if order_received > 0 and food_ready > 0:
                           prep_time = food_ready - order_received
                           prep_times.append(prep_time)
       
       # Calculate average
       avg_prep_time = sum(prep_times) / len(prep_times) if prep_times else 0
       return avg_prep_time
   ```

3. **Update specialized_time_metrics function**:
   ```python
   def update_specialized_time_metrics() -> None:
       """Update specialized time metrics"""
       try:
           # Existing calculations...
           
           # Calculate restaurant prep time
           restaurant_prep = calculate_restaurant_prep_time()
           update_metric('restaurant_prep_time', restaurant_prep)
           
       except Exception as e:
           logger.error(f"Error updating specialized time metrics: {e}")
   ```

4. **Add to export_for_frontend**:
   ```python
   'avgPrepTime': self._format_time(all_metrics.get('restaurant_prep_time', 0.0)),
   ```

5. **Add tests**:
   ```python
   def test_restaurant_prep_time(self):
       """Test restaurant preparation time calculation and formatting"""
       # Set up test data
       delivery_state.orders['order3'] = {
           'status': 'completed',
           'type': 'food',
           'restaurant_received_time': 1000,
           'food_ready_time': 1180  # 3 minutes prep time
       }
       
       # Update metrics
       self.metrics_manager.update_all()
       
       # Export metrics for frontend
       frontend_metrics = self.metrics_manager.export_for_frontend()
       
       # Check restaurant prep time formatting
       self.assertEqual(frontend_metrics.get('avgPrepTime'), '3:00')
   ```

By following these steps consistently, the metrics system can be extended while maintaining proper integration and formatting throughout the application.

## Metrics Formatting

The metrics system now includes standardized formatting functions to ensure consistent representation in the frontend:

### Time Formatting

Time values are formatted using the `_format_time()` method in the MetricsManager class:

```python
def _format_time(self, seconds: float) -> str:
    """Format time in seconds to MM:SS format for frontend display."""
    if seconds is None:
        return "0:00"
    
    # Convert to integer seconds
    total_seconds = int(seconds)
    
    # Calculate minutes and remaining seconds
    minutes = total_seconds // 60
    remaining_seconds = total_seconds % 60
    
    # Format as MM:SS
    return f"{minutes}:{remaining_seconds:02d}"
```

This ensures consistent display of time values throughout the dashboard.

### Numeric Value Formatting

Numeric values are formatted according to their type:

- **Distance values**: 2 decimal places (e.g., 3.45 km)
- **Financial values**: 2 decimal places with ₹ symbol (e.g., ₹123.45)
- **Percentage values**: 1 decimal place with % symbol (e.g., 85.5%)
- **Count values**: Integer format (e.g., 42)
- **Ratio values**: 1 decimal place (e.g., 2.5)

The formatting is applied in the `export_for_frontend()` method:

```python
# Distance metrics with 2 decimal places
'avgFirstMile': round(all_metrics.get('avg_first_mile', 0.0), 2),
'avgLastMile': round(all_metrics.get('avg_last_mile', 0.0), 2),

# Financial metrics with 2 decimal places
'avgRiderEarnings': round(all_metrics.get('avg_rider_earnings', 0.0), 2),
'totalPayments': round(all_metrics.get('total_earnings', 0.0), 2),
```

## Calculation Improvements

Several improvements have been made to the calculation methods:

### Time Unit Standardization

Time calculations now consistently use seconds as the base unit:

- The `earnings_per_hour` calculation has been fixed to properly convert seconds to hours:
  ```python
  # Convert seconds to hours and calculate
  hours = total_time / 3600
  if hours > 0:
      earnings_per_hour = total_earnings / hours
  ```

### Order Type Classification

Order type classification for specialized metrics uses a robust approach:

1. Check explicit `type` attribute first:
   ```python
   order_type = order.get('type', 'food')
   ```

2. Fall back to merchant type if order type is not specified:
   ```python
   merchant_type = order.get('merchant_type', 'restaurant')
   if merchant_type in ['restaurant', 'cloud_kitchen']:
       food_pickup_times.append(pickup_time)
   else:
       qc_pickup_times.append(pickup_time)
   ```

### Platform Classification

Rider platform classification handles edge cases:

```python
platform = rider.get('platform', 'Others')
# Make sure we map to a supported platform
if platform not in SUPPORTED_PLATFORMS:
    platform = 'Others'
```

## Testing Approach

The metrics system now includes integration tests to verify the correct calculation and formatting of metrics:

```python
def test_platform_metrics_integration(self):
    """Test that platform metrics are calculated and formatted correctly"""
    # Update all metrics
    self.metrics_manager.update_all()
    
    # Export metrics for frontend
    frontend_metrics = self.metrics_manager.export_for_frontend()
    
    # Check platform-specific counts
    self.assertEqual(frontend_metrics.get('Zepto', 0), 2)
    self.assertEqual(frontend_metrics.get('Blinkit', 0), 1)
```

Tests verify:
- Platform metrics calculations
- Time metrics formatting (MM:SS)
- Numerical formatting with proper decimal places
- Correct mapping between backend metrics and frontend element IDs 