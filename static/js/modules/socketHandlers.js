import { updateSimulationTime } from './utils.js';

export class SocketManager {
    constructor(socket, orderManager, riderManager, darkStoreManager, uiManager, clockManager) {
        this.socket = socket;
        this.orderManager = orderManager;
        this.riderManager = riderManager;
        this.darkStoreManager = darkStoreManager;
        this.uiManager = uiManager;
        this.clockManager = clockManager;
        this.map = null;
        
        // Add state management for reconnection
        this.simulationStateBeforeDisconnect = {
            simulationStarted: false,
            isPaused: false,
            currentMode: 'network',
            simulationTime: null,
            speed: 1.0
        };
        this.isReconnecting = false;
        
        this.initializeSocketHandlers();
    }

    initializeSocketHandlers() {
        // Connection events
        this.socket.on('connect', () => {
            if (this.isReconnecting) {
                this.restoreStateAfterReconnection();
                this.isReconnecting = false;
            }
        });

        this.socket.on('reconnect_attempt', (attemptNumber) => {
            document.getElementById('connectionStatus').textContent = `Reconnecting (attempt ${attemptNumber})...`;
            document.getElementById('connectionStatus').style.display = 'block';
        });

        this.socket.on('reconnect', (attemptNumber) => {
            document.getElementById('connectionStatus').textContent = 'Connected';
            setTimeout(() => {
                document.getElementById('connectionStatus').style.display = 'none';
            }, 3000);
        });

        this.socket.on('connect_error', (error) => {
            console.error('Socket connection error:', error);
            document.getElementById('connectionStatus').textContent = 'Connection error';
            document.getElementById('connectionStatus').style.display = 'block';
        });

        this.socket.on('disconnect', (reason) => {
            document.getElementById('connectionStatus').textContent = 'Disconnected';
            document.getElementById('connectionStatus').style.display = 'block';
            
            // Save current state for potential reconnection
            this.saveStateBeforeDisconnect();
            
            // Mark that we're in a reconnecting state
            this.isReconnecting = true;
            
            // Disable UI controls during disconnection but don't clear data
            this.disableUIControls();
        });

        this.socket.on('error', (error) => {
            console.error('Socket error:', error);
        });

        // Speed update event
        this.socket.on('speed_updated', (data) => {
            this.clockManager.setSpeed(data.speed);
            // Update UI speed display
            document.getElementById('speedValue').textContent = data.speed.toFixed(1) + 'x';
            document.getElementById('speedSlider').value = data.speed;
        });

        // Mode events
        this.socket.on('mode_updated', (data) => {
            this.uiManager.currentMode = data.mode;
            document.getElementById('currentMode').textContent = data.mode.charAt(0).toUpperCase() + data.mode.slice(1);
            
            if (data.mode === 'network') {
                document.getElementById('networkMode').checked = true;
                document.getElementById('fleetMode').checked = false;
            } else if (data.mode === 'fleet') {
                document.getElementById('networkMode').checked = false;
                document.getElementById('fleetMode').checked = true;
            }
            
            const container = document.getElementById('orderHistoryContainer');
            if (container) {
                container.innerHTML = '';
            } else {
                console.info('Order history container not found in the DOM yet - will be populated when available');
            }
            this.orderManager.orders = {};
        });

        // Simulation state events
        this.socket.on('simulation_started', () => {
            this.uiManager.simulationStarted = true;
            this.uiManager.isPaused = false;
            document.getElementById('startButton').innerHTML = '<i class="fas fa-pause"></i>';
            document.getElementById('startButton').classList.add('paused');
            this.clockManager.start();
        });

        this.socket.on('simulation_paused', () => {
            this.uiManager.isPaused = true;
            document.getElementById('startButton').innerHTML = '<i class="fas fa-play"></i>';
            document.getElementById('startButton').classList.remove('paused');
            this.clockManager.pause();
        });

        this.socket.on('simulation_resumed', () => {
            this.uiManager.isPaused = false;
            document.getElementById('startButton').innerHTML = '<i class="fas fa-pause"></i>';
            document.getElementById('startButton').classList.add('paused');
            this.clockManager.start();
        });

        this.socket.on('simulation_error', (data) => {
            console.error('Simulation error:', data.error);
            alert('An error occurred in the simulation: ' + data.error);
        });

        this.socket.on('simulation_time_update', (data) => {
            try {
                if (data.timestamp) {
                    // Parse the timestamp to ensure it's valid
                    const timestamp = new Date(data.timestamp);
                    if (isNaN(timestamp.getTime())) {
                        console.error('Invalid timestamp received:', data.timestamp);
                        return;
                    }
                    
                    // Set initial time range if not set
                    if (!this.clockManager.startTime && data.end_time) {
                        const endTime = new Date(data.end_time);
                        if (!isNaN(endTime.getTime())) {
                            this.clockManager.setTimeRange(data.timestamp, data.end_time);
                        } else {
                            console.error('Invalid end time received:', data.end_time);
                        }
                    }
                    
                    // Update current time and reset interpolation base
                    this.clockManager.currentTime = timestamp;
                    this.clockManager.lastUpdateTime = Date.now();
                    this.clockManager.updateDisplay();
                } else {
                    console.error('Received time update without timestamp:', data);
                }
            } catch (error) {
                console.error('Error handling time update:', error);
            }
        });

        // Entity events
        this.socket.on('new_order', (data) => {
            this.orderManager.handleNewOrder(data, this.map);
        });

        this.socket.on('order_completed', (data) => {
            // First handle the order completion in the order manager
            this.orderManager.handleOrderCompleted(data);
            
            // Then update the order history for the rider manager
            this.riderManager.updateOrderHistory(this.orderManager.orderHistory);
            
            // If we have earnings data and an assigned rider, update the rider's earnings
            if (data.earnings !== undefined && data.order_id && this.orderManager.orderHistory[data.order_id]) {
                const order = this.orderManager.orderHistory[data.order_id];
                const riderId = order.assigned_to;
                
                if (riderId && this.riderManager.riders[riderId]) {
                    // Initialize earnings_total if it doesn't exist
                    if (this.riderManager.riders[riderId].earnings_total === undefined) {
                        this.riderManager.riders[riderId].earnings_total = 0;
                    }
                    
                    // Add the earnings from this order
                    this.riderManager.riders[riderId].earnings_total += data.earnings;
                    
                    // Update the rider accordion if it's visible
                    if (document.getElementById('riderAccordion')) {
                        this.riderManager.updateRiderAccordion();
                    }
                }
            }
        });

        // Add a specific handler for order_update events
        this.socket.on('order_update', (data) => {
            if (data.order_id && this.orderManager.orderHistory[data.order_id]) {
                // Update order history with the new data
                this.orderManager.orderHistory[data.order_id] = {
                    ...this.orderManager.orderHistory[data.order_id],
                    ...data
                };

                // If assigned_to is included in the update, ensure it's properly set
                if (data.assigned_to) {
                    this.orderManager.orderHistory[data.order_id].assigned_to = data.assigned_to;
                    console.log(`Order ${data.order_id} assigned to rider ${data.assigned_to}`);
                }

                // Update the rider manager's order history
                this.riderManager.updateOrderHistory(this.orderManager.orderHistory);
            }
        });

        this.socket.on('rider_update', (data) => {
            // Handle rider update without logging
            this.riderManager.handleRiderUpdate(data);
        });

        this.socket.on('dark_stores', (data) => {
            this.darkStoreManager.handleDarkStoresUpdate(data, this.map);
        });

        this.socket.on('new_darkstore', (data) => {
            this.darkStoreManager.handleNewDarkStore(data, this.map);
        });

        this.socket.on('darkstore_stats_update', (data) => {
            this.darkStoreManager.updateDarkstoreStats(data.store_id, data.stats);
        });

        this.socket.on('darkstore_queue_update', (data) => {
            this.darkStoreManager.updateQueueInfo(data.store_id, data.queue_length, data.utilization);
        });

        this.socket.on('darkstore_forecast_update', (data) => {
            this.darkStoreManager.updateDarkstoreForecast(
                data.store_id,
                data.hourly_demand,
                data.max_queue_length,
                data.current_demand
            );
        });

        this.socket.on('darkstore_rider_count_update', (data) => {
            this.darkStoreManager.updateRiderCount(data.store_id, data.count);
        });

        this.socket.on('darkstores_update', (data) => {
            this.darkStoreManager.handleDarkStoresUpdate(data, this.map);
        });

        // Metrics events
        this.socket.on('metrics_update', (data) => {
            this.uiManager.updateMetrics(data);
            if (data.rider_stats) {
                this.riderManager.updateRiderMetrics(data.rider_stats);
            }
        });

        this.socket.on('new_route', (data) => {
            this.riderManager.handleNewRoute(data);
        });

        this.socket.on('remove_route', (data) => {
            this.riderManager.handleRemoveRoute(data);
        });

        this.socket.on('comparative_metrics', (data) => {
            this.uiManager.updateComparativeMetrics(data);
        });

        this.socket.on('previous_stats', (previousStats) => {
            if (!previousStats) return;

            const statsGrid = document.querySelector('.stats-grid');
            const statCards = statsGrid.querySelectorAll('.stat-card');
            
            const statsMapping = {
                'total_orders': 'Total Orders',
                'completed_orders': 'Completed Orders',
                'active_riders': 'Active Riders',
                'available_riders': 'Available Riders',
                'avg_first_mile': 'Avg First Mile',
                'avg_last_mile': 'Avg Last Mile',
                'avg_empty_mile': 'Avg Empty Mile',
                'avg_rider_earnings': 'Avg Rider Earnings',
                'total_payments': 'Total Payments'
            };
            
            statCards.forEach(card => {
                const title = card.querySelector('h4').textContent;
                const statValue = card.querySelector('.stat-value');
                
                const statKey = Object.entries(statsMapping).find(([key, value]) => value === title)?.[0];
                if (statKey && previousStats[statKey] !== undefined) {
                    const value = previousStats[statKey];
                    const formattedValue = statKey.includes('earnings') || statKey.includes('payments') 
                        ? `₹${value.toFixed(2)}`
                        : statKey.includes('mile') 
                            ? value.toFixed(2)
                            : value.toString();
                                
                    statValue.innerHTML = statValue.textContent + 
                        `<div style="font-size: 0.7em; color: #8e8e93; margin-top: 3px;">Previous run: ${formattedValue}</div>`;
                }
            });
        });

        // Add hypothesis metrics socket handler
        this.socket.on('hypothesis_metrics', (data) => {
            this.uiManager.updateOptimizationGoals(data);
        });

        // Network mode metrics event
        this.socket.on('network_mode_metrics_update', (data) => {
            // Check if there's any non-zero metrics data
            let hasRealData = false;
            if (data.metrics) {
                // Check a few key categories
                const categoriesToCheck = ['rider_efficiency', 'order_metrics', 'time_metrics'];
                for (const category of categoriesToCheck) {
                    if (data.metrics[category] && data.metrics[category].metrics) {
                        for (const metricKey in data.metrics[category].metrics) {
                            const value = data.metrics[category].metrics[metricKey].value;
                            if (typeof value === 'number' && value > 0) {
                                hasRealData = true;
                                break;
                            }
                        }
                    }
                    if (hasRealData) break;
                }
            }
            
            // Update the advanced metrics dashboard if it exists
            if (window.networkMetricsDashboard) {
                // Handle the new data format which includes metrics and time_series
                if (data.metrics && data.time_series) {
                    // New format with metrics and time_series
                    window.networkMetricsDashboard.metricsData = data.metrics;
                    window.networkMetricsDashboard.timeSeriesData = data.time_series;
                } else if (typeof data === 'object') {
                    // For backward compatibility with older format (just metrics)
                    window.networkMetricsDashboard.metricsData = data;
                } else {
                    console.error('Unexpected metrics data format:', data);
                    return;
                }
                
                // Only update the UI if the dashboard is open
                if (window.networkMetricsDashboard.modal.classList.contains('active')) {
                    window.networkMetricsDashboard.renderMetricsContent();
                }
            }
        });
        
        // Add handler for automatic excel download
        this.socket.on('download_excel', (data) => {
            console.log('Received auto download Excel request:', data);
            
            // Create a notification to inform user about the download
            const notification = document.createElement('div');
            notification.className = 'notification';
            notification.innerHTML = `<div class="notification-content">
                <i class="fas fa-file-excel"></i>
                <span>Simulation completed. Downloading Excel report...</span>
            </div>`;
            document.body.appendChild(notification);
            
            // Show notification
            setTimeout(() => {
                notification.classList.add('show');
            }, 100);
            
            // Remove notification after download starts
            setTimeout(() => {
                notification.classList.remove('show');
                setTimeout(() => {
                    document.body.removeChild(notification);
                }, 500);
            }, 5000);
            
            // Create and click a download link
            const link = document.createElement('a');
            link.href = data.url;
            link.download = data.filename || 'simulation_data.xlsx';
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        });
    }

    saveStateBeforeDisconnect() {
        // Save important state information
        this.simulationStateBeforeDisconnect = {
            simulationStarted: this.uiManager.simulationStarted,
            isPaused: this.uiManager.isPaused,
            currentMode: this.uiManager.currentMode,
            simulationTime: document.getElementById('simulationTime').textContent,
            speed: parseFloat(document.getElementById('speedValue').textContent) || 1.0
        };
    }
    
    disableUIControls() {
        // Disable UI controls without clearing any data
        document.getElementById('startButton').disabled = true;
        document.getElementById('speedSlider').disabled = true;
        
        // Pause clock so updates stop happening
        this.clockManager.pause();
    }
    
    restoreStateAfterReconnection() {
        // Get the current simulation state from the server
        this.socket.emit('get_simulation_state', (state) => {
            // Re-enable controls
            document.getElementById('startButton').disabled = false;
            document.getElementById('speedSlider').disabled = false;
            
            // Restore simulation mode
            this.socket.emit('set_mode', this.simulationStateBeforeDisconnect.currentMode);
            
            // If simulation was running before disconnect, automatically resume instead of asking
            if (this.simulationStateBeforeDisconnect.simulationStarted) {
                console.log("Automatically resuming simulation after reconnection");
                document.getElementById('connectionStatus').textContent = 'Reconnected - Resuming simulation...';
                
                // Delay slightly to ensure other state has been restored
                setTimeout(() => {
                    this.socket.emit('start_simulation');
                    
                    // If it was paused, also pause it
                    if (this.simulationStateBeforeDisconnect.isPaused) {
                        setTimeout(() => this.socket.emit('pause_simulation'), 500);
                    }
                    
                    // Hide the status message after successful reconnection
                    setTimeout(() => {
                        document.getElementById('connectionStatus').style.display = 'none';
                    }, 3000);
                }, 500);
            } else {
                // Hide the status message if simulation wasn't running
                setTimeout(() => {
                    document.getElementById('connectionStatus').style.display = 'none';
                }, 3000);
            }
        });
    }

    setMap(map) {
        this.map = map;
    }
} 