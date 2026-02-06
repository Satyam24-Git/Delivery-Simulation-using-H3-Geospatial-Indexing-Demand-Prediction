# Network Mode Metrics Fix Checklist

## Issues Identified

1. **Time Tracking Not Populated**
   - Rider Utilization Rate shows 0.0
   - Time Distribution (idle, moving_to_pickup, waiting, delivering) all show 0.0%
   - Darkstore Wait Time shows 0.0

2. **Derived Calculations Not Working**
   - Empty Miles Percentage shows 0.0 despite Empty Miles Per Order/Rider having values
   - Total Distance Per Order shows 0.0 despite First/Last Mile having values
   - Financial metrics (earnings) all show 0.0

3. **Specific Metrics Showing Zeros When They Shouldn't**
   - Darkstore Coverage shows 0.0 despite Queue Length showing 1.0
   - Financial metrics show 0.0 despite distance metrics having values
   - Cost Efficiency calculations missing

## Fixes Required

1. **Fix Rider Stats Time Tracking**
   - Ensure time spent in each state is being tracked and stored in rider stats
   - Verify rider_stats contains total_time, active_time, and time for each state
   - Check state transition functions to ensure they log time properly

2. **Fix Network Metrics Calculations**
   - Fix utilization rate calculation to properly use active_time and total_time
   - Fix time distribution percentages calculation
   - Ensure total distance calculations combine first/last/empty miles correctly

3. **Fix Financial Metrics**
   - Ensure earnings are calculated based on distance metrics
   - Fix earnings per kilometer calculation
   - Fix cost efficiency calculation

4. **Fix Darkstore Metrics**
   - Ensure darkstore coverage is calculated correctly
   - Fix wait time calculation for darkstores

## Implementation Approach

1. Debug rider stats collection to identify missing time data
2. Add proper state transition time logging
3. Fix metrics calculation in update_network_metrics function
4. Test all metrics after changes to verify they display properly

## Verification Steps

1. Check Rider Efficiency metrics first to confirm time tracking works
2. Verify distance metrics are correctly calculated
3. Confirm financial metrics show non-zero values
4. Validate darkstore metrics 