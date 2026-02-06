# Timeline Consistency Checklist

This checklist outlines the tasks required to ensure consistent timeline creation between food and QC orders in the simulation system.

## Backend Tasks

- [x] **Standardize Timestamp Generation**
  - [x] Review `rider_process` function in `backend/rider.py` to ensure consistent timestamp creation for all order types
  - [x] Add explicit timestamps for all delivery phases (assigned, moving to pickup, arrived at pickup, etc.)
  - [x] Ensure `get_simpy_now_formatted()` is used consistently for all timestamp generation

- [x] **QC Order Timeline Enhancement**
  - [x] Modify QC order processing to properly record all timeline events
  - [x] Add appropriate time delays between stages even if they occur quickly
  - [x] Create a validation function to ensure all required timestamps exist before completing an order

- [x] **Timeline Model Documentation**
  - [x] Document the expected timeline sequence for both food and QC orders
  - [x] Create a standard timeline model that applies to both order types
  - [x] Define minimum time intervals between events to prevent timestamp clustering

- [x] **Order Timeline Validation**
  - [x] Enhance `validate_timestamp_sequence` in `utils.py` to check for missing timestamps
  - [x] Add warnings for suspiciously close timestamps (events happening at exact same time)
  - [x] Implement automatic correction of invalid timestamp sequences

## Frontend Tasks

- [x] **UI Timeline Display Logic**
  - [x] Remove special case handling for QC orders in `handleOrderCompleted` method
  - [x] Standardize how missing timestamps are displayed in the UI
  - [x] Ensure consistent timeline visualization for all order types

- [x] **Order Timeline Data Structure**
  - [x] Update `generateOrderTimelineHTML` to handle both order types consistently
  - [x] Remove artificial timestamp creation in the frontend
  - [x] Ensure timeline items are spaced appropriately in the UI

- [x] **Platform-Agnostic Timeline Processing**
  - [x] Make timeline processing independent of platform type
  - [x] Create a single function to handle timeline events for all order types
  - [x] Remove conditional logic based on platform names

## QA and Testing

- [ ] **Timeline Event Testing**
  - [ ] Create test cases for food order timeline completion
  - [ ] Create test cases for QC order timeline completion
  - [ ] Verify all events appear in the correct sequence with appropriate timing

- [ ] **Order Flow Verification**
  - [ ] Test complete order lifecycle for food orders
  - [ ] Test complete order lifecycle for QC orders
  - [ ] Compare timestamps between both types to ensure consistency

- [ ] **Edge Case Handling**
  - [ ] Test order cancellation impact on timeline 
  - [ ] Test system restart impact on timelines
  - [ ] Test handling of missing or delayed timestamps

## Implementation Strategy

1. ✅ Start with backend changes to ensure proper timestamp generation
2. ✅ Update frontend to handle standardized timeline data
3. ✅ Add validation to catch and prevent inconsistencies
4. ⬜ Test with both food and QC orders to verify consistency 