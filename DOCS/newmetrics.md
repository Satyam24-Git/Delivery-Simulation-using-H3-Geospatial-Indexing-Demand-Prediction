# Network Mode Dashboard Metrics

## Order Metrics
- [x] Order inflow rate - number of orders per hr (need graph) (Implemented: Calculated in network_mode_metrics.py and displayed with graph)
- [x] Active orders (need graph) (Implemented: Tracks non-terminal orders and displays with graph)
- [ ] order density vs rider supply heatmap (need two toggleable heatmaps) (Placeholder implemented but needs mapping library)
- [x] avg orders/rider/hour (Implemented: "Avg Orders/Rider" in stats panel, calculated in backend/metrics.py)

## Time Metrics
- [x] order creation to assignment time (need graph) (Implemented: Calculated from order timestamps and displayed with graph)
- [x] first mile time (need graph) (Implemented: Calculated from assigned_at to pickup_arrived_at timestamps with graph)
- [x] pickup wait time (need graph) (Implemented: Calculated from pickup timestamps and displayed with graph)
- [x] last mile time (need graph) (Implemented: Calculated from pickup to dropoff timestamps with graph)
- [x] final mile drop time (need graph) (Implemented: Calculated from dropoff timestamps and displayed with graph)
- [ ] wait time until reposition or order assignment (need graph) (Placeholder implemented but needs more data)
- [ ] avg wait time between orders (need graph) (Placeholder implemented but needs more data)
- [x] avg total rider idle time hh:mm (Implemented: Calculated from rider stats and displayed with graph)

## Distance Metrics
- [x] Distance to nearest rider at pickup (need graph) (Implemented: Calculated for active orders and displayed with graph)
- [x] Duration to nearest rider at pickup (need graph) (Implemented: Calculated from distance metrics and displayed with graph)
- [x] avg rider total first mile (Implemented: Calculated in backend/metrics.py as "Avg First Mile (km)")
- [x] avg rider total last mile (Implemented: Calculated in backend/metrics.py as "Avg Last Mile (km)")
- [x] avg rider total empty mile (Implemented: Calculated in backend/metrics.py as "Avg Empty Mile (km)")
- [x] avg rider total distance (Implemented: Calculated in backend/metrics.py and stored in rider stats)

## Rider Metrics
- [x] idle vs occupied rider percentage (need graph) (Implemented: Calculated and displayed with graph)
- [ ] riders spawned per hour (need graph) (Placeholder implemented but needs timestamp tracking)
- [ ] number of riders logged off in an hour (need graph) (Placeholder implemented but needs status change tracking)
- [ ] active full time riders per hour (need graph) (Placeholder implemented but needs rider type data)
- [ ] active part time riders per hour (need graph) (Placeholder implemented but needs rider type data)
- [ ] total full time riders created (Placeholder implemented but needs rider type tracking)
- [ ] total part time riders created (Placeholder implemented but needs rider type tracking)

## Earnings Metrics
- [x] avg earnings per hour per rider (need graph) (Implemented: Calculated from rider earnings and time data with graph)
- [x] avg earnings per day per rider (Implemented: Calculated from rider earnings in network_mode_metrics.py)
- [x] avg earnings per km (all) (need graph) (Implemented: Calculated from total earnings and distance with graph)
- [x] avg earnings per km (fm+lm) (need graph) (Implemented: Calculated from earnings and first+last mile distance with graph)

## Environmental Metrics
- [x] emissions calculation (Implemented: Basic CO2 calculation based on distance)
- [x] gm of CO2 emissions total (Implemented: Calculated with 100g CO2 per km factor)

## Additional Metrics Currently Tracked in Dashboard
- [x] rider_utilization_rate (%) (Implemented: Calculated in backend/network_mode_metrics.py)
- [x] active_rider_percentage (%) (Implemented: Calculated in backend/network_mode_metrics.py)
- [x] SLA compliance (%) (Implemented: Calculated in backend/metrics.py and network_mode_metrics.py)
- [x] darkstore_coverage (%) (Implemented: Calculated in backend/network_mode_metrics.py)
- [x] avg_darkstore_queue (Implemented: Calculated in backend/network_mode_metrics.py)
- [x] darkstore_wait_time (min) (Implemented: Calculated in backend/network_mode_metrics.py)
- [x] earnings_per_order (₹) (Implemented: Calculated in backend/network_mode_metrics.py)
- [x] empty_miles_percentage (%) (Implemented: Calculated in backend/network_mode_metrics.py)
- [x] empty_miles_per_order (Implemented: Calculated in backend/network_mode_metrics.py)
- [x] empty_miles_per_rider (Implemented: Calculated in backend/network_mode_metrics.py)
- [x] cost_efficiency (Implemented: Calculated in backend/network_mode_metrics.py)
- [x] repositioning_distance (Implemented: Calculated in backend/network_mode_metrics.py)

# Implementation Status and Task Checklist

## Frontend Implementation Status
All metrics are technically present in the frontend, but several have issues or show placeholder/estimated values instead of accurate data.

## Critical Fixes Needed

### Metric Calculation Issues
- [ ] **Fix rider utilization rate calculation**
  - Currently showing zero values
  - Fix time tracking in rider state changes
  - Add debug logging to trace active_time and total_time calculation
  
- [ ] **Fix first mile and last mile efficiency metrics**
  - Currently showing zero values
  - Ensure distance metrics are properly updated during rider movements
  - Verify metrics aggregation in network_mode_metrics.py

- [ ] **Implement proper tracking for all rider time phases**
  - Add granular state tracking for all time phases
  - Update time calculation in metrics.py

- [ ] **Decide on empty miles per order metric**
  - Either remove as per comments or fix implementation

### Missing Implementations
- [ ] **Implement order density vs rider supply heatmap visualization**
  - Add mapping library integration
  - Create toggleable UI for the two heatmaps
  - Connect to backend location data

- [ ] **Complete wait time metrics implementation**
  - Implement proper data collection for wait time until reposition/assignment
  - Implement proper data collection for avg wait time between orders

- [ ] **Implement proper rider type tracking**
  - Add explicit rider type field in rider creation
  - Update metrics calculations to use actual rider type instead of estimates
  - Implement time-based tracking for riders spawned/logged off per hour

### Enhancement Tasks
- [ ] **Add comprehensive validation for all metrics**
  - Add sanity checks for value ranges
  - Add alerting for potentially incorrect metric values

- [ ] **Improve metrics visualization**
  - Add trend indicators for key metrics
  - Improve chart readability and interactions

- [ ] **Add exportable metrics reports**
  - Create downloadable reports with key metrics


