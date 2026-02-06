# Network Mode Metrics Frontend Implementation

This document outlines the specific implementation changes required in the frontend to display our enhanced metrics and track progress toward our optimization hypotheses.

## Updates to `simple_delivery.html`

### 1. Add New Metric Cards to Stats Panel

```html
<!-- Add these stat cards to the existing stats-grid div -->
<div class="stat-card">
  <h4>Empty Miles Per Order</h4>
  <div class="stat-value" id="emptyMilesPerOrder">0.00</div>
  <div class="fleet-comparison" id="fleetEmptyMilesPerOrderComparison"></div>
</div>

<div class="stat-card">
  <h4>Rider Utilization</h4>
  <div class="stat-value" id="riderUtilization">0%</div>
  <div class="fleet-comparison" id="fleetRiderUtilizationComparison"></div>
</div>

<div class="stat-card">
  <h4>Earnings Per Hour</h4>
  <div class="stat-value" id="earningsPerHour">₹0.00</div>
  <div class="fleet-comparison" id="fleetEarningsPerHourComparison"></div>
</div>

<div class="stat-card">
  <h4>Empty Miles %</h4>
  <div class="stat-value" id="emptyMilesPercentage">0%</div>
  <div class="fleet-comparison" id="fleetEmptyMilesPercentageComparison"></div>
</div>

<div class="stat-card">
  <h4>Pickup SLA</h4>
  <div class="stat-value" id="pickupSlaPercentage">0%</div>
  <div class="fleet-comparison" id="fleetPickupSlaComparison"></div>
</div>

<div class="stat-card">
  <h4>Delivery SLA</h4>
  <div class="stat-value" id="deliverySlaPercentage">0%</div>
  <div class="fleet-comparison" id="fleetDeliverySlaComparison"></div>
</div>

<div class="stat-card">
  <h4>Avg Pickup Wait</h4>
  <div class="stat-value" id="avgPickupWaitTime">0:00</div>
  <div class="fleet-comparison" id="fleetAvgPickupWaitComparison"></div>
</div>

<div class="stat-card">
  <h4>Avg Delivery Time</h4>
  <div class="stat-value" id="avgDeliveryTime">0:00</div>
  <div class="fleet-comparison" id="fleetAvgDeliveryTimeComparison"></div>
</div>
```

### 2. Add Optimization Goals Section

```html
<!-- Add after the stats-grid div -->
<div class="optimization-goals">
  <h3 class="section-title">Optimization Goals</h3>
  <div class="goals-grid">
    <div class="goal-card">
      <div class="goal-info">
        <h4>Rider Reduction</h4>
        <div class="goal-target">Target: 25%</div>
        <div class="goal-current">Current: <span id="riderReductionCurrent">0%</span></div>
      </div>
      <div class="progress-container">
        <div class="progress-bar">
          <div class="progress" id="riderReductionProgress" style="width: 0%"></div>
        </div>
        <div class="progress-label">
          <span id="riderReductionProgressLabel">0%</span> Complete
        </div>
      </div>
    </div>
    
    <div class="goal-card">
      <div class="goal-info">
        <h4>Empty Miles Reduction</h4>
        <div class="goal-target">Target: 30%</div>
        <div class="goal-current">Current: <span id="emptyMilesReductionCurrent">0%</span></div>
      </div>
      <div class="progress-container">
        <div class="progress-bar">
          <div class="progress" id="emptyMilesReductionProgress" style="width: 0%"></div>
        </div>
        <div class="progress-label">
          <span id="emptyMilesReductionProgressLabel">0%</span> Complete
        </div>
      </div>
    </div>
    
    <div class="goal-card">
      <div class="goal-info">
        <h4>Earnings Increase</h4>
        <div class="goal-target">Target: 20%</div>
        <div class="goal-current">Current: <span id="earningsIncreaseCurrent">0%</span></div>
      </div>
      <div class="progress-container">
        <div class="progress-bar">
          <div class="progress" id="earningsIncreaseProgress" style="width: 0%"></div>
        </div>
        <div class="progress-label">
          <span id="earningsIncreaseProgressLabel">0%</span> Complete
        </div>
      </div>
    </div>
  </div>
</div>
```

### 3. Add Detailed Metrics Dashboard

```html
<!-- Add after the optimization-goals div -->
<div class="metrics-dashboard">
  <h3 class="section-title">Detailed Metrics</h3>
  <div class="metrics-tabs">
    <button class="tab-button active" data-tab="core">Core</button>
    <button class="tab-button" data-tab="riders">Riders</button>
    <button class="tab-button" data-tab="distance">Distance</button>
    <button class="tab-button" data-tab="earnings">Earnings</button>
    <button class="tab-button" data-tab="sla">Service</button>
    <button class="tab-button" data-tab="darkstore">Darkstores</button>
  </div>
  
  <div class="metrics-content">
    <div class="tab-panel active" id="corePanel">
      <div class="metrics-table">
        <table>
          <thead>
            <tr>
              <th>Metric</th>
              <th>Fleet</th>
              <th>Network</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody id="coreMetricsTable">
            <!-- Will be populated dynamically -->
          </tbody>
        </table>
      </div>
    </div>
    
    <div class="tab-panel" id="ridersPanel">
      <div class="metrics-table">
        <table>
          <thead>
            <tr>
              <th>Metric</th>
              <th>Fleet</th>
              <th>Network</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody id="riderMetricsTable">
            <!-- Will be populated dynamically -->
          </tbody>
        </table>
      </div>
    </div>
    
    <div class="tab-panel" id="distancePanel">
      <div class="metrics-table">
        <table>
          <thead>
            <tr>
              <th>Metric</th>
              <th>Fleet</th>
              <th>Network</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody id="distanceMetricsTable">
            <!-- Will be populated dynamically -->
          </tbody>
        </table>
      </div>
    </div>
    
    <div class="tab-panel" id="earningsPanel">
      <div class="metrics-table">
        <table>
          <thead>
            <tr>
              <th>Metric</th>
              <th>Fleet</th>
              <th>Network</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody id="earningsMetricsTable">
            <!-- Will be populated dynamically -->
          </tbody>
        </table>
      </div>
    </div>
    
    <div class="tab-panel" id="slaPanel">
      <div class="metrics-table">
        <table>
          <thead>
            <tr>
              <th>Metric</th>
              <th>Fleet</th>
              <th>Network</th>
              <th>Change</th>
            </tr>
          </thead>
          <tbody id="slaMetricsTable">
            <!-- Will be populated dynamically -->
          </tbody>
        </table>
      </div>
    </div>
    
    <div class="tab-panel" id="darkstorePanel">
      <div class="metrics-table">
        <table>
          <thead>
            <tr>
              <th>Darkstore</th>
              <th>Coverage</th>
              <th>Queue</th>
              <th>Wait Time</th>
            </tr>
          </thead>
          <tbody id="darkstoreMetricsTable">
            <!-- Will be populated dynamically -->
          </tbody>
        </table>
      </div>
    </div>
  </div>
</div>
```

### 4. Add CSS for New Components

```css
/* Optimization Goals Styles */
.optimization-goals {
  margin-top: 20px;
  background: #f9f9f9;
  border-radius: 8px;
  padding: 15px;
}

.goals-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 15px;
  margin-top: 10px;
}

.goal-card {
  background: white;
  border-radius: 6px;
  padding: 12px;
  box-shadow: 0 1px 3px rgba(0,0,0,0.1);
}

.goal-info {
  display: flex;
  flex-direction: column;
  margin-bottom: 10px;
}

.goal-info h4 {
  margin: 0 0 5px 0;
  font-size: 14px;
  font-weight: 600;
}

.goal-target, .goal-current {
  font-size: 12px;
  color: #555;
}

.progress-container {
  display: flex;
  flex-direction: column;
}

.progress-bar {
  height: 8px;
  background: #eee;
  border-radius: 4px;
  overflow: hidden;
}

.progress {
  height: 100%;
  background: #4CAF50;
  transition: width 0.3s ease;
}

.progress-label {
  font-size: 11px;
  color: #555;
  margin-top: 5px;
  text-align: right;
}

/* Metrics Dashboard Styles */
.metrics-dashboard {
  margin-top: 20px;
  background: #f9f9f9;
  border-radius: 8px;
  padding: 15px;
}

.metrics-tabs {
  display: flex;
  overflow-x: auto;
  margin-bottom: 15px;
  border-bottom: 1px solid #ddd;
}

.tab-button {
  padding: 8px 15px;
  border: none;
  background: none;
  cursor: pointer;
  font-size: 13px;
  color: #555;
  white-space: nowrap;
}

.tab-button.active {
  color: #2196F3;
  border-bottom: 2px solid #2196F3;
}

.metrics-content {
  position: relative;
}

.tab-panel {
  display: none;
}

.tab-panel.active {
  display: block;
}

.metrics-table {
  overflow-x: auto;
}

.metrics-table table {
  width: 100%;
  border-collapse: collapse;
}

.metrics-table th, .metrics-table td {
  text-align: left;
  padding: 8px;
  font-size: 12px;
  border-bottom: 1px solid #eee;
}

.metrics-table th {
  font-weight: 600;
  color: #555;
}

.positive-change {
  color: #4CAF50;
}

.negative-change {
  color: #F44336;
}

/* Add responsive layout for larger screens */
@media (min-width: 768px) {
  .goals-grid {
    grid-template-columns: repeat(3, 1fr);
  }
}
```

## Updates to JavaScript Functions

### 1. Add WebSocket Event Handlers

```javascript
// Add to the existing socket event listeners

// Update metrics handler
socket.on('metrics_update', function(data) {
  // Update existing metrics
  document.getElementById('totalOrders').innerText = data.total_orders;
  document.getElementById('completedOrders').innerText = data.completed_orders;
  document.getElementById('activeRiders').innerText = data.active_riders;
  document.getElementById('availableRiders').innerText = data.available_riders;
  document.getElementById('idleRiders').innerText = data.idle_riders;
  document.getElementById('totalRidersCreated').innerText = data.total_riders_created;
  document.getElementById('avgOrdersPerRider').innerText = data.avg_orders_per_rider.toFixed(1);
  document.getElementById('avgFirstMile').innerText = data.avg_first_mile.toFixed(2);
  document.getElementById('avgLastMile').innerText = data.avg_last_mile.toFixed(2);
  document.getElementById('avgEmptyMile').innerText = data.avg_empty_mile.toFixed(2);
  document.getElementById('avgRiderEarnings').innerText = '₹' + data.avg_rider_earnings.toFixed(2);
  
  // Update new metrics
  document.getElementById('emptyMilesPerOrder').innerText = data.empty_miles_per_order.toFixed(2);
  document.getElementById('riderUtilization').innerText = data.rider_utilization_rate.toFixed(1) + '%';
  document.getElementById('earningsPerHour').innerText = '₹' + data.earnings_per_hour.toFixed(2);
  document.getElementById('emptyMilesPercentage').innerText = data.empty_miles_percentage.toFixed(1) + '%';
  document.getElementById('pickupSlaPercentage').innerText = data.pickup_sla_percentage.toFixed(1) + '%';
  document.getElementById('deliverySlaPercentage').innerText = data.delivery_sla_percentage.toFixed(1) + '%';
  
  // Format time values as MM:SS
  const formatTime = (seconds) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, '0')}`;
  };
  
  document.getElementById('avgPickupWaitTime').innerText = formatTime(data.avg_pickup_wait_time);
  document.getElementById('avgDeliveryTime').innerText = formatTime(data.avg_delivery_time);
  
  // Update total payments
  document.getElementById('totalPayments').innerText = '₹' + data.total_payments.toFixed(2);
  
  // Update platform-specific rider counts
  updatePlatformRiderCounts(data.platform_stats);
  
  // Update detailed metrics tables if they're visible
  if (document.getElementById('corePanel').classList.contains('active')) {
    updateCoreMetricsTable(data);
  }
  
  // Update darkstore metrics if visible
  if (document.getElementById('darkstorePanel').classList.contains('active')) {
    updateDarkstoreMetricsTable(data.darkstore_coverage, data.darkstore_queue_length, data.avg_darkstore_wait_time);
  }
});

// Hypothesis metrics handler
socket.on('hypothesis_metrics', function(data) {
  // Update rider reduction goal
  updateGoalProgress('riderReduction', data.rider_count.change_pct, data.rider_count.progress_pct);
  
  // Update empty miles reduction goal
  updateGoalProgress('emptyMilesReduction', data.empty_miles_per_order.change_pct, data.empty_miles_per_order.progress_pct);
  
  // Update earnings increase goal
  updateGoalProgress('earningsIncrease', data.earnings_per_hour.change_pct, data.earnings_per_hour.progress_pct);
  
  // Also update comparison metrics tables if they're visible
  updateAllComparisonTables(data);
});
```

### 2. Helper Functions for UI Updates

```javascript
// Add these helper functions

function updateGoalProgress(goalId, changePct, progressPct) {
  // Update current percentage text
  document.getElementById(`${goalId}Current`).innerText = `${Math.abs(changePct).toFixed(1)}%`;
  
  // Update progress bar
  document.getElementById(`${goalId}Progress`).style.width = `${progressPct}%`;
  
  // Update progress label
  document.getElementById(`${goalId}ProgressLabel`).innerText = `${Math.floor(progressPct)}%`;
  
  // Update progress bar color based on progress
  const progressBar = document.getElementById(`${goalId}Progress`);
  if (progressPct < 25) {
    progressBar.style.background = '#F44336'; // Red
  } else if (progressPct < 50) {
    progressBar.style.background = '#FF9800'; // Orange
  } else if (progressPct < 75) {
    progressBar.style.background = '#FFC107'; // Yellow
  } else {
    progressBar.style.background = '#4CAF50'; // Green
  }
}

function updatePlatformRiderCounts(platformStats) {
  // Update platform-specific rider counts
  document.getElementById('zeptoRiders').innerText = (platformStats.zepto || {}).total_riders || 0;
  document.getElementById('blinkitRiders').innerText = (platformStats.blinkit || {}).total_riders || 0;
  document.getElementById('instamartRiders').innerText = (platformStats.instamart || {}).total_riders || 0;
  document.getElementById('zomatoRiders').innerText = (platformStats.zomato || {}).total_riders || 0;
  document.getElementById('swiggyRiders').innerText = (platformStats.swiggy || {}).total_riders || 0;
  
  // Calculate "other" riders
  let otherCount = 0;
  for (const platform in platformStats) {
    if (!['zepto', 'blinkit', 'instamart', 'zomato', 'swiggy'].includes(platform)) {
      otherCount += (platformStats[platform] || {}).total_riders || 0;
    }
  }
  document.getElementById('otherRiders').innerText = otherCount;
}

function updateCoreMetricsTable(data) {
  const tableBody = document.getElementById('coreMetricsTable');
  tableBody.innerHTML = ''; // Clear existing rows
  
  // Add rows for core metrics
  addMetricRow(tableBody, 'Total Orders', data.total_orders);
  addMetricRow(tableBody, 'Completed Orders', data.completed_orders);
  addMetricRow(tableBody, 'Total Riders', data.total_riders_created);
  addMetricRow(tableBody, 'Active Riders', data.active_riders);
  addMetricRow(tableBody, 'Available Riders', data.available_riders);
  addMetricRow(tableBody, 'Rider Utilization', data.rider_utilization_rate.toFixed(1) + '%');
  addMetricRow(tableBody, 'Orders Per Rider', data.avg_orders_per_rider.toFixed(1));
}

function addMetricRow(tableBody, label, value, fleetValue = null, changePct = null) {
  const row = document.createElement('tr');
  
  // Create label cell
  const labelCell = document.createElement('td');
  labelCell.textContent = label;
  row.appendChild(labelCell);
  
  // Create fleet value cell if provided
  if (fleetValue !== null) {
    const fleetCell = document.createElement('td');
    fleetCell.textContent = fleetValue;
    row.appendChild(fleetCell);
  } else {
    // If no fleet value, this is a single mode display
    const valueCell = document.createElement('td');
    valueCell.textContent = value;
    valueCell.colSpan = 3;
    row.appendChild(valueCell);
    tableBody.appendChild(row);
    return;
  }
  
  // Create network value cell
  const networkCell = document.createElement('td');
  networkCell.textContent = value;
  row.appendChild(networkCell);
  
  // Create change percentage cell if provided
  if (changePct !== null) {
    const changeCell = document.createElement('td');
    changeCell.textContent = changePct.toFixed(1) + '%';
    
    // Add color coding
    if (changePct > 0) {
      changeCell.classList.add('positive-change');
      changeCell.textContent = '+' + changeCell.textContent;
    } else if (changePct < 0) {
      changeCell.classList.add('negative-change');
    }
    
    row.appendChild(changeCell);
  }
  
  tableBody.appendChild(row);
}

function updateDarkstoreMetricsTable(coverage, queueLength, avgWaitTime) {
  const tableBody = document.getElementById('darkstoreMetricsTable');
  tableBody.innerHTML = ''; // Clear existing rows
  
  // Add rows for each darkstore
  for (const darkstoreId in coverage) {
    const row = document.createElement('tr');
    
    // Darkstore ID/name
    const nameCell = document.createElement('td');
    nameCell.textContent = `Darkstore ${darkstoreId}`;
    row.appendChild(nameCell);
    
    // Coverage (riders at darkstore)
    const coverageCell = document.createElement('td');
    coverageCell.textContent = coverage[darkstoreId] || 0;
    row.appendChild(coverageCell);
    
    // Queue length
    const queueCell = document.createElement('td');
    queueCell.textContent = queueLength[darkstoreId] || 0;
    row.appendChild(queueCell);
    
    // Wait time (if available per darkstore, otherwise use average)
    const waitCell = document.createElement('td');
    const waitTime = avgWaitTime; // In a more detailed implementation, this could be per-darkstore
    waitCell.textContent = formatTime(waitTime);
    row.appendChild(waitCell);
    
    tableBody.appendChild(row);
  }
}

function updateAllComparisonTables(data) {
  // Update core metrics comparison
  const coreTable = document.getElementById('coreMetricsTable');
  coreTable.innerHTML = '';
  
  addComparisonRow(coreTable, 'Total Riders', data.rider_count.fleet, data.rider_count.network, data.rider_count.change_pct);
  addComparisonRow(coreTable, 'Empty Miles Per Order', data.empty_miles_per_order.fleet.toFixed(2), data.empty_miles_per_order.network.toFixed(2), data.empty_miles_per_order.change_pct);
  addComparisonRow(coreTable, 'Earnings Per Hour', '₹' + data.earnings_per_hour.fleet.toFixed(2), '₹' + data.earnings_per_hour.network.toFixed(2), data.earnings_per_hour.change_pct);
  
  // Similar updates for other tables would go here
}

function addComparisonRow(tableBody, label, fleetValue, networkValue, changePct) {
  const row = document.createElement('tr');
  
  // Label
  const labelCell = document.createElement('td');
  labelCell.textContent = label;
  row.appendChild(labelCell);
  
  // Fleet value
  const fleetCell = document.createElement('td');
  fleetCell.textContent = fleetValue;
  row.appendChild(fleetCell);
  
  // Network value
  const networkCell = document.createElement('td');
  networkCell.textContent = networkValue;
  row.appendChild(networkCell);
  
  // Change percentage
  const changeCell = document.createElement('td');
  changeCell.textContent = changePct.toFixed(1) + '%';
  
  // Color code the change
  if (changePct > 0) {
    changeCell.classList.add('positive-change');
    changeCell.textContent = '+' + changeCell.textContent;
  } else if (changePct < 0) {
    changeCell.classList.add('negative-change');
  }
  
  row.appendChild(changeCell);
  tableBody.appendChild(row);
}

function formatTime(seconds) {
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}
```

### 3. Tab Switching Functionality

```javascript
// Add event listeners for tab switching
document.addEventListener('DOMContentLoaded', function() {
  // Get all tab buttons
  const tabButtons = document.querySelectorAll('.tab-button');
  
  // Add click handlers to each tab button
  tabButtons.forEach(button => {
    button.addEventListener('click', function() {
      // Remove active class from all buttons
      tabButtons.forEach(btn => btn.classList.remove('active'));
      
      // Add active class to clicked button
      this.classList.add('active');
      
      // Get the tab ID to show
      const tabId = this.getAttribute('data-tab');
      
      // Hide all tab panels
      const tabPanels = document.querySelectorAll('.tab-panel');
      tabPanels.forEach(panel => panel.classList.remove('active'));
      
      // Show the selected tab panel
      document.getElementById(`${tabId}Panel`).classList.add('active');
      
      // Refresh the data in the visible panel
      refreshActiveTabData();
    });
  });
  
  function refreshActiveTabData() {
    // This will be called when switching tabs to ensure data is up-to-date
    
    // Get the active tab
    const activeTab = document.querySelector('.tab-button.active').getAttribute('data-tab');
    
    // Refresh data based on active tab
    switch (activeTab) {
      case 'core':
        // Refresh core metrics table
        // (This would be populated with actual data)
        break;
      case 'riders':
        // Refresh rider metrics
        break;
      case 'distance':
        // Refresh distance metrics
        break;
      case 'earnings':
        // Refresh earnings metrics
        break;
      case 'sla':
        // Refresh SLA metrics
        break;
      case 'darkstore':
        // Refresh darkstore metrics
        break;
    }
  }
});
```

## Integration with Export Functionality

```javascript
// Add export button handler
document.getElementById('exportExcelBtn').addEventListener('click', function() {
  // Make API request to get metrics export
  fetch('/api/metrics/export')
    .then(response => response.json())
    .then(data => {
      // Convert to Excel format (could use a library like SheetJS)
      // For now, we'll just alert that the export was successful
      alert('Metrics exported successfully!');
      
      // In a real implementation, you would:
      // 1. Process the data into Excel format
      // 2. Create a download link
      // 3. Trigger the download
    })
    .catch(error => {
      console.error('Error exporting metrics:', error);
      alert('Failed to export metrics.');
    });
});
```

## Responsive Design Considerations

```javascript
// Add window resize handler to adjust layout
window.addEventListener('resize', function() {
  const width = window.innerWidth;
  
  // Adjust dashboard layout based on screen width
  if (width < 768) {
    // Mobile layout adjustments
    document.querySelectorAll('.goals-grid').forEach(grid => {
      grid.style.gridTemplateColumns = '1fr';
    });
  } else {
    // Desktop layout
    document.querySelectorAll('.goals-grid').forEach(grid => {
      grid.style.gridTemplateColumns = 'repeat(3, 1fr)';
    });
  }
});
```

## Implementation Steps

1. **Add New HTML Elements**
   - Add stat cards for core metrics
   - Add optimization goals section
   - Add detailed metrics dashboard
   - Add CSS styling for new components

2. **Enhance JavaScript**
   - Add WebSocket event handlers
   - Implement helper functions for UI updates
   - Add tab switching functionality
   - Integrate with export functionality

3. **Test and Refine**
   - Verify data correctly displays
   - Test responsive layout
   - Validate A/B comparison calculations
   - Ensure real-time updates work properly 