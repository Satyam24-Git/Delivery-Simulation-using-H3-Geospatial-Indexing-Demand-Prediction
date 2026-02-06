export class UIManager {
    constructor(socket) {
        this.socket = socket;
        this.isPaused = false;
        this.simulationStarted = false;
        this.speedDebounceTimeout = null;
        this.currentMode = 'network';
        this.darkstores = new Map();
        this.riderManager = null; // Will be set from main.js
        
        this.initializeUI();
        this.initializeDarkstoreHandlers();
    }

    initializeUI() {
        // Initialize mode selection
        const networkModeRadio = document.getElementById('networkMode');
        const fleetModeRadio = document.getElementById('fleetMode');
        const currentModeElement = document.getElementById('currentMode');
        const platformSelector = document.getElementById('platformSelector');

        // Set initial state based on server configuration
        this.socket.emit('get_simulation_state', (state) => {
            if (state && state.current_mode === 'fleet') {
                networkModeRadio.checked = false;
                fleetModeRadio.checked = true;
                currentModeElement.textContent = 'Fleet';
                platformSelector.style.display = 'block';
                this.currentMode = 'fleet';
                
                // Initialize platform selection
                this.updateSelectedPlatforms();
            } else {
                networkModeRadio.checked = true;
                fleetModeRadio.checked = false;
                currentModeElement.textContent = 'Network';
                platformSelector.style.display = 'none';
                this.currentMode = 'network';
            }
        });

        // Add event listeners for mode selection
        networkModeRadio.addEventListener('change', () => {
            if (networkModeRadio.checked) {
                this.currentMode = 'network';
                this.socket.emit('set_mode', 'network');
                currentModeElement.textContent = 'Network';
                platformSelector.style.display = 'none';
            }
        });

        fleetModeRadio.addEventListener('change', () => {
            if (fleetModeRadio.checked) {
                this.currentMode = 'fleet';
                this.socket.emit('set_mode', 'fleet');
                currentModeElement.textContent = 'Fleet';
                platformSelector.style.display = 'block';
                
                // Send currently selected platforms
                this.updateSelectedPlatforms();
            }
        });
        
        // Initialize platform checkboxes
        this.initializePlatformCheckboxes();

        // Emit initial mode to server
        this.socket.emit('set_mode', this.currentMode);

        // Toggle sidebar
        const toggleButton = document.getElementById('toggleSidebar');
        const sidebar = document.getElementById('sidebar');

        toggleButton.addEventListener('click', () => {
            sidebar.classList.toggle('collapsed');
            toggleButton.classList.toggle('collapsed');
        });

        // Speed control
        const speedSlider = document.getElementById('speedSlider');
        const speedValue = document.getElementById('speedValue');

        speedSlider.addEventListener('input', (e) => {
            const speed = parseFloat(e.target.value);
            speedValue.textContent = speed.toFixed(1) + 'x';
            
            speedValue.style.color = '#ffd700';
            speedValue.style.transition = 'color 0.3s ease';
            
            if (this.speedDebounceTimeout) {
                clearTimeout(this.speedDebounceTimeout);
            }
            
            this.speedDebounceTimeout = setTimeout(() => {
                this.socket.emit('set_speed', speed);
                speedValue.style.color = '#f7b500';
            }, 100);
        });

        speedSlider.addEventListener('mousemove', (e) => {
            const rect = speedSlider.getBoundingClientRect();
            const x = e.clientX - rect.left;
            const percentage = x / rect.width;
            const speed = parseFloat(speedSlider.min) + (parseFloat(speedSlider.max) - parseFloat(speedSlider.min)) * percentage;
            speedSlider.title = `Speed: ${speed.toFixed(1)}x`;
        });

        // Initialize simulation controls
        this.initializeSimulationControls();

        // Order History Sidebar Toggle
        const toggleOrderHistoryButton = document.getElementById('toggleOrderHistory');
        const orderHistorySidebar = document.getElementById('orderHistorySidebar');

        toggleOrderHistoryButton.addEventListener('click', () => {
            orderHistorySidebar.classList.toggle('collapsed');
            toggleOrderHistoryButton.classList.toggle('collapsed');
        });
        
        // Add toggle functionality for stats panel
        const toggleStatsButton = document.getElementById('toggleStatsPanel');
        const statsGrid = document.getElementById('statsGrid');
        const riderSection = document.querySelector('.rider-section');
        
        if (toggleStatsButton && statsGrid) {
            toggleStatsButton.addEventListener('click', () => {
                statsGrid.classList.toggle('collapsed');
                toggleStatsButton.classList.toggle('collapsed');
                
                // Adjust rider section when stats are collapsed/expanded
                if (riderSection) {
                    if (statsGrid.classList.contains('collapsed')) {
                        riderSection.style.flexGrow = '1';
                    } else {
                        riderSection.style.flexGrow = '0.5';  // Less space when stats are shown
                    }
                }
                
                // Save state to localStorage
                const isCollapsed = statsGrid.classList.contains('collapsed');
                localStorage.setItem('statsPanel_collapsed', isCollapsed);
            });
            
            // Check if stats panel was previously collapsed or set default (collapsed)
            const wasCollapsed = localStorage.getItem('statsPanel_collapsed');
            // Default to collapsed if not set previously
            const shouldCollapse = wasCollapsed === null ? true : wasCollapsed === 'true';
            
            if (shouldCollapse) {
                statsGrid.classList.add('collapsed');
                toggleStatsButton.classList.add('collapsed');
                
                // Maximize rider section space
                if (riderSection) {
                    riderSection.style.flexGrow = '1';
                }
            }
        }
    }

    initializeSimulationControls() {
        const startButton = document.getElementById('startButton');

        startButton.innerHTML = '<i class="fas fa-play"></i>';
        startButton.classList.remove('paused');
        startButton.disabled = false;

        startButton.addEventListener('click', () => {
            if (startButton.disabled) return;

            if (!this.simulationStarted) {
                this.socket.emit('start_simulation');
            } else if (!this.isPaused) {
                this.socket.emit('pause_simulation');
            } else {
                this.socket.emit('resume_simulation');
            }
        });
    }

    updateMetrics(data) {
        // Handle the case where totalOrders is 0 but completedOrders has a value
        // This ensures we don't have division by zero in our calculations
        const displayTotalOrders = data.totalOrders || 0;
        const displayCompletedOrders = data.completedOrders || 0;
        const effectiveTotalOrders = displayTotalOrders === 0 && displayCompletedOrders > 0 ? 
            displayCompletedOrders : displayTotalOrders;
        
        document.getElementById('totalOrders').textContent = displayTotalOrders;
        document.getElementById('completedOrders').textContent = displayCompletedOrders;
        document.getElementById('activeRiders').textContent = data.activeRiders || 0;
        document.getElementById('availableRiders').textContent = data.availableRiders || 0;
        document.getElementById('idleRiders').textContent = data.idleRiders || 0;
        document.getElementById('totalRidersCreated').textContent = data.totalRidersCreated || 0;
        
        // Use the avgOrdersPerRider value directly from the API
        document.getElementById('avgOrdersPerRider').textContent = data.avgOrdersPerRider || '0.0';
        
        // Calculate per-rider averages from rider stats
        let totalRiders = 0;
        let totalFirstMile = 0;
        let totalLastMile = 0;
        let totalEmptyMile = 0;
        let totalDistance = 0;

        if (data.rider_stats) {
            const riders = Object.values(data.rider_stats);
            totalRiders = riders.length;
            
            // Calculate totals across all riders
            riders.forEach(rider => {
                const riderFirstMile = rider.first_mile_total || 0;
                const riderLastMile = rider.last_mile_total || 0;
                const riderEmptyMile = rider.empty_mile_total || 0;
                const riderTotal = riderFirstMile + riderLastMile + riderEmptyMile;
                
                totalFirstMile += riderFirstMile;
                totalLastMile += riderLastMile;
                totalEmptyMile += riderEmptyMile;
                totalDistance += riderTotal;
            });
        }

        // Calculate averages per rider
        const avgFirstMile = totalRiders > 0 ? totalFirstMile / totalRiders : 0;
        const avgLastMile = totalRiders > 0 ? totalLastMile / totalRiders : 0;
        const avgEmptyMile = totalRiders > 0 ? totalEmptyMile / totalRiders : 0;
        const avgTotalDistance = totalRiders > 0 ? totalDistance / totalRiders : 0;
        
        // Calculate percentages based on average rider distances
        const firstMilePct = avgTotalDistance > 0 ? (avgFirstMile / avgTotalDistance * 100) : 0;
        const lastMilePct = avgTotalDistance > 0 ? (avgLastMile / avgTotalDistance * 100) : 0;
        const emptyMilePct = avgTotalDistance > 0 ? (avgEmptyMile / avgTotalDistance * 100) : 0;
        
        // Set distance metrics with 2 decimal places and percentage indicators
        document.getElementById('avgFirstMile').innerHTML = avgFirstMile 
            ? `<span class="distance-value">${avgFirstMile.toFixed(2)}</span><span class="percentage-value">${firstMilePct.toFixed(1)}%</span>` 
            : '<span class="distance-value">0.00</span><span class="percentage-value">0.0%</span>';
        document.getElementById('avgLastMile').innerHTML = avgLastMile 
            ? `<span class="distance-value">${avgLastMile.toFixed(2)}</span><span class="percentage-value">${lastMilePct.toFixed(1)}%</span>` 
            : '<span class="distance-value">0.00</span><span class="percentage-value">0.0%</span>';
        document.getElementById('avgEmptyMile').innerHTML = avgEmptyMile 
            ? `<span class="distance-value">${avgEmptyMile.toFixed(2)}</span><span class="percentage-value">${emptyMilePct.toFixed(1)}%</span>` 
            : '<span class="distance-value">0.00</span><span class="percentage-value">0.0%</span>';
        
        // Update platform riders
        document.getElementById('zeptoRiders').textContent = data.Zepto || 0;
        document.getElementById('blinkitRiders').textContent = data.Blinkit || 0;
        document.getElementById('instamartRiders').textContent = data.Instamart || 0;
        document.getElementById('zomatoRiders').textContent = data.Zomato || 0;
        document.getElementById('swiggyRiders').textContent = data.Swiggy || 0;
        document.getElementById('otherRiders').textContent = data.Others || 0;
        
        // Update financial metrics with ₹ symbol and 2 decimal places
        document.getElementById('avgRiderEarnings').textContent = `₹${data.avgRiderEarnings ? data.avgRiderEarnings.toFixed(2) : '0.00'}`;
        document.getElementById('totalPayments').textContent = `₹${data.totalPayments ? data.totalPayments.toFixed(2) : '0.00'}`;
        
        // Update active time metrics - convert from seconds to hours
        const totalActiveTimeHours = data.total_active_time ? data.total_active_time / 3600 : 0;
        const avgActiveTimeHours = data.avg_active_time ? data.avg_active_time / 3600 : 0;
        document.getElementById('totalActiveTime').textContent = totalActiveTimeHours.toFixed(2);
        document.getElementById('avgActiveTime').textContent = avgActiveTimeHours.toFixed(2);
        
        // Update right side order stats if needed
        if (this.updateRightSideStats) {
            this.updateRightSideStats(data);
        }
    }

    // Add new method to update right side order stats
    updateRightSideStats(data) {
        // Update orders generated (total orders)
        document.getElementById('rightTotalOrders').textContent = data.totalOrders;
        
        // Update active orders (total - completed)
        const activeOrders = data.totalOrders - data.completedOrders;
        document.getElementById('rightActiveOrders').textContent = activeOrders;
        
        // Update completed orders
        document.getElementById('rightCompletedOrders').textContent = data.completedOrders;
        
        // Update platform-specific counts
        if (data.platform_stats) {
            const platformCounts = {
                total: {
                    zomato: 0,
                    swiggy: 0,
                    zepto: 0,
                    blinkit: 0,
                    instamart: 0
                },
                active: {
                    zomato: 0,
                    swiggy: 0,
                    zepto: 0,
                    blinkit: 0,
                    instamart: 0
                },
                completed: {
                    zomato: 0,
                    swiggy: 0,
                    zepto: 0,
                    blinkit: 0,
                    instamart: 0
                }
            };
            
            // Debug logging
            console.log('Platform stats received:', JSON.stringify(data.platform_stats));
            
            // Process platform stats to extract order counts
            Object.entries(data.platform_stats).forEach(([platform, stats]) => {
                const platformLower = platform.toLowerCase();
                
                // Map capitalized platform names to lowercase ones
                // This handles both "Zepto" and "zepto" mapping to "zepto" in our platformCounts
                let normalizedPlatform = platformLower;
                
                // Apply stricter normalization for consistent platform mapping
                if (platformLower === 'zepto' || platformLower.includes('zepto')) normalizedPlatform = 'zepto';
                if (platformLower === 'blinkit' || platformLower.includes('blinkit')) normalizedPlatform = 'blinkit';
                if (platformLower === 'instamart' || platformLower === 'swiggyinstamart' || platformLower.includes('instamart')) normalizedPlatform = 'instamart';
                if (platformLower === 'zomato' || platformLower.includes('zomato')) normalizedPlatform = 'zomato';
                if ((platformLower === 'swiggy' || platformLower.includes('swiggy')) && !platformLower.includes('instamart')) normalizedPlatform = 'swiggy';
                
                if (platformCounts.total.hasOwnProperty(normalizedPlatform)) {
                    // Handle both new nested structure and old flat structure
                    if (typeof stats === 'object' && stats !== null) {
                        // New structure with nested properties
                        platformCounts.total[normalizedPlatform] = stats.total_orders || 0;
                        platformCounts.completed[normalizedPlatform] = stats.completed_orders || 0;
                        // Calculate active orders for this platform
                        platformCounts.active[normalizedPlatform] = 
                            (stats.total_orders || 0) - (stats.completed_orders || 0);
                        
                        // Debug logging for QC platforms
                        if (['zepto', 'blinkit', 'instamart'].includes(normalizedPlatform)) {
                            console.log(`QC Platform ${platform} (normalized: ${normalizedPlatform}) stats:`, {
                                total: platformCounts.total[normalizedPlatform],
                                completed: platformCounts.completed[normalizedPlatform],
                                active: platformCounts.active[normalizedPlatform]
                            });
                        }
                    }
                }
            });
            
            // Update UI for each platform
            for (const platform of ['zomato', 'swiggy', 'zepto', 'blinkit', 'instamart']) {
                // Total orders by platform
                const totalElement = document.getElementById(`right${platform.charAt(0).toUpperCase() + platform.slice(1)}Orders`);
                if (totalElement) {
                    totalElement.textContent = platformCounts.total[platform];
                }
                
                // Active orders by platform
                const activeElement = document.getElementById(`rightActive${platform.charAt(0).toUpperCase() + platform.slice(1)}Orders`);
                if (activeElement) {
                    activeElement.textContent = platformCounts.active[platform];
                }
                
                // Completed orders by platform
                const completedElement = document.getElementById(`rightCompleted${platform.charAt(0).toUpperCase() + platform.slice(1)}Orders`);
                if (completedElement) {
                    // Debug for quick commerce platforms
                    if (['zepto', 'blinkit', 'instamart'].includes(platform)) {
                        console.log(`Setting ${platform} completed orders to: ${platformCounts.completed[platform]}`);
                    }
                    completedElement.textContent = platformCounts.completed[platform];
                }
            }
        }
    }

    updatePlatformStats(platformStats) {
        const platformRiders = {
            'zepto': 0,
            'blinkit': 0,
            'instamart': 0,
            'zomato': 0,
            'swiggy': 0,
            'others': 0
        };

        Object.entries(platformStats).forEach(([platform, stats]) => {
            const platformLower = platform.toLowerCase();
            if (platformLower in platformRiders) {
                platformRiders[platformLower] = stats.total_riders;
            } else {
                platformRiders.others += stats.total_riders;
            }
        });

        document.getElementById('zeptoRiders').textContent = platformRiders.zepto;
        document.getElementById('blinkitRiders').textContent = platformRiders.blinkit;
        document.getElementById('instamartRiders').textContent = platformRiders.instamart;
        document.getElementById('zomatoRiders').textContent = platformRiders.zomato;
        document.getElementById('swiggyRiders').textContent = platformRiders.swiggy;
        document.getElementById('otherRiders').textContent = platformRiders.others;
        
        // Only set totalRidersCreated if it wasn't already set from metrics directly
        const currentTotalRiders = document.getElementById('totalRidersCreated').textContent;
        if (currentTotalRiders === '0') {
            const totalRiders = Object.values(platformRiders).reduce((a, b) => a + b, 0);
            document.getElementById('totalRidersCreated').textContent = totalRiders;
        }
    }

    updateComparativeMetrics(data) {
        document.getElementById('comparativeStats').style.display = 'block';
        
        document.getElementById('fleetTotalOrders').textContent = data.fleet_metrics.total_orders;
        document.getElementById('fleetCompletedOrders').textContent = data.fleet_metrics.completed_orders;
        document.getElementById('fleetTotalRiders').textContent = Object.keys(data.fleet_metrics.rider_stats).length;
        document.getElementById('fleetAvgOrders').textContent = (data.fleet_metrics.completed_orders / Object.keys(data.fleet_metrics.rider_stats).length).toFixed(1);
        
        let fleetTotalDistance = 0;
        let fleetEmptyMiles = 0;
        Object.values(data.fleet_metrics.rider_stats).forEach(stats => {
            fleetTotalDistance += stats.total_distance;
            fleetEmptyMiles += stats.empty_mile_total;
        });
        document.getElementById('fleetTotalDistance').textContent = fleetTotalDistance.toFixed(1);
        document.getElementById('fleetEmptyMiles').textContent = fleetEmptyMiles.toFixed(1);
        
        document.getElementById('networkTotalOrders').textContent = data.network_metrics.total_orders;
        document.getElementById('networkCompletedOrders').textContent = data.network_metrics.completed_orders;
        document.getElementById('networkTotalRiders').textContent = Object.keys(data.network_metrics.rider_stats).length;
        document.getElementById('networkAvgOrders').textContent = (data.network_metrics.completed_orders / Object.keys(data.network_metrics.rider_stats).length).toFixed(1);
        
        let networkTotalDistance = 0;
        let networkEmptyMiles = 0;
        Object.values(data.network_metrics.rider_stats).forEach(stats => {
            networkTotalDistance += stats.total_distance;
            networkEmptyMiles += stats.empty_mile_total;
        });
        document.getElementById('networkTotalDistance').textContent = networkTotalDistance.toFixed(1);
        document.getElementById('networkEmptyMiles').textContent = networkEmptyMiles.toFixed(1);
        
        this.updateChangeValues(data.changes);
    }

    updateChangeValues(changes) {
        const updateChange = (elementId, change) => {
            const element = document.getElementById(elementId);
            element.textContent = `${change > 0 ? '+' : ''}${change.toFixed(1)}%`;
            element.className = 'change-value ' + (change > 0 ? 'positive' : 'negative');
        };
        
        updateChange('ordersChange', changes.orders);
        updateChange('completedChange', changes.completed);
        updateChange('ridersChange', changes.riders);
        updateChange('avgOrdersChange', changes.avg_orders);
        updateChange('distanceChange', changes.distance);
        updateChange('emptyMilesChange', changes.empty_miles);
    }
    
    // New function to handle hypothesis metrics and update optimization goals
    updateOptimizationGoals(data) {
        // Show the optimization goals section
        document.getElementById('optimizationGoals').style.display = 'block';
        
        // Update rider reduction goal
        this.updateGoalProgress('riderReductionProgress', 'riderReductionValue', 
            data.rider_reduction_percentage || 0, 10, true);
            
        // Update empty miles goal
        this.updateGoalProgress('emptyMilesProgress', 'emptyMilesValue', 
            data.empty_miles_reduction_percentage || 0, 15, true);
            
        // Update earnings per hour goal
        this.updateGoalProgress('earningsProgress', 'earningsValue', 
            data.earnings_increase_percentage || 0, 12, false);
            
        // Update rider utilization goal
        this.updateGoalProgress('utilizationProgress', 'utilizationValue', 
            data.utilization_increase_percentage || 0, 20, false);
            
        // Update SLA performance goal
        const pickupSLA = data.pickup_sla_percentage || 0;
        const deliverySLA = data.delivery_sla_percentage || 0;
        const avgSLA = (pickupSLA + deliverySLA) / 2;
        // For SLA, we want to maintain above 95%, so calculate how close we are to that goal
        const slaProgress = avgSLA >= 95 ? 100 : (avgSLA / 95) * 100;
        this.updateGoalProgress('slaProgress', 'slaValue', slaProgress, 100, false);
            
        // Update orders per rider goal
        this.updateGoalProgress('ordersPerRiderProgress', 'ordersPerRiderValue', 
            data.orders_per_rider_increase_percentage || 0, 15, false);
    }
    
    // Helper function to update progress bars
    updateGoalProgress(progressBarId, valueId, currentValue, targetValue, isReduction) {
        // Calculate progress percentage (how close are we to the target)
        let progressPercentage = 0;
        
        if (isReduction) {
            // For reduction goals, positive value means we're reducing (good)
            progressPercentage = (currentValue / targetValue) * 100;
        } else {
            // For increase goals, positive value means we're increasing (good)
            progressPercentage = (currentValue / targetValue) * 100;
        }
        
        // Cap at 100%
        progressPercentage = Math.min(progressPercentage, 100);
        
        // Update the progress bar width
        const progressBar = document.getElementById(progressBarId);
        progressBar.style.width = `${progressPercentage}%`;
        
        // Update the value text
        const valueElement = document.getElementById(valueId);
        valueElement.textContent = `${currentValue.toFixed(1)}%`;
        
        // Add appropriate class based on progress
        progressBar.className = 'progress-bar';
        if (progressPercentage < 25) {
            progressBar.classList.add('poor');
        } else if (progressPercentage < 50) {
            progressBar.classList.add('warning');
        } else if (progressPercentage < 75) {
            progressBar.classList.add('good');
        } else {
            progressBar.classList.add('excellent');
        }
    }

    initializeDarkstoreHandlers() {
        this.socket.on('new_darkstore', (data) => {
            this.darkstores.set(data.store_id, data.store);
            this.createOrUpdateDarkstoreCounter(data.store_id, data.store);
        });

        this.socket.on('darkstore_rider_count_update', (data) => {
            const store = this.darkstores.get(data.store_id);
            if (store) {
                store.locked_riders = data.count;
                this.updateDarkstoreCounter(data.store_id, data.count);
            }
        });
    }

    createOrUpdateDarkstoreCounter(storeId, store) {
        const existingMarker = document.querySelector(`[data-darkstore-id="${storeId}"]`);
        if (!existingMarker) {
            // If the marker doesn't exist yet, it will be created by the map
            // The map code should call updateDarkstoreCounter when creating markers
            return;
        }
        this.updateDarkstoreCounter(storeId, store.locked_riders);
    }

    updateDarkstoreCounter(storeId, count) {
        const marker = document.querySelector(`[data-darkstore-id="${storeId}"]`);
        if (!marker) return;

        let counter = marker.querySelector('.darkstore-rider-count');
        if (!counter) {
            counter = document.createElement('div');
            counter.className = 'darkstore-rider-count';
            marker.appendChild(counter);
        }
        counter.textContent = count;
    }

    initializePlatformCheckboxes() {
        // Get all platform checkboxes
        const platformCheckboxes = document.querySelectorAll('input[name="platform"]');
        
        // Add event listeners to all checkboxes
        platformCheckboxes.forEach(checkbox => {
            checkbox.addEventListener('change', () => {
                // Only send updates in fleet mode
                if (this.currentMode === 'fleet') {
                    this.updateSelectedPlatforms();
                }
            });
        });
    }
    
    updateSelectedPlatforms() {
        // Get all checked platform checkboxes
        const checkedPlatforms = Array.from(
            document.querySelectorAll('input[name="platform"]:checked')
        ).map(checkbox => checkbox.value);
        
        // Ensure at least one platform is selected
        if (checkedPlatforms.length === 0) {
            // If none selected, re-check the first checkbox
            const firstCheckbox = document.querySelector('input[name="platform"]');
            if (firstCheckbox) {
                firstCheckbox.checked = true;
                checkedPlatforms.push(firstCheckbox.value);
            }
        }
        
        // Send selected platforms to server
        this.socket.emit('set_platforms', checkedPlatforms.join(','));
    }

    // Set riderManager reference
    setRiderManager(riderManager) {
        this.riderManager = riderManager;
        
        // Start rider accordion updates once we have the reference
        if (this.riderManager) {
            this.riderManager.startRiderAccordionUpdates();
            
            // Initialize rider order history modal events
            this.initializeRiderOrderHistoryModal();
        }
    }
    
    // Initialize rider order history modal events
    initializeRiderOrderHistoryModal() {
        const modal = document.getElementById('riderOrderHistoryModal');
        const closeBtn = document.getElementById('closeRiderOrderHistory');
        
        if (!modal || !closeBtn) return;
        
        // Close modal when clicking X button
        closeBtn.addEventListener('click', () => {
            modal.style.display = 'none';
        });
        
        // Close modal when clicking outside of it
        window.addEventListener('click', (e) => {
            if (e.target === modal || e.target.classList.contains('modal-overlay')) {
                modal.style.display = 'none';
            }
        });
    }
} 