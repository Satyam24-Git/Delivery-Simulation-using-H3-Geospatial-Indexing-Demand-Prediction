# Metrics System Implementation and Fixes

## Overview

This README explains the implementation changes made to the metrics system to address discrepancies between backend calculations and frontend display requirements identified in an audit.

## Key Changes

### 1. New Files Added

- **stats_panel_plan.md**: Comprehensive plan outlining all fixes and implementation details
- **platform_metrics.py**: Implementation for platform-specific rider metrics
- **time_metrics.py**: Implementation for specialized time metrics (food vs QC)
- **test_metrics_integration.py**: Integration tests for the new metrics system

### 2. Core Modifications

- Updated `export_for_frontend()` in core.py to:
  - Use camelCase IDs matching the frontend elements
  - Apply proper formatting to metrics (decimal places, time formats)
  - Include specialized platform rider counts
  - Add food vs QC pickup time metrics

- Fixed time unit handling in calculations:
  - Added proper time formatting function for MM:SS display
  - Standardized time unit conversions

- Added integration hooks for platform and time metrics:
  - Updated `update_all()` to call specialized metric calculators

### 3. Frontend Integration

The metrics now properly map to the frontend dashboard elements, including:

- **Platform Riders section**:
  - Zepto, Blinkit, Instamart, Zomato, Swiggy, Others counts
  - Derived from rider platform attributes

- **Food vs QC Pickup Times**:
  - avgFoodPickupTime - Average time spent waiting at restaurant pickups
  - avgQCPickupTime - Average time spent waiting at quick commerce pickups

- **Properly Formatted Metrics**:
  - Distance metrics with 2 decimal places (km)
  - Financial metrics with 2 decimal places (₹)
  - Time metrics in MM:SS format
  - Percentages with 1 decimal place

## How It Works

### Platform Metrics Processing

1. `update_platform_metrics()` collects rider counts by platform
2. Each platform's rider count is stored as a separate metric
3. Data is formatted for frontend display in `export_platform_metrics_for_frontend()`
4. Integration happens in `core.py:update_all()` and `export_for_frontend()`

### Time Metrics Processing

1. `update_specialized_time_metrics()` separates orders by type (food vs QC)
2. Calculates average pickup times for each order type 
3. Also calculates first and last mile times by order type
4. Time values are properly formatted for display in `_format_time()`

### Frontend ID Mapping

The metrics are now directly mapped to frontend element IDs with proper naming conventions:
- Backend: `total_orders` → Frontend: `totalOrders`
- Backend: `pickup_wait_time` → Frontend: `avgPickupWaitTime`

## Testing

The integration tests verify:
1. Platform metrics calculations and frontend formatting
2. Time metrics calculations and MM:SS formatting
3. Proper decimal place formatting for numerical values
4. Correct mapping from backend metrics to frontend element IDs

## Next Steps

1. Run the unit and integration tests to verify all changes
2. Update the available_metrics.md documentation to reflect new implementations
3. Continue addressing any additional metrics discrepancies as outlined in stats_panel_plan.md 