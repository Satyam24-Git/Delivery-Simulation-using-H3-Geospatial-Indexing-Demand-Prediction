// advancedMetricsDashboard.js

export class AdvancedMetricsDashboard {
    constructor(socket) {
        this.socket = socket;
        this.metricsData = null;
        this.timeSeriesData = null;
        this.charts = {}; // Store chart instances for updates
        this.currentCategory = 'rider_efficiency'; // Default category to show first
        this.modal = document.getElementById('advancedMetricsModal');
        this.metricsContainer = document.getElementById('metrics-container');
        this.loadingIndicator = document.getElementById('metrics-loading');
        this.refreshInterval = null; // For automatic refresh
        
        // Set up socket listener for real-time metrics updates
        this.socket.on('network_mode_metrics_update', (data) => {
            // Only process if the dashboard is open
            if (this.modal.classList.contains('active') && data.metrics && data.time_series) {
                this.metricsData = data.metrics;
                this.timeSeriesData = data.time_series;
                this.renderMetricsContent();
            }
        });
        
        // Color schemes for charts - updated to match dark theme
        this.timeDistributionColors = {
            idle: '#f7b500', // Matches the app's primary gold/yellow accent color
            moving_to_pickup: '#3b82f6', // Blue
            waiting: '#22c55e', // Green
            delivering: '#a855f7' // Purple
        };
        
        // Chart colors for line graphs
        this.chartColors = [
            '#3b82f6', // Blue
            '#f7b500', // Yellow
            '#22c55e', // Green
            '#a855f7', // Purple
            '#ef4444', // Red
            '#10b981', // Emerald
            '#f97316', // Orange
            '#8b5cf6'  // Violet
        ];
        
        // Units for different metric types
        this.metricUnits = {
            // Rider efficiency metrics
            'rider_utilization_rate': '%',
            'active_rider_percentage': '%',
            'orders_per_rider': '',
            'total_rider_count': '',
            
            // Distance metrics
            'first_mile_efficiency': 'km',
            'last_mile_efficiency': 'km',
            'empty_miles_per_order': 'km',
            'empty_miles_percentage': '%',
            'total_distance_per_order': 'km',
            
            // Financial metrics
            'earnings_per_kilometer': '₹/km',
            'earnings_per_order': '₹',
            'earnings_per_hour': '₹/hr',
            'avg_rider_earnings_per_hour': '₹/hr',
            'avg_rider_earnings_total': '₹',
            'earnings_to_distance_ratio': '₹/km',
            
            // Darkstore metrics
            'darkstore_coverage': '%',
            'avg_darkstore_queue': '',
            'darkstore_wait_time': 'min',
            
            // Time metrics
            'avg_pickup_time': 'min',
            'avg_delivery_time': 'min',
            'order_creation_to_assignment': 'min',
            'first_mile_time': 'min',
            'pickup_wait_time': 'min',
            'last_mile_time': 'min',
            'final_mile_drop_time': 'min',
            'wait_until_reposition_or_assignment': 'min',
            'wait_time_between_orders': 'min',
            'avg_rider_idle_time': 'min',
            
            // Distance metrics
            'distance_to_nearest_rider': 'km',
            'duration_to_nearest_rider': 'min',
            'avg_rider_first_mile': 'km',
            'avg_rider_last_mile': 'km',
            'avg_rider_empty_mile': 'km',
            'avg_rider_total_distance': 'km',
            
            // Order metrics
            'order_inflow_rate': 'orders/hr',
            'active_orders': '',
            
            // Rider metrics
            'idle_vs_occupied_percentage': '%',
            'riders_spawned_per_hour': '',
            'riders_logged_off_per_hour': '',
            'active_full_time_riders_per_hour': '',
            'active_part_time_riders_per_hour': '',
            
            // Earnings metrics
            'avg_rider_earnings_per_hour': '₹/hr',
            'avg_rider_earnings_total': '₹',
            'earnings_to_distance_ratio': '₹/km',
            
            // Environmental metrics
            'total_co2_emissions': 'g',
            
            // SLA metrics
            'sla_compliance': '%',
            
            // Default unit (empty string)
            'default': ''
        };
        
        // Set up event listeners for dashboard open/close
        this.setupEventListeners();
    }
    
    setupEventListeners() {
        // Get dashboard open button and close button
        const openButton = document.getElementById('openAdvancedMetrics');
        const closeButton = document.getElementById('closeAdvancedMetrics');
        
        // Add event listener to open button
        if (openButton) {
            openButton.addEventListener('click', () => this.openDashboard());
        }
        
        // Add event listener to close button
        if (closeButton) {
            closeButton.addEventListener('click', () => this.closeDashboard());
        }
        
        // Create refresh button
        const navBar = document.querySelector('.metrics-nav');
        if (navBar) {
            // Add refresh button to metrics navigation
            const refreshButton = document.createElement('button');
            refreshButton.id = 'refreshMetrics';
            refreshButton.className = 'metrics-refresh-button';
            refreshButton.innerHTML = '<span class="material-icons">refresh</span>';
            refreshButton.title = 'Refresh metrics data and charts';
            navBar.appendChild(refreshButton);
            
            // Add event listener to refresh button
            refreshButton.addEventListener('click', (e) => {
                e.preventDefault();
                
                // Show loading state
                this.metricsContainer.style.display = 'none';
                this.loadingIndicator.style.display = 'block';
                
                // Call the server refresh endpoint
                fetch('/api/metrics/refresh')
                    .then(response => response.json())
                    .then(() => this.fetchMetricsData())
                    .catch(err => {
                        console.error("Error refreshing metrics:", err);
                        this.metricsContainer.style.display = 'block';
                        this.loadingIndicator.style.display = 'none';
                    });
            });
        }
        
        // Set up category navigation
        document.querySelectorAll('.metrics-nav-button').forEach(button => {
            button.addEventListener('click', () => {
                // Update active button
                document.querySelectorAll('.metrics-nav-button').forEach(btn => {
                    btn.classList.remove('active');
                });
                button.classList.add('active');
                
                // Update current category and render content
                this.currentCategory = button.getAttribute('data-category');
                this.renderMetricsContent();
            });
        });
    }
    
    openDashboard() {
        // Show modal
        this.modal.classList.add('active');
        
        // Add modal-open class to body for blur effect
        document.body.classList.add('modal-open');
        
        // Show loading indicator
        this.loadingIndicator.style.display = 'block';
        this.metricsContainer.style.display = 'none';
        
        // Fetch latest metrics data
        this.fetchMetricsData();
        
        // Ask server to send latest metrics
        this.socket.emit('get_network_metrics');
        
        // Set up automatic refreshing if the dashboard stays open
        this.setupAutoRefresh();
    }
    
    setupAutoRefresh() {
        // Clear any existing refresh interval
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
        }
        
        // Set up a new refresh interval - refresh every 10 seconds if the dashboard is open
        this.refreshInterval = setInterval(() => {
            if (this.modal.classList.contains('active')) {
                this.fetchMetricsData();
            } else {
                // If modal is closed, stop the refresh
                clearInterval(this.refreshInterval);
                this.refreshInterval = null;
            }
        }, 10000);
    }
    
    closeDashboard() {
        // Clean up charts when dashboard is closed
        this.destroyCharts();
        this.modal.classList.remove('active');
        
        // Remove modal-open class from body
        document.body.classList.remove('modal-open');
        
        // Clean up refresh interval
        if (this.refreshInterval) {
            clearInterval(this.refreshInterval);
            this.refreshInterval = null;
        }
    }
    
    fetchMetricsData() {
        // Send a request to get the latest metrics data
        this.socket.emit('get_network_metrics');
        
        // Listen for the response
        this.socket.once('network_mode_metrics_update', (data) => {
            // Update our data
            this.metricsData = data.metrics;
            this.timeSeriesData = data.time_series;
            
            // Normalize time series data if needed
            this.normalizeTimeSeriesData();
            
            // Render the metrics view
            this.renderMetricsContent();
        });
    }
    
    renderMetricsContent() {
        // If no data, show loading
        if (!this.metricsData) {
            this.loadingIndicator.style.display = 'block';
            this.metricsContainer.style.display = 'none';
            return;
        }
        
        // Hide loading indicator and show metrics container
        this.loadingIndicator.style.display = 'none';
        this.metricsContainer.style.display = 'block';
        
        // Skip rendering original distance metrics as requested
        if (this.currentCategory === 'distance_metrics') {
            this.metricsContainer.innerHTML = `<div class="no-data-message">Distance metrics have been disabled in the dashboard view.</div>`;
            return;
        }
        
        // Handle the new distance analysis category
        if (this.currentCategory === 'distance_analysis') {
            this.renderDistanceAnalytics();
            return;
        }
        
        // Check if we have any real metrics data
        const hasRealData = this.hasAnyRealMetricData();
        if (!hasRealData) {
            this.showNoDataMessage();
            return;
        }
        
        // Get the data for the current category
        const categoryData = this.metricsData[this.currentCategory];
        if (!categoryData || !categoryData.metrics) {
            this.metricsContainer.innerHTML = `<div class="no-data-message">No data available for ${this.formatMetricKey(this.currentCategory)}</div>`;
            return;
        }
        
        // Start building HTML content
        let html = `
            <div class="metrics-section">
                <h2>${categoryData.title || this.formatMetricKey(this.currentCategory)}</h2>
                <div class="metrics-grid">
        `;
        
        // Render content based on category
        if (this.currentCategory === 'time_metrics') {
            html += this.renderTimeMetrics(categoryData);
        } else if (this.currentCategory === 'rider_efficiency') {
            html += this.renderRiderEfficiencyMetrics(categoryData);
        } else {
            // For non-specific categories, just show metrics in the order they come
            html += this.renderGenericMetrics(categoryData);
        }
        
        // Close the metrics card and set the HTML content
        html += `</div></div>`;
        this.metricsContainer.innerHTML = html;
        
        // Create charts for metrics that need them
        this.createCharts();
    }
    
    showNoDataMessage() {
        this.metricsContainer.innerHTML = `
            <div class="no-simulation-data">
                <h3>No Analytics Data Available</h3>
                <p>This dashboard displays only real metrics data.</p>
                <p>No data is currently available to display.</p>
                <div class="metrics-instructions">
                    <ol>
                        <li>Metrics will appear only when real data is collected</li>
                        <li>No placeholder or synthetic data will be generated</li>
                        <li>You can manually refresh when new data is available</li>
                    </ol>
                </div>
            </div>
        `;
    }
    
    renderTimeMetrics(categoryData) {
        let html = '';
        // Define chronological order of time metrics
        const chronologicalOrder = [
            'order_creation_to_assignment',
            'first_mile_time',
            'pickup_wait_time',
            'last_mile_time',
            'final_mile_drop_time',
            'avg_pickup_time',
            'avg_delivery_time',
            'avg_rider_idle_time',
            'wait_time_between_orders',
            'wait_until_reposition_or_assignment'
        ];
        
        // First add metrics in chronological order
        chronologicalOrder.forEach(metricKey => {
            if (categoryData.metrics[metricKey]) {
                const metric = categoryData.metrics[metricKey];
                // Check if we have time series data for this metric
                const timeSeriesKey = `${this.currentCategory}.${metricKey}`;
                const hasTimeSeries = this.timeSeriesData && 
                                     this.timeSeriesData.metrics &&
                                     this.timeSeriesData.metrics[timeSeriesKey] &&
                                     this.timeSeriesData.metrics[timeSeriesKey].length > 0;
                
                if (hasTimeSeries) {
                    metric.needs_graph = true;  // Force graph to be shown
                }
                
                html += this.createMetricCard(metricKey, metric);
            }
        });
        
        // Then add any remaining metrics not in our predefined list
        Object.entries(categoryData.metrics).forEach(([metricKey, metric]) => {
            if (!chronologicalOrder.includes(metricKey)) {
                html += this.createMetricCard(metricKey, metric);
            }
        });
        
        return html;
    }
    
    renderRiderEfficiencyMetrics(categoryData) {
        let html = '';
        const priorityMetrics = [
            'total_rider_count',
            'rider_utilization_rate',
            'orders_per_rider'
        ];
        
        // Check if we have any rider metrics data at all
        let hasAnyRiderMetrics = false;
        
        if (categoryData.metrics) {
            // Check for at least one priority metric
            hasAnyRiderMetrics = priorityMetrics.some(key => 
                categoryData.metrics[key] !== undefined && 
                categoryData.metrics[key] !== null);
            
            // If not found in priority, check all metrics
            if (!hasAnyRiderMetrics) {
                hasAnyRiderMetrics = Object.keys(categoryData.metrics).length > 0;
            }
        }
        
        // If no rider metrics data at all, show a helpful message
        if (!hasAnyRiderMetrics) {
            html += `
                <div class="no-data-message">
                    <p>No rider metrics data is currently available.</p>
                    <p>This dashboard displays only real analytics data when available.</p>
                </div>
            `;
            return html;
        }
        
        // First show priority metrics
        priorityMetrics.forEach(metricKey => {
            if (categoryData.metrics[metricKey]) {
                const metric = categoryData.metrics[metricKey];
                // Add time series charts to these metrics
                metric.needs_graph = true;
                html += this.createMetricCard(metricKey, metric);
            }
        });
        
        // Then add remaining metrics (except for redundant ones)
        Object.entries(categoryData.metrics).forEach(([metricKey, metric]) => {
            if (!priorityMetrics.includes(metricKey) && 
                metricKey !== 'rider_time_distribution' && 
                metricKey !== 'platform_specific_rider_count' &&
                metricKey !== 'total_riders_created') {  // Remove duplicate total_riders_created
                html += this.createMetricCard(metricKey, metric);
            }
        });
        
        // Special case for time distribution - fix [object Object] display
        html += this.renderRiderTimeDistribution(categoryData);
        
        // Special case for platform specific rider count
        html += this.renderPlatformSpecificRiderCount(categoryData);
        
        return html;
    }
    
    renderRiderTimeDistribution(categoryData) {
        if (!categoryData.metrics.rider_time_distribution || 
            typeof categoryData.metrics.rider_time_distribution.value !== 'object') {
            return '';
        }
        
        const timeDistribution = categoryData.metrics.rider_time_distribution.value;
        
        // Ensure timeDistribution is not empty
        const hasTimeData = Object.keys(timeDistribution).length > 0 && 
                           Object.values(timeDistribution).some(val => val > 0);
        
        if (hasTimeData) {
            return `
                <div class="time-distribution-card">
                    <h3>Rider Time Distribution</h3>
                    <div class="time-distribution-chart-container">
                        <canvas id="time-distribution-chart"></canvas>
                    </div>
                </div>
            `;
        } else {
            return `
                <div class="time-distribution-card">
                    <h3>Rider Time Distribution</h3>
                    <div class="no-chart-data">
                        <p>Time distribution data is not available.</p>
                        <p>Only real analytics data will be displayed.</p>
                    </div>
                </div>
            `;
        }
    }
    
    renderPlatformSpecificRiderCount(categoryData) {
        if (!categoryData.metrics.platform_specific_rider_count || 
            typeof categoryData.metrics.platform_specific_rider_count.value !== 'object') {
            return '';
        }
        
        const platformCounts = categoryData.metrics.platform_specific_rider_count.value;
        
        // Check if we have any platform data
        const hasPlatformData = Object.keys(platformCounts).length > 0 && 
                              Object.values(platformCounts).some(count => count > 0);
        
        if (hasPlatformData) {
            let platformHtml = `
                <div class="metric-card">
                    <h3>Platform Specific Rider Count</h3>
                    <div class="platform-count-container">
            `;
            
            // Format each platform count
            for (const [platform, count] of Object.entries(platformCounts)) {
                platformHtml += `
                    <div class="platform-count-item">
                        <span class="platform-name">${this.formatMetricKey(platform)}:</span>
                        <span class="platform-value">${count}</span>
                    </div>
                `;
            }
            
            platformHtml += `
                    </div>
                </div>
            `;
            return platformHtml;
        } else {
            return `
                <div class="metric-card">
                    <h3>Platform Specific Rider Count</h3>
                    <div class="no-chart-data">
                        <p>No platform-specific rider data is available.</p>
                        <p>Only real analytics data will be displayed.</p>
                    </div>
                </div>
            `;
        }
    }
    
    renderGenericMetrics(categoryData) {
        let html = '';
        // For non-time metrics, just show them in the order they come
        Object.entries(categoryData.metrics).forEach(([metricKey, metric]) => {
            html += this.createMetricCard(metricKey, metric);
        });
        return html;
    }
    
    // Helper method for creating metric cards
    createMetricCard(metricKey, metric) {
        // For time metrics, don't show the unit since it's formatted as MM:SS
        const showUnit = !(metricKey.includes('time') || 
                          metricKey.includes('wait') || 
                          metricKey.includes('pickup') ||
                          metricKey.includes('delivery'));
        
        const unit = showUnit ? this.getUnitForMetric(metricKey) : '';
        const unitDisplay = unit ? ` ${unit}` : '';
        
        // Special case for total_rider_count to make sure it shows correct value
        let displayValue = metric.value;
        if (metricKey === 'total_rider_count' && 
            (displayValue === null || displayValue === 0 || displayValue === undefined) && 
            this.metricsData?.rider_efficiency?.metrics?.total_riders_created) {
            displayValue = this.metricsData.rider_efficiency.metrics.total_riders_created.value;
        }
        
        return `
            <div class="metric-card">
                <h3>${this.formatMetricKey(metricKey)}</h3>
                <div class="metric-value">${this.formatNumber(displayValue)}${unitDisplay}</div>
                <div class="metric-chart-container">
                    <canvas id="chart-${metricKey}"></canvas>
                </div>
            </div>
        `;
    }
    
    createCharts() {
        // If no metrics data or time series data, return
        if (!this.metricsData || !this.timeSeriesData) return;
        
        const categoryData = this.metricsData[this.currentCategory];
        if (!categoryData) return;
        
        // Create time distribution chart if present
        if (this.currentCategory === 'rider_efficiency' && 
            categoryData.metrics.rider_time_distribution &&
            categoryData.metrics.rider_time_distribution.value) {
            
            // Validate time distribution data before creating chart
            const timeDistribution = categoryData.metrics.rider_time_distribution.value;
            
            // Check if timeDistribution is an object with valid data
            const isValid = 
                typeof timeDistribution === 'object' && 
                timeDistribution !== null &&
                Object.keys(timeDistribution).length > 0 &&
                Object.values(timeDistribution).some(val => 
                    typeof val === 'number' && !isNaN(val) && val > 0
                );
                
            if (isValid) {
                this.createTimeDistributionChart(timeDistribution);
            } else {
                this.showNoChartDataMessage('time-distribution-chart', 'Error creating chart from available data.');
            }
        }
        
        // Create charts for metrics that need them
        for (const [metricKey, metric] of Object.entries(categoryData.metrics)) {
            // Check if this metric needs a graph
            if (metric.needs_graph) {
                this.createLineChart(metricKey, metric);
            } else if (metric.needs_heatmap) {
                // For heatmaps, show a placeholder for now
                const heatmapContainer = document.getElementById(`heatmap-${metricKey}`);
                if (heatmapContainer) {
                    heatmapContainer.innerHTML = `
                        <div class="heatmap-placeholder">
                            <p>Heatmap visualization will be implemented in a future update.</p>
                            <p>Data is being collected for: ${this.formatMetricKey(metricKey)}</p>
                        </div>
                    `;
                }
            }
        }
    }
    
    showNoChartDataMessage(canvasId, message) {
        const canvas = document.getElementById(canvasId);
        if (canvas && canvas.parentElement) {
            canvas.parentElement.innerHTML = `
                <div class="no-chart-data">
                    <p>${message}</p>
                    <p>Only real analytics data will be displayed.</p>
                </div>
            `;
        }
    }
    
    createTimeDistributionChart(timeDistribution) {
        const canvas = document.getElementById('time-distribution-chart');
        if (!canvas) return;
        
        // Check if timeDistribution exists and has data
        if (!timeDistribution || typeof timeDistribution !== 'object') {
            this.showNoChartDataMessage('time-distribution-chart', 'Time distribution data is missing or invalid.');
            return;
        }
        
        // Verify we have valid data for the chart
        const keys = Object.keys(timeDistribution);
        if (keys.length === 0) {
            this.showNoChartDataMessage('time-distribution-chart', 'No time distribution data is available.');
            return;
        }
        
        // Ensure values are valid numbers
        const values = Object.values(timeDistribution);
        if (values.some(v => typeof v !== 'number' || isNaN(v))) {
            this.showNoChartDataMessage('time-distribution-chart', 'Time distribution data contains invalid values.');
            return;
        }
        
        // Check if all values are 0, if so show a message
        if (values.every(v => Math.abs(v) < 0.0001)) {
            this.showNoChartDataMessage('time-distribution-chart', 'No meaningful time distribution data is available.');
            return;
        }
        
        // Get the keys and values for the chart
        const labels = keys.map(key => this.formatMetricKey(key));
        const data = values;
        
        // Create the chart
        const ctx = canvas.getContext('2d');
        try {
            // Map colors to each label, using fallback colors if needed
            const backgroundColors = this.getColorsForLabels(keys);
            
            const chart = new Chart(ctx, {
                type: 'doughnut',
                data: {
                    labels: labels,
                    datasets: [{
                        data: data,
                        backgroundColor: backgroundColors,
                        borderWidth: 0
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: 'right',
                            labels: {
                                color: '#e4e4e7',
                                font: { size: 12 },
                                padding: 15
                            }
                        },
                        tooltip: {
                            callbacks: {
                                label: (context) => {
                                    const value = context.raw;
                                    return `${context.label}: ${value.toFixed(1)}%`;
                                }
                            }
                        }
                    },
                    cutout: '65%'
                }
            });
            
            // Store the chart reference
            this.charts['time-distribution-chart'] = chart;
        } catch (error) {
            this.showNoChartDataMessage('time-distribution-chart', 'Error creating chart from available data.');
        }
    }
    
    getColorsForLabels(keys) {
        const backgroundColors = [];
        
        // Map colors to each label, using fallback colors if needed
        for (let i = 0; i < keys.length; i++) {
            const key = keys[i].toLowerCase();
            
            // Try to match color to key
            if (key.includes('idle') && this.timeDistributionColors.idle) {
                backgroundColors.push(this.timeDistributionColors.idle);
            } else if ((key.includes('moving') || key.includes('pickup')) && this.timeDistributionColors.moving_to_pickup) {
                backgroundColors.push(this.timeDistributionColors.moving_to_pickup);
            } else if (key.includes('wait') && this.timeDistributionColors.waiting) {
                backgroundColors.push(this.timeDistributionColors.waiting);
            } else if (key.includes('deliver') && this.timeDistributionColors.delivering) {
                backgroundColors.push(this.timeDistributionColors.delivering);
            } else {
                // Fallback to chart colors if no match
                backgroundColors.push(this.chartColors[i % this.chartColors.length]);
            }
        }
        
        return backgroundColors;
    }
    
    getTimeSeriesDataForMetric(metricKey) {
        // Find the right data in the time series
        let timeSeriesValues = [];
        let timestamps = [];
        
        if (!this.timeSeriesData || !this.timeSeriesData.timestamp) {
            return { timeSeriesValues, timestamps };
        }
        
        timestamps = this.timeSeriesData.timestamp;
        const categoryKey = this.currentCategory;
        
        // Try to find the metric in time series data - handle special cases first
        if (metricKey === 'idle_vs_occupied_percentage') {
            const combinedKey = 'rider_metrics.idle_vs_occupied_percentage';
            if (this.timeSeriesData.metrics?.[combinedKey]) {
                timeSeriesValues = this.timeSeriesData.metrics[combinedKey];
            }
        } else if (categoryKey === 'time_metrics') {
            const timeMetricKey = `time_metrics.${metricKey}`;
            if (this.timeSeriesData.metrics?.[timeMetricKey]) {
                timeSeriesValues = this.timeSeriesData.metrics[timeMetricKey];
            }
        } else if (metricKey === 'total_rider_count' && categoryKey === 'rider_efficiency') {
            if (this.timeSeriesData.metrics?.['total_riders_created']) {
                timeSeriesValues = this.timeSeriesData.metrics['total_riders_created'];
            }
        }
        
        // If still no data, try other possible formats
        if (timeSeriesValues.length === 0) {
            // Create several possible keys to check for this metric
            const possibleKeys = [
                `${categoryKey}.${metricKey}`,   // Standard format: category.metric
                metricKey,                       // Direct metric name
                `time_metrics.${metricKey}`,     // Special case for time metrics
                'total_riders_created'           // Alternative for total_rider_count
            ];
            
            // Try each possible key to find the data
            for (const combinedKey of possibleKeys) {
                if (this.timeSeriesData.metrics?.[combinedKey]) {
                    timeSeriesValues = this.timeSeriesData.metrics[combinedKey];
                    break;
                }
            }
        }
        
        return { timeSeriesValues, timestamps };
    }
    
    createLineChart(metricKey, metric) {
        const canvas = document.getElementById(`chart-${metricKey}`);
        if (!canvas) return;
        
        // Get context and prepare for chart
        const ctx = canvas.getContext('2d');
        
        // Get time series data for this metric
        let { timeSeriesValues, timestamps } = this.getTimeSeriesDataForMetric(metricKey);
        
        // For rider efficiency metrics, if we don't have time series data, show no data message
        if (timeSeriesValues.length === 0 && this.currentCategory === 'rider_efficiency') {
            this.showNoChartDataMessage(`chart-${metricKey}`, 'No time series data available for this metric.');
            return;
        }
        
        // Clean the time series values - replace null/undefined with 0
        if (timeSeriesValues.some(v => v === null || v === undefined)) {
            timeSeriesValues = timeSeriesValues.map(v => v === null || v === undefined ? 0 : v);
        }
        
        // If no time series data, show no data message for time metrics
        if ((timeSeriesValues.length === 0 || timestamps.length === 0) && this.currentCategory === 'time_metrics') {
            this.showNoChartDataMessage(`chart-${metricKey}`, 'No time series data available for this metric.');
            return;
        }
        
        // Ensure data consistency - verify timeSeriesValues and timestamps arrays match in length
        if (timeSeriesValues.length !== timestamps.length) {
            // Use the smaller length to avoid errors
            const minLength = Math.min(timeSeriesValues.length, timestamps.length);
            timeSeriesValues = timeSeriesValues.slice(0, minLength);
            timestamps = timestamps.slice(0, minLength);
        }
        
        // Check for placeholder data (all zeros or all the same value)
        const allZeros = timeSeriesValues.every(val => 
            typeof val === 'number' && Math.abs(val) < 0.0001);
        
        const allSameValue = timeSeriesValues.every(val => 
            typeof val === 'number' && Math.abs(val - timeSeriesValues[0]) < 0.0001);
            
        if ((allZeros || allSameValue) && timeSeriesValues.length > 2) {
            this.showNoChartDataMessage(
                `chart-${metricKey}`, 
                `This metric doesn't have meaningful data variation yet. Current value: ${this.formatNumber(metric.value)} ${this.getUnitForMetric(metricKey)}`
            );
            return;
        }
        
        // Format timestamps to readable format
        const formattedTimestamps = this.formatTimestamps(timestamps);
        
        // Determine if we should use a bar chart or line chart
        const useBarChart = [
            'riders_spawned_per_hour',
            'riders_logged_off_per_hour', 
            'active_full_time_riders_per_hour',
            'active_part_time_riders_per_hour'
        ].includes(metricKey);
        
        // Process data for visualization
        const { decimatedTimestamps, decimatedValues } = this.processChartData(
            formattedTimestamps, 
            timeSeriesValues, 
            useBarChart
        );
        
        // Create datasets for the chart
        const datasets = this.createDatasets(metricKey, decimatedValues, useBarChart);
        
        // Create the chart with appropriate options
        const chartType = useBarChart ? 'bar' : 
                        (metricKey === 'idle_vs_occupied_percentage' ? 'bar' : 'line');
                        
        // Prepare chart options
        const options = this.getChartOptions(metricKey, useBarChart, decimatedTimestamps);
        
        // Create the chart
        const chart = new Chart(ctx, {
            type: chartType,
            data: {
                labels: decimatedTimestamps,
                datasets: datasets
            },
            options: options
        });
        
        // Store the chart reference
        this.charts[`chart-${metricKey}`] = chart;
    }
    
    formatTimestamps(timestamps) {
        return timestamps.map(timestamp => {
            try {
                // Check if this is a Unix timestamp (milliseconds since epoch)
                if (timestamp > 1000000000000) {
                    const date = new Date(timestamp);
                    if (!isNaN(date)) {
                        return date.toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
                    }
                }

                // SimPy timestamps are just seconds from simulation start
                // Convert to hours with proper offset from 8:00 PM (20:00)
                const simulationStartHour = 20;
                const hours = (Math.floor(timestamp / 3600) + simulationStartHour) % 24;
                const ampm = hours >= 12 ? 'PM' : 'AM';
                const displayHour = hours % 12 === 0 ? 12 : hours % 12;
                return `${displayHour}:00 ${ampm}`;
            } catch (error) {
                return 'Error';
            }
        });
    }
    
    processChartData(formattedTimestamps, timeSeriesValues, useBarChart) {
        // For longer time series, decimate the data to improve chart performance
        // while preserving important features like peaks and valleys
        const maxPoints = useBarChart ? 24 : 100;
        let decimationFactor = Math.ceil(formattedTimestamps.length / maxPoints);
        
        let decimatedTimestamps = [];
        let decimatedValues = [];
        
        if (decimationFactor > 1) {
            // Always include first point
            decimatedTimestamps.push(formattedTimestamps[0]);
            decimatedValues.push(timeSeriesValues[0]);
            
            // For the middle section, use algorithm to preserve min/max within segments
            for (let i = 1; i < formattedTimestamps.length - 1; i += decimationFactor) {
                const segmentEnd = Math.min(i + decimationFactor, formattedTimestamps.length - 1);
                
                if (typeof timeSeriesValues[i] === 'number') {
                    if (useBarChart) {
                        // For bar charts, aggregate values in the segment
                        let segmentSum = 0;
                        for (let j = i; j < segmentEnd; j++) {
                            segmentSum += timeSeriesValues[j];
                        }
                        
                        const midIndex = Math.floor((i + segmentEnd) / 2);
                        decimatedTimestamps.push(formattedTimestamps[midIndex]);
                        decimatedValues.push(segmentSum);
                    } else {
                        // For line charts, preserve min/max points
                        this.addMinMaxPointsToDecimation(
                            timeSeriesValues, formattedTimestamps, 
                            i, segmentEnd, decimatedValues, decimatedTimestamps
                        );
                    }
                } else {
                    // For object values, use regular sampling
                    decimatedTimestamps.push(formattedTimestamps[i]);
                    decimatedValues.push(timeSeriesValues[i]);
                }
            }
            
            // Always include the last point
            const lastIndex = formattedTimestamps.length - 1;
            decimatedTimestamps.push(formattedTimestamps[lastIndex]);
            decimatedValues.push(timeSeriesValues[lastIndex]);
        } else {
            // If no decimation needed, use all points
            decimatedTimestamps = formattedTimestamps;
            decimatedValues = timeSeriesValues;
        }
        
        // For bar charts, ensure we have unique hourly timestamps
        if (useBarChart) {
            const hourlyData = {};
            
            // Group data by hour
            for (let i = 0; i < decimatedTimestamps.length; i++) {
                const hour = decimatedTimestamps[i];
                if (!hourlyData[hour]) {
                    hourlyData[hour] = 0;
                }
                hourlyData[hour] += decimatedValues[i];
            }
            
            // Convert back to arrays
            decimatedTimestamps = Object.keys(hourlyData);
            decimatedValues = Object.values(hourlyData);
        }
        
        return { decimatedTimestamps, decimatedValues };
    }
    
    addMinMaxPointsToDecimation(timeSeriesValues, formattedTimestamps, start, end, decimatedValues, decimatedTimestamps) {
        let segmentMin = timeSeriesValues[start];
        let segmentMax = timeSeriesValues[start];
        let minIndex = start;
        let maxIndex = start;
        
        // Find min and max in this segment
        for (let j = start; j < end; j++) {
            if (timeSeriesValues[j] < segmentMin) {
                segmentMin = timeSeriesValues[j];
                minIndex = j;
            }
            if (timeSeriesValues[j] > segmentMax) {
                segmentMax = timeSeriesValues[j];
                maxIndex = j;
            }
        }
        
        // Only include min/max points if the difference is significant
        const baseValue = timeSeriesValues[start];
        const minChange = baseValue > 0 ? (baseValue - segmentMin) / baseValue : 0;
        const maxChange = baseValue > 0 ? (segmentMax - baseValue) / baseValue : 0;
        const significantThreshold = 0.15; // 15% change threshold
        
        // If min and max are significantly different, add both (in correct order)
        if (Math.abs(segmentMax - segmentMin) > 0.0001 && 
            (minChange > significantThreshold || maxChange > significantThreshold)) {
            if (minIndex < maxIndex) {
                if (minIndex !== start && minChange > significantThreshold) {
                    decimatedTimestamps.push(formattedTimestamps[minIndex]);
                    decimatedValues.push(timeSeriesValues[minIndex]);
                }
                if (maxIndex !== end - 1 && maxChange > significantThreshold) {
                    decimatedTimestamps.push(formattedTimestamps[maxIndex]);
                    decimatedValues.push(timeSeriesValues[maxIndex]);
                }
            } else {
                if (maxIndex !== start && maxChange > significantThreshold) {
                    decimatedTimestamps.push(formattedTimestamps[maxIndex]);
                    decimatedValues.push(timeSeriesValues[maxIndex]);
                }
                if (minIndex !== end - 1 && minChange > significantThreshold) {
                    decimatedTimestamps.push(formattedTimestamps[minIndex]);
                    decimatedValues.push(timeSeriesValues[minIndex]);
                }
            }
        } else {
            // If values are not significantly different, just add a point at the middle
            const midIndex = Math.floor((start + end) / 2);
            decimatedTimestamps.push(formattedTimestamps[midIndex]);
            decimatedValues.push(timeSeriesValues[midIndex]);
        }
    }
    
    createDatasets(metricKey, decimatedValues, useBarChart) {
        let datasets = [];
        
        // Special handling for idle_vs_occupied_percentage
        if (metricKey === 'idle_vs_occupied_percentage' && 
            decimatedValues.length > 0 &&
            typeof decimatedValues[0] === 'object' &&
            'idle' in decimatedValues[0] && 
            'occupied' in decimatedValues[0]) {
            
            // Extract idle and occupied datasets
            const idleData = decimatedValues.map(point => point.idle);
            const occupiedData = decimatedValues.map(point => point.occupied);
            
            // Create datasets for stacked chart
            datasets = [
                {
                    label: 'Idle',
                    data: idleData,
                    backgroundColor: '#4b5563', // Gray
                    borderColor: '#4b5563',
                    borderWidth: 1
                },
                {
                    label: 'Occupied',
                    data: occupiedData,
                    backgroundColor: '#f59e0b', // Amber/gold
                    borderColor: '#f59e0b',
                    borderWidth: 1
                }
            ];
        }
        // For metrics that have object values with multiple keys
        else if (decimatedValues.length > 0 && typeof decimatedValues[0] === 'object') {
            // Get all keys from the first object
            const keys = Object.keys(decimatedValues[0]);
            
            keys.forEach((key, index) => {
                const data = decimatedValues.map(value => value[key]);
                datasets.push({
                    label: this.formatMetricKey(key),
                    data: data,
                    borderColor: this.chartColors[index % this.chartColors.length],
                    backgroundColor: 'transparent',
                    tension: 0.7,
                    borderWidth: 2,
                    pointRadius: data.length > 30 ? 0 : 2, // Hide points for large datasets
                    pointHoverRadius: 4
                });
            });
        } else {
            // For simple metrics with a single value
            datasets.push({
                label: this.formatMetricKey(metricKey),
                data: decimatedValues,
                borderColor: this.chartColors[0],
                backgroundColor: useBarChart ? this.chartColors[0] : 'transparent',
                tension: 0.7,
                borderWidth: 2,
                pointRadius: decimatedValues.length > 30 ? 0 : 2, // Hide points for large datasets
                pointHoverRadius: 4
            });
        }
        
        return datasets;
    }
    
    getChartOptions(metricKey, useBarChart, decimatedTimestamps) {
        const baseOptions = {
            responsive: true,
            maintainAspectRatio: false,
            animation: { duration: 0 } // Disable animation for better performance
        };
        
        // Special options for idle_vs_occupied_percentage
        if (metricKey === 'idle_vs_occupied_percentage') {
            return {
                ...baseOptions,
                indexAxis: 'x',
                scales: {
                    x: {
                        stacked: true,
                        grid: { color: 'rgba(200, 200, 200, 0.1)' },
                        ticks: {
                            color: '#e4e4e7',
                            maxRotation: 45,
                            autoSkip: true,
                            maxTicksLimit: 12
                        }
                    },
                    y: {
                        stacked: true,
                        beginAtZero: true,
                        grid: { color: 'rgba(200, 200, 200, 0.1)' },
                        ticks: {
                            color: '#e4e4e7',
                            callback: (value) => `${value}%`
                        },
                        max: 100 // Ensure the scale goes to 100%
                    }
                },
                plugins: this.getChartPlugins(metricKey, true)
            };
        }
        
        // Standard options for other metrics
        return {
            ...baseOptions,
            scales: {
                x: {
                    grid: { color: 'rgba(200, 200, 200, 0.1)' },
                    ticks: {
                        color: '#e4e4e7',
                        maxRotation: useBarChart ? 45 : 0,
                        autoSkip: true,
                        maxTicksLimit: useBarChart ? 24 : 10,
                        callback: this.getXAxisTickCallback(useBarChart, decimatedTimestamps)
                    }
                },
                y: {
                    beginAtZero: true,
                    grid: { color: 'rgba(200, 200, 200, 0.1)' },
                    ticks: {
                        color: '#e4e4e7',
                        callback: this.getYAxisTickCallback()
                    }
                }
            },
            plugins: this.getChartPlugins(metricKey, false)
        };
    }
    
    getXAxisTickCallback(useBarChart, decimatedTimestamps) {
        return function(index, value) {
            const timestamp = decimatedTimestamps[index];
            if (!timestamp || timestamp === 'Invalid' || timestamp === 'Error') return '';
            
            // For bar charts, show all hourly timestamps
            if (useBarChart) {
                return timestamp;
            }
            
            // For line charts, show timestamps at regular intervals
            const isImportantPoint = (
                index === 0 || 
                index === decimatedTimestamps.length - 1 ||
                index % Math.ceil(decimatedTimestamps.length / 5) === 0
            );
            
            return isImportantPoint ? timestamp : '';
        };
    }
    
    getYAxisTickCallback() {
        return function(value) {
            // Format large numbers with K/M suffix
            if (value >= 1000000) {
                return (value / 1000000).toFixed(1) + 'M';
            }
            if (value >= 1000) {
                return (value / 1000).toFixed(1) + 'K';
            }
            return value;
        };
    }
    
    getChartPlugins(metricKey, isStackedChart) {
        return {
            legend: {
                display: isStackedChart,
                position: 'top',
                labels: {
                    color: '#e4e4e7',
                    font: { size: 11 },
                    padding: 10
                }
            },
            tooltip: {
                mode: 'index',
                intersect: false,
                callbacks: {
                    title: (tooltipItems) => tooltipItems[0].label,
                    label: (context) => {
                        const value = context.raw;
                        const unit = this.getUnitForMetric(metricKey);
                        return `${context.dataset.label}: ${this.formatNumber(value)}${unit ? ' ' + unit : ''}`;
                    }
                }
            }
        };
    }
    
    destroyCharts() {
        // Destroy all charts to prevent memory leaks
        for (const chartId in this.charts) {
            if (this.charts[chartId]) {
                this.charts[chartId].destroy();
                delete this.charts[chartId];
            }
        }
    }
    
    formatMetricKey(key) {
        // Convert snake_case to Title Case with spaces
        return key
            .split('_')
            .map(word => word.charAt(0).toUpperCase() + word.slice(1))
            .join(' ');
    }
    
    formatNumber(value) {
        if (value === null || value === undefined) {
            return 'N/A';
        }
        
        // Handle special case for idle_vs_occupied_percentage object
        if (typeof value === 'object' && value !== null) {
            // If it's the idle vs occupied percentage object
            if ('idle' in value && 'occupied' in value) {
                // Format it as "idle: X% / occupied: Y%"
                return `Idle: ${value.idle.toFixed(1)}% / Occupied: ${value.occupied.toFixed(1)}%`;
            }
            
            // For other objects, show keys and values
            return Object.keys(value)
                .map(key => `${key}: ${this.formatNumber(value[key])}`)
                .join(', ');
        }
        
        // For percentages, format as percentage with 1 decimal place
        if (typeof value === 'number') {
            // For very small values close to 0, just return 0
            if (Math.abs(value) < 0.01) {
                return '0';
            }
            
            // For very large numbers, use K/M formatting
            if (value >= 1000000) {
                return (value / 1000000).toFixed(1) + 'M';
            } else if (value >= 1000) {
                return (value / 1000).toFixed(1) + 'K';
            }
            
            // For percentages specifically, round to 1 decimal place
            if (typeof value === 'number' && value > 0 && value < 1) {
                // Small decimal - format as percent
                return (value * 100).toFixed(1);
            }
            
            // Format times in minutes/seconds for appropriate metrics
            if (typeof value === 'number' && value > 0) {
                // Round to 1 decimal place for most values
                return value.toFixed(1);
            }
        }
        
        // Default formatting
        return value.toString();
    }
    
    getUnitForMetric(metricKey) {
        // Store the key for formatNumber to use
        this.lastFormatKey = metricKey;
        
        // Continue with normal unit logic
        const defaultUnit = this.metricUnits.default || '';
        if (!metricKey) return defaultUnit;
        
        // Return the unit for this metric, or default if not found
        return this.metricUnits[metricKey] || defaultUnit;
    }
    
    hasAnyRealMetricData() {
        // If no data at all, return false
        if (!this.metricsData) return false;
        
        // Special case for rider efficiency
        if (this.currentCategory === 'rider_efficiency' && this.metricsData.rider_efficiency) {
            // Check if we have any specific rider metrics data
            const riderMetricsToCheck = [
                'total_rider_count',
                'rider_utilization_rate',
                'orders_per_rider',
                'total_riders_created',
                'active_rider_percentage'
            ];
            
            const riderMetrics = this.metricsData.rider_efficiency.metrics || {};
            
            // Check for at least one rider metric with a value
            for (const key of riderMetricsToCheck) {
                if (riderMetrics[key] && 
                    riderMetrics[key].value !== undefined && 
                    riderMetrics[key].value !== null) {
                    
                    // For numeric values, ensure they're non-zero
                    if (typeof riderMetrics[key].value === 'number') {
                        // Accept even very small values for rider metrics
                        if (Math.abs(riderMetrics[key].value) > 0.00001) {
                            return true;
                        }
                    } else if (typeof riderMetrics[key].value === 'object') {
                        // For object values (like time distribution), check for non-empty
                        return Object.keys(riderMetrics[key].value).length > 0;
                    } else {
                        // Non-numeric, non-object values that exist are considered valid
                        return true;
                    }
                }
            }
            
            // If we get here and we're specifically looking at rider efficiency,
            // we didn't find any valid data in the rider metrics we checked
            if (this.currentCategory === 'rider_efficiency') {
                return false;
            }
        }
        
        // Look for any non-zero numeric metric across all categories
        // This is a more comprehensive check than just looking at rider efficiency
        for (const categoryKey in this.metricsData) {
            const category = this.metricsData[categoryKey];
            if (category && category.metrics) {
                for (const metricKey in category.metrics) {
                    const metric = category.metrics[metricKey];
                    if (metric && metric.value !== undefined) {
                        // Check numeric values for being non-zero
                        if (typeof metric.value === 'number' && Math.abs(metric.value) > 0.001) {
                            return true;
                        } 
                        // Check object values for any non-zero properties
                        else if (typeof metric.value === 'object' && metric.value !== null) {
                            for (const key in metric.value) {
                                if (typeof metric.value[key] === 'number' && Math.abs(metric.value[key]) > 0.001) {
                                    return true;
                                }
                            }
                        }
                    }
                }
            }
        }
        return false;
    }
    
    normalizeTimeSeriesData() {
        if (!this.timeSeriesData || !this.timeSeriesData.metrics || !this.metricsData) {
            return;
        }
        
        const timeSeriesKeys = Object.keys(this.timeSeriesData.metrics);
        
        // Check if keys already have category.metric format
        const hasCorrectFormat = timeSeriesKeys.some(key => key.includes('.'));
        if (hasCorrectFormat) {
            return; // Already in correct format
        }
        
        // If keys don't have expected format, we need to restructure
        const normalizedMetrics = {};
        
        // Go through each category and metric in metricsData to look for matching time series
        for (const categoryKey in this.metricsData) {
            const category = this.metricsData[categoryKey];
            if (category && category.metrics) {
                for (const metricKey in category.metrics) {
                    // Check if this metric key exists in time series data
                    if (this.timeSeriesData.metrics[metricKey]) {
                        const fullKey = `${categoryKey}.${metricKey}`;
                        normalizedMetrics[fullKey] = this.timeSeriesData.metrics[metricKey];
                    }
                }
            }
        }
        
        // Replace the metrics with normalized structure
        this.timeSeriesData.metrics = normalizedMetrics;
    }
    
    renderDistanceAnalytics() {
        // Hide loading indicator and show metrics container
        this.loadingIndicator.style.display = 'none';
        this.metricsContainer.style.display = 'block';
        
        // Check if we have time series data at all
        if (!this.timeSeriesData?.metrics) {
            console.error('No time series data available for distance metrics');
            this.metricsContainer.innerHTML = `
                <div class="error-message">
                    <h3>Missing Time Series Data</h3>
                    <p>No time series data is available for distance metrics. This may indicate a backend configuration issue.</p>
                </div>
            `;
            return;
        }
        
        // Define the distance metrics we want to display
        const distanceMetrics = this.getDistanceMetricsConfig();
        
        // Get the time series data for these metrics
        this.prepareDistanceMetricsData(distanceMetrics);
        
        // Build HTML content for the distance metrics dashboard
        this.metricsContainer.innerHTML = this.buildDistanceMetricsHTML(distanceMetrics);
        
        // Create charts for the metrics with real data
        this.createDistanceMetricsCharts(distanceMetrics);
    }
    
    getDistanceMetricsConfig() {
        return [
            {
                key: 'distance.distance_to_nearest_rider',
                title: 'Distance To Selected Rider',
                description: 'Average distance from order pickup to selected rider',
                unit: 'km',
                needsGraph: true
            },
            {
                key: 'distance.avg_rider_total_distance',
                backupKey: 'total_distance_per_rider',
                title: 'Average Total Distance Per Rider',
                description: 'Average total distance traveled per rider',
                unit: 'km',
                needsGraph: true
            },
            {
                key: 'distance.avg_rider_first_mile',
                backupKey: 'distance_movement.first_mile_efficiency',
                title: 'Average First Mile Per Rider',
                description: 'Average distance to pickup point per rider',
                unit: 'km',
                needsGraph: true
            },
            {
                key: 'distance.avg_rider_last_mile',
                backupKey: 'distance_movement.last_mile_efficiency',
                title: 'Average Last Mile Per Rider',
                description: 'Average distance from pickup to dropoff per rider',
                unit: 'km',
                needsGraph: true
            },
            {
                key: 'distance.avg_rider_empty_mile',
                backupKey: 'distance_movement.empty_miles_per_order',
                title: 'Average Empty Mile Per Rider',
                description: 'Average distance traveled without an order per rider',
                unit: 'km',
                needsGraph: true
            },
            {
                key: 'distance_movement.empty_miles_percentage',
                title: 'Empty Miles Percentage',
                description: 'Percentage of average rider total distance traveled without orders',
                unit: '%',
                needsGraph: true
            }
        ];
    }
    
    prepareDistanceMetricsData(distanceMetrics) {
        for (const metric of distanceMetrics) {
            // Initialize data to null
            metric.data = null;
            
            // First try the exact key
            if (this.timeSeriesData.metrics?.[metric.key]) {
                metric.data = this.timeSeriesData.metrics[metric.key];
                metric.foundKey = metric.key;
            } 
            // If that fails, try the backup key if available
            else if (metric.backupKey && this.timeSeriesData.metrics?.[metric.backupKey]) {
                metric.data = this.timeSeriesData.metrics[metric.backupKey];
                metric.foundKey = metric.backupKey;
            }
            // If still not found, try other variations
            else {
                const baseKey = metric.key.split('.').pop(); // Get the metric name without category
                const possibleKeys = [
                    `distance_metrics.${baseKey}`,
                    baseKey
                ];
                
                for (const key of possibleKeys) {
                    if (this.timeSeriesData.metrics?.[key]) {
                        metric.data = this.timeSeriesData.metrics[key];
                        metric.foundKey = key;
                        break;
                    }
                }
            }
        }
    }
    
    buildDistanceMetricsHTML(distanceMetrics) {
        let html = `
            <div class="metrics-section">
                <h2>Distance Analytics</h2>
                <div class="metrics-grid">
        `;
        
        // Add cards for each metric
        for (const metric of distanceMetrics) {
            const hasData = metric.data && metric.data.length > 0;
            const currentValue = hasData ? metric.data[metric.data.length - 1] : null;
            
            html += `
                <div class="metric-card">
                    <h3>${metric.title}</h3>
                    <div class="metric-value">${hasData ? this.formatNumber(currentValue) + ' ' + metric.unit : 'No Data'}</div>
                    <div class="metric-description">${metric.description}</div>
                    <div class="metric-chart-container">
                        ${hasData 
                            ? `<canvas id="chart-${metric.key}"></canvas>` 
                            : `<div class="no-chart-data">
                                <p>No data available for this metric.</p>
                                <p>Please check system data collection.</p>
                              </div>`
                         }
                    </div>
                </div>
            `;
        }
        
        html += `</div></div>`;
        return html;
    }
    
    createDistanceMetricsCharts(distanceMetrics) {
        if (!this.timeSeriesData?.timestamp) return;
        
        const timestamps = this.timeSeriesData.timestamp;
        const formattedTimestamps = this.formatTimestamps(timestamps);
        
        // Create a chart for each metric that has data
        for (const metric of distanceMetrics) {
            if (!metric.data || metric.data.length === 0) continue;
            
            const canvas = document.getElementById(`chart-${metric.key}`);
            if (!canvas) continue;
            
            const ctx = canvas.getContext('2d');
            const chart = new Chart(ctx, {
                type: 'line',
                data: {
                    labels: formattedTimestamps,
                    datasets: [{
                        label: metric.title,
                        data: metric.data,
                        borderColor: this.chartColors[0],
                        backgroundColor: 'transparent',
                        tension: 0.7,
                        borderWidth: 2,
                        pointRadius: metric.data.length > 30 ? 0 : 2,
                        pointHoverRadius: 4
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    animation: { duration: 0 },
                    scales: {
                        x: {
                            grid: { color: 'rgba(200, 200, 200, 0.1)' },
                            ticks: {
                                color: '#e4e4e7',
                                maxRotation: 0,
                                autoSkip: true,
                                maxTicksLimit: 10
                            }
                        },
                        y: {
                            beginAtZero: true,
                            grid: { color: 'rgba(200, 200, 200, 0.1)' },
                            ticks: { color: '#e4e4e7' }
                        }
                    },
                    plugins: {
                        legend: { display: false },
                        tooltip: {
                            mode: 'index',
                            intersect: false,
                            callbacks: {
                                label: (context) => {
                                    const value = context.raw;
                                    return `${metric.title}: ${this.formatNumber(value)} ${metric.unit}`;
                                }
                            }
                        }
                    },
                    interaction: {
                        mode: 'nearest',
                        axis: 'x',
                        intersect: false
                    }
                }
            });
            
            // Store the chart reference
            this.charts[`chart-${metric.key}`] = chart;
        }
    }
    
    // Add this function for debugging purposes
    generateTestTimeSeriesData() {
        // This is disabled - dashboard only shows real data
        return;
    }
    
    setupDebugSocketListeners() {
        // Empty method - debug listeners removed to reduce console noise
    }
} 