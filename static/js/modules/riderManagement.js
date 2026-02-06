export class RiderManager {
    constructor() {
        this.map = null;
        this.riders = {}; // Store rider data
        this.markers = {}; // Store rider markers
        this.routes = {}; // Store routes
        this.orderHistory = {}; // Store order history
        this.platformFilters = ['Zepto', 'Blinkit', 'Instamart', 'Zomato', 'Swiggy', 'Others'];
        this.riderStartTimes = {}; // Track active time per rider
        this.riderLoginTimes = {}; // Track when riders log in
        this.riderLogoffTimes = {}; // Track when riders log off
        this.riderIdleTime = {}; // Track idle time for riders
        this.riderStats = {}; // Store the entire riderStats for later use
        this.hasSimplifiedMarkers = false; // Track if simplified markers are being used
    }

    setMap(map) {
        this.map = map;
    }

    filterOrderHistoryByRider(riderId) {
        this.selectedRiderId = riderId;
        
        const orderPills = document.querySelectorAll('.order-pill');
        orderPills.forEach(pill => {
            const orderId = pill.dataset.orderId;
            if (this.orderHistory && this.orderHistory[orderId]) {
                const order = this.orderHistory[orderId];
                if (order.assigned_to === riderId) {
                    pill.style.display = 'block';
                } else {
                    pill.style.display = 'none';
                }
            } else {
                pill.style.display = 'none';
            }
        });
    }

    resetOrderHistoryView() {
        this.selectedRiderId = null;
        
        const orderPills = document.querySelectorAll('.order-pill');
        orderPills.forEach(pill => {
            pill.style.display = 'block';
        });
    }

    /**
     * Refresh all rider markers with a specific marker type
     * @param {String} markerType - The type of marker to use ('dom', 'simplified', etc)
     */
    refreshMarkers(markerType) {
        // Skip if no map is available
        if (!this.map) return;
        
        console.log(`Refreshing all markers with type: ${markerType}`);
        
        // Update our hasSimplifiedMarkers flag to stay in sync
        this.hasSimplifiedMarkers = (markerType === 'simplified');
        
        // Re-create each marker with the new style
        Object.entries(this.riders).forEach(([riderId, rider]) => {
            try {
                if (!this.markers[riderId]) return;
                
                const marker = this.markers[riderId];
                const latlng = marker.getLatLng();
                const status = rider.status || 'available';
                const platform = rider.platform || 'N/A';
                
                // Generate appropriate icon based on the marker type
                if (markerType === 'simplified') {
                    // Create a simple colored dot based on rider status
                    const statusClass = status.toLowerCase();
                    const simplifiedIcon = L.divIcon({
                        html: `<div class="simplified-marker ${statusClass}"></div>`,
                        className: 'simplified-div-icon',
                        iconSize: [8, 8],
                        iconAnchor: [4, 4]
                    });
                    
                    // Update the marker with the new icon
                    marker.setIcon(simplifiedIcon);
                    
                    // Adjust or remove tooltip based on zoom level
                    if (this.map.getZoom() < 14) {
                        if (marker.getTooltip()) {
                            marker.unbindTooltip();
                        }
                    }
                } else {
                    // Create enhanced standard marker
                    const statusClass = status.toLowerCase();
                    const platformClass = platform.toLowerCase();
                    const isMoving = rider.current_speed > 0;
                    const movingClass = isMoving ? 'rider-moving' : '';
                    
                    // Full detail marker HTML
                    const markerHtml = `
                        <div class="marker-container enhanced-marker ${movingClass}">
                            <div class="direction-indicator"></div>
                            <div class="rider-marker-enhanced ${statusClass}">
                                <i class="fa fa-motorcycle"></i>
                                <div class="rider-badge ${platformClass}">${platform.charAt(0).toUpperCase()}</div>
                            </div>
                            <div class="marker-label">${riderId}</div>
                        </div>
                    `;
                    
                    const riderIcon = L.divIcon({
                        html: markerHtml,
                        className: 'custom-div-icon',
                        iconSize: [24, 24],
                        iconAnchor: [12, 28]
                    });
                    
                    marker.setIcon(riderIcon);
                    
                    // Ensure tooltip is added if it was previously removed
                    if (!marker.getTooltip()) {
                        const tooltipContent = this.generateRiderTooltip(
                            riderId, 
                            status,
                            rider.task || '',
                            rider.phase || status,
                            rider.current_order
                        );
                        
                        marker.bindTooltip(tooltipContent, {
                            offset: [0, -30],
                            direction: 'top',
                            className: 'rider-tooltip'
                        });
                    }
                }
            } catch (error) {
                console.error(`Error refreshing marker for rider ${riderId}:`, error);
            }
        });
        
        console.log(`Refreshed ${Object.keys(this.riders).length} markers`);
    }

    updateRiderMetrics(riderStats) {
        // Store the entire riderStats for later use
        this.riderStats = riderStats;
        
        Object.entries(riderStats).forEach(([riderId, stats]) => {
            if (this.riders[riderId]) {
                const totalDistance = stats.total_distance || 0;
                const firstMileTotal = stats.first_mile_total || 0;
                const lastMileTotal = stats.last_mile_total || 0;
                const emptyMileTotal = stats.empty_mile_total || 0;

                // Calculate percentages only if there's actual distance
                const firstMilePercentage = totalDistance > 0 ? (firstMileTotal / totalDistance * 100) : 0;
                const lastMilePercentage = totalDistance > 0 ? (lastMileTotal / totalDistance * 100) : 0;
                const emptyMilePercentage = totalDistance > 0 ? (emptyMileTotal / totalDistance * 100) : 0;
                
                const status = this.riders[riderId].status || stats.status;
                
                // Store active seconds if provided by backend
                if (stats.active_seconds !== undefined) {
                    this.riderStartTimes[riderId] = stats.active_seconds;
                }
                // Otherwise initialize if rider is active
                else if ((status === 'available' || status === 'busy') && !this.riderStartTimes[riderId]) {
                    this.riderStartTimes[riderId] = 0; // Start tracking from 0
                }

                // Ensure earnings data is properly initialized 
                const earningsTotal = stats.earnings_total !== undefined ? stats.earnings_total : (this.riders[riderId]?.earnings_total !== undefined ? this.riders[riderId]?.earnings_total : 0);
                const earningsFirstMile = stats.earnings_first_mile !== undefined ? stats.earnings_first_mile : (this.riders[riderId]?.earnings_first_mile !== undefined ? this.riders[riderId]?.earnings_first_mile : 0);
                const earningsLastMile = stats.earnings_last_mile !== undefined ? stats.earnings_last_mile : (this.riders[riderId]?.earnings_last_mile !== undefined ? this.riders[riderId]?.earnings_last_mile : 0);
                const earningsSurge = stats.earnings_surge !== undefined ? stats.earnings_surge : (this.riders[riderId]?.earnings_surge !== undefined ? this.riders[riderId]?.earnings_surge : 0);

                this.riders[riderId] = {
                    ...this.riders[riderId],
                    orders_completed: stats.orders_completed || 0,
                    total_distance: totalDistance,
                    first_mile_total: firstMileTotal,
                    last_mile_total: lastMileTotal,
                    empty_mile_total: emptyMileTotal,
                    first_mile_avg: stats.first_mile_avg || 0,
                    last_mile_avg: stats.last_mile_avg || 0,
                    empty_mile_avg: stats.empty_mile_avg || 0,
                    avg_speed: stats.avg_speed !== undefined ? stats.avg_speed : this.riders[riderId]?.avg_speed,
                    first_mile_percentage: firstMilePercentage,
                    last_mile_percentage: lastMilePercentage,
                    empty_mile_percentage: emptyMilePercentage,
                    platform: stats.platform || this.riders[riderId].platform || 'N/A',
                    active_seconds: stats.active_seconds !== undefined ? stats.active_seconds : this.riderStartTimes[riderId],
                    active_time: stats.active_time !== undefined ? stats.active_time : (
                        stats.active_seconds !== undefined ? stats.active_seconds : this.riderStartTimes[riderId]
                    ),
                    earnings_total: earningsTotal,
                    earnings_first_mile: earningsFirstMile,
                    earnings_last_mile: earningsLastMile,
                    earnings_surge: earningsSurge,
                    earnings_per_order: stats.earnings_per_order !== undefined ? stats.earnings_per_order : this.riders[riderId]?.earnings_per_order,
                    earnings_per_hour: stats.earnings_per_hour !== undefined ? stats.earnings_per_hour : this.riders[riderId]?.earnings_per_hour
                };
            }
        });
    }

    handleRiderUpdate(data) {
        try {
            const riderId = data.rider_id;
            if (!riderId) {
                console.error('Received rider update without rider_id:', data);
                return;
            }

            const lat = parseFloat(data.lat);
            const lon = parseFloat(data.lon);
            if (isNaN(lat) || isNaN(lon)) {
                console.error('Invalid coordinates in rider update:', data);
                return;
            }
            
            if (!this.map) {
                console.error('Map reference not set in RiderManager');
                return;
            }

            // Check for other riders at the same location
            const OFFSET_DISTANCE = 0.00015; // About 15 meters
            let finalLat = lat;
            let finalLon = lon;
            
            // Count how many other riders are already at this location
            let ridersAtLocation = 0;
            for (const [otherId, marker] of Object.entries(this.markers)) {
                if (otherId === riderId) continue;
                const pos = marker.getLatLng();
                if (Math.abs(pos.lat - lat) < OFFSET_DISTANCE && Math.abs(pos.lng - lon) < OFFSET_DISTANCE) {
                    ridersAtLocation++;
                }
            }
            
            // If there are other riders at this location, arrange them in a circle
            if (ridersAtLocation > 0) {
                const angle = (2 * Math.PI * ridersAtLocation) / (ridersAtLocation + 1);
                finalLat = lat + OFFSET_DISTANCE * Math.cos(angle);
                finalLon = lon + OFFSET_DISTANCE * Math.sin(angle);
            }

            const status = data.status || 'unknown';
            const task = data.task || '';
            const phase = data.phase || status;
            const currentOrder = data.current_order;
            const platform = data.platform || this.riders[riderId]?.platform || 'N/A';
            
            // Check if this is a new rider
            const isNewRider = !this.riders[riderId];
            
            // Track rider login time - use backend data if available
            if (data.login_time) {
                this.riderLoginTimes[riderId] = new Date(data.login_time);
            } else if (!this.riderLoginTimes[riderId]) {
                this.riderLoginTimes[riderId] = new Date();
            }
            
            // Track rider logoff time - use backend data if available
            if (data.logoff_time) {
                this.riderLogoffTimes[riderId] = new Date(data.logoff_time);
            } else if (status === 'offline' || status === 'logged-off') {
                if (!this.riderLogoffTimes[riderId]) {
                    this.riderLogoffTimes[riderId] = new Date();
                }
            }
            
            // Track idle time - use backend data if available
            if (data.idle_time !== undefined) {
                this.riderIdleTime[riderId] = data.idle_time;
            } else if (data.idle_seconds !== undefined) {
                this.riderIdleTime[riderId] = data.idle_seconds;
            } else {
                // Legacy tracking
                if (status === 'available' || status === 'waiting_for_new_order') {
                    if (!this.riderIdleTime[riderId]) {
                        this.riderIdleTime[riderId] = 0;
                    }
                    // We'll increment this in our regular update cycle
                } else {
                    // Reset idle time when rider is no longer idle
                    this.riderIdleTime[riderId] = 0;
                }
            }
            
            // Process break and shift information
            const onBreak = data.on_break || status === 'on_break' || false;
            const breaksTaken = data.breaks_taken || this.riders[riderId]?.breaks_taken || [];
            const totalBreakTime = data.total_break_time || this.riders[riderId]?.total_break_time || 0;
            
            // Get shift information
            const shiftStartTime = data.shift_start_time || this.riders[riderId]?.shift_start_time || null;
            const shiftEndTime = data.shift_end_time || this.riders[riderId]?.shift_end_time || null;
            const shiftHours = data.shift_hours || this.riders[riderId]?.shift_hours || 0;
            const shiftPattern = data.shift_pattern || this.riders[riderId]?.shift_pattern || '';
            
            // Update rider data in our object
            this.riders[riderId] = {
                ...this.riders[riderId],
                id: riderId,
                status: status,
                current_order: currentOrder,
                platform: platform,
                is_qc_rider: data.is_qc_rider || this.riders[riderId]?.is_qc_rider || false,
                current_speed: data.current_speed || 0,
                orders_completed: data.orders_completed || this.riders[riderId]?.orders_completed || 0,
                total_distance: data.total_distance || this.riders[riderId]?.total_distance || 0,
                first_mile_total: data.first_mile_total || this.riders[riderId]?.first_mile_total || 0,
                last_mile_total: data.last_mile_total || this.riders[riderId]?.last_mile_total || 0,
                empty_mile_total: data.empty_mile_total || this.riders[riderId]?.empty_mile_total || 0,
                first_mile_avg: this.riders[riderId]?.first_mile_avg || 0,
                last_mile_avg: this.riders[riderId]?.last_mile_avg || 0,
                empty_mile_avg: this.riders[riderId]?.empty_mile_avg || 0,
                avg_speed: data.avg_speed !== undefined ? data.avg_speed : this.riders[riderId]?.avg_speed,
                first_mile_percentage: this.riders[riderId]?.first_mile_percentage || 0,
                last_mile_percentage: this.riders[riderId]?.last_mile_percentage || 0,
                empty_mile_percentage: this.riders[riderId]?.empty_mile_percentage || 0,
                earnings_total: data.earnings_total !== undefined ? data.earnings_total : (this.riders[riderId]?.earnings_total !== undefined ? this.riders[riderId]?.earnings_total : 0),
                earnings_first_mile: data.earnings_first_mile !== undefined ? data.earnings_first_mile : (this.riders[riderId]?.earnings_first_mile !== undefined ? this.riders[riderId]?.earnings_first_mile : 0),
                earnings_last_mile: data.earnings_last_mile !== undefined ? data.earnings_last_mile : (this.riders[riderId]?.earnings_last_mile !== undefined ? this.riders[riderId]?.earnings_last_mile : 0),
                earnings_surge: data.earnings_surge !== undefined ? data.earnings_surge : (this.riders[riderId]?.earnings_surge !== undefined ? this.riders[riderId]?.earnings_surge : 0),
                earnings_per_order: data.earnings_per_order !== undefined ? data.earnings_per_order : this.riders[riderId]?.earnings_per_order,
                earnings_per_hour: data.earnings_per_hour !== undefined ? data.earnings_per_hour : this.riders[riderId]?.earnings_per_hour,
                login_time: data.login_time || (this.riderLoginTimes[riderId] ? this.riderLoginTimes[riderId].toISOString() : null),
                logoff_time: data.logoff_time || (this.riderLogoffTimes[riderId] ? this.riderLogoffTimes[riderId].toISOString() : null),
                // Prioritize logged_time from backend if available
                logged_time: data.logged_time !== undefined ? data.logged_time : this.riders[riderId]?.logged_time,
                active_seconds: data.active_seconds !== undefined ? data.active_seconds :
                               (data.active_time !== undefined ? data.active_time :
                                this.riders[riderId]?.active_seconds),
                idle_time: data.idle_time !== undefined ? data.idle_time :
                          (data.idle_seconds !== undefined ? data.idle_seconds :
                           this.riderIdleTime[riderId] || 0),
                // Add break and shift information
                on_break: onBreak,
                breaks_taken: breaksTaken,
                total_break_time: totalBreakTime,
                shift_start_time: shiftStartTime,
                shift_end_time: shiftEndTime,
                shift_hours: shiftHours,
                shift_pattern: shiftPattern
            };
            
            // Create or update rider marker
            if (!this.markers[riderId]) {
                // Check if we should be using simplified markers
                const useSimplifiedMarkers = this.shouldUseSimplifiedMarkers();
                
                // Create marker based on current optimization status
                if (useSimplifiedMarkers) {
                    // Create simplified marker (small colored dot)
                    const statusClass = status.toLowerCase();
                    const simplifiedIcon = L.divIcon({
                        html: `<div class="simplified-marker ${statusClass}"></div>`,
                        className: 'simplified-div-icon',
                        iconSize: [8, 8],
                        iconAnchor: [4, 4]
                    });
                    
                    this.markers[riderId] = L.marker([finalLat, finalLon], {
                        icon: simplifiedIcon
                    }).addTo(this.map);
                    
                    // Don't add tooltip to simplified markers (better performance)
                    if (this.map.getZoom() >= 14) {
                        const tooltipContent = this.generateRiderTooltip(riderId, status, task, phase, currentOrder);
                        this.markers[riderId].bindTooltip(tooltipContent, {
                            offset: [0, -15],
                            direction: 'top',
                            className: 'rider-tooltip'
                        });
                    }
                } else {
                    // Create enhanced rider marker (detailed icon)
                    const statusClass = status.toLowerCase();
                    const platformClass = platform.toLowerCase();
                    
                    // Create marker HTML with enhanced styling
                    const markerHtml = `
                        <div class="marker-container enhanced-marker">
                            <div class="direction-indicator"></div>
                            <div class="rider-marker-enhanced ${statusClass}">
                                <i class="fa fa-motorcycle"></i>
                                <div class="rider-badge ${platformClass}">${platform.charAt(0).toUpperCase()}</div>
                            </div>
                            <div class="marker-label">${riderId}</div>
                        </div>
                    `;
                    
                    const riderIcon = L.divIcon({
                        html: markerHtml,
                        className: 'custom-div-icon',
                        iconSize: [24, 24],
                        iconAnchor: [12, 28]
                    });
                    
                    this.markers[riderId] = L.marker([finalLat, finalLon], {
                        icon: riderIcon
                    }).addTo(this.map);
                    
                    // Create enhanced tooltip content
                    const tooltipContent = this.generateRiderTooltip(riderId, status, task, phase, currentOrder);
                    
                    // Add tooltip
                    this.markers[riderId].bindTooltip(tooltipContent, {
                        offset: [0, -30],
                        direction: 'top',
                        className: 'rider-tooltip'
                    });
                }
            } else {
                // Update existing marker with enhanced styling
                const statusClass = status.toLowerCase();
                const platformClass = platform.toLowerCase();
                
                // Check if we should update using simplified markers or normal styling
                if (this.shouldUseSimplifiedMarkers()) {
                    // Update with simplified marker
                    const simplifiedIcon = L.divIcon({
                        html: `<div class="simplified-marker ${statusClass}"></div>`,
                        className: 'simplified-div-icon',
                        iconSize: [8, 8],
                        iconAnchor: [4, 4]
                    });
                    
                    this.markers[riderId].setIcon(simplifiedIcon);
                    this.markers[riderId].setLatLng([finalLat, finalLon]);
                    
                    // Remove tooltip if zoom level is too low for performance
                    if (this.map.getZoom() < 14 && this.markers[riderId].getTooltip()) {
                        this.markers[riderId].unbindTooltip();
                    } else if (this.map.getZoom() >= 14) {
                        // Update or add tooltip for high zoom levels
                        const tooltipContent = this.generateRiderTooltip(riderId, status, task, phase, currentOrder);
                        if (this.markers[riderId].getTooltip()) {
                            this.markers[riderId].setTooltipContent(tooltipContent);
                        } else {
                            this.markers[riderId].bindTooltip(tooltipContent, {
                                offset: [0, -15],
                                direction: 'top',
                                className: 'rider-tooltip'
                            });
                        }
                    }
                } else {
                    // Calculate if rider is moving and direction
                    const isMoving = data.current_speed > 0;
                    const movingClass = isMoving ? 'rider-moving' : '';
                    
                    // Update marker HTML with enhanced styling
                    const markerHtml = `
                        <div class="marker-container enhanced-marker ${movingClass}">
                            <div class="direction-indicator"></div>
                            <div class="rider-marker-enhanced ${statusClass}">
                                <i class="fa fa-motorcycle"></i>
                                <div class="rider-badge ${platformClass}">${platform.charAt(0).toUpperCase()}</div>
                            </div>
                            <div class="marker-label">${riderId}</div>
                        </div>
                    `;
                    
                    const riderIcon = L.divIcon({
                        html: markerHtml,
                        className: 'custom-div-icon',
                        iconSize: [24, 24],
                        iconAnchor: [12, 28]
                    });
                    
                    this.markers[riderId].setIcon(riderIcon);
                    this.markers[riderId].setLatLng([finalLat, finalLon]);
                    
                    // Update tooltip content
                    const tooltipContent = this.generateRiderTooltip(riderId, status, task, phase, currentOrder);
                    this.markers[riderId].setTooltipContent(tooltipContent);
                }
            }
            
            // Update rider accordion if it's visible
            if (document.getElementById('riderAccordion')) {
                this.updateRiderAccordion();
            }
            
            // If this is a new rider being shown for the first time, animate it
            if (isNewRider && this.markers[riderId] && this.markers[riderId]._icon) {
                // Add and remove pulse animation class
                this.markers[riderId]._icon.classList.add('marker-pulse');
                setTimeout(() => {
                    if (this.markers[riderId] && this.markers[riderId]._icon) {
                        this.markers[riderId]._icon.classList.remove('marker-pulse');
                    }
                }, 2000);
            }
            
            // If this is a new rider or we've reached a threshold rider count,
            // trigger optimization check immediately instead of waiting for next scheduled check
            if (isNewRider || Object.keys(this.riders).length === 100) {
                // Dispatch an event to notify about rider count change
                // This will be picked up by the mapOptimizer system
                document.dispatchEvent(new CustomEvent('riderCountChanged', {
                    detail: { count: Object.keys(this.riders).length }
                }));
            }
            
        } catch (error) {
            console.error(`Error handling rider update: ${error.message}`);
        }
    }

    generateRiderTooltip(riderId, status, task, phase, currentOrder) {
        // Extract order number from task if currentOrder is not provided
        if (!currentOrder && task) {
            const orderMatch = task.match(/order\s+(\w+)/i);
            if (orderMatch) {
                currentOrder = orderMatch[1];
            }
        }

        // Format status with proper capitalization
        const formattedStatus = status.charAt(0).toUpperCase() + status.slice(1).toLowerCase();

        // Format task to be more concise
        let formattedTask = 'None';
        if (task) {
            formattedTask = task.charAt(0).toUpperCase() + task.slice(1).toLowerCase();
        }

        return `
            <div class="rider-tooltip">
                <div class="rider-id">Rider ${riderId}</div>
                <div class="tooltip-info">
                    <div class="tooltip-row">
                        <span class="tooltip-label">Status:</span>
                        <span class="tooltip-value status-${status.toLowerCase()}">${formattedStatus}</span>
                    </div>
                    <div class="tooltip-row">
                        <span class="tooltip-label">Task:</span>
                        <span class="tooltip-value">${formattedTask}</span>
                    </div>
                    <div class="tooltip-row">
                        <span class="tooltip-label">Order:</span>
                        <span class="tooltip-value">${currentOrder ? `#${currentOrder}` : 'None'}</span>
                    </div>
                </div>
            </div>
        `;
    }

    updateOrderHistory(orderHistory) {
        if (orderHistory) {
            this.orderHistory = orderHistory;
        }
        if (this.selectedRiderId) {
            this.filterOrderHistoryByRider(this.selectedRiderId);
        }
    }

    handleNewRoute(data) {
        const { route_id, coordinates, route_type } = data;
        
        if (!this.map) {
            console.error('Map reference not set in RiderManager');
            return;
        }
        
        const color = route_type === 'pickup' ? '#FF453A' : 
                     route_type === 'dropoff' ? '#32D74B' : '#9C27B0';
        
        const polyline = L.polyline(coordinates, {
            color: color,
            weight: 3,
            opacity: 0.7,
            className: `route-line ${route_type}`
        }).addTo(this.map);
        
        this.routes[route_id] = polyline;
    }

    handleRemoveRoute(data) {
        const { route_id } = data;
        if (this.routes[route_id]) {
            this.routes[route_id].remove();
            delete this.routes[route_id];
        }
    }

    calculateDistance(lat1, lon1, lat2, lon2) {
        // Simple Euclidean distance for small distances
        return Math.sqrt(Math.pow(lat2 - lat1, 2) + Math.pow(lon2 - lon1, 2));
    }
    
    getPlatformColor(platform) {
        const platformColors = {
            'zepto': '#9C27B0',
            'blinkit': '#FFEB3B',
            'instamart': '#FF9800',
            'swiggy': '#FC8019',
            'zomato': '#E23744'
        };
        return platformColors[platform.toLowerCase()] || '#757575';
    }
    
    getPlatformTextColor(platform) {
        // Return white text for all platforms except for bright ones
        const brightPlatforms = ['blinkit', 'zepto', 'instamart'];
        return brightPlatforms.includes(platform.toLowerCase()) ? '#000000' : '#FFFFFF';
    }

    // Debug method
    debugActiveTime() {
        // Get list of active riders
        const activeRiders = Object.values(this.riders).filter(
            rider => rider.status === 'available' || rider.status === 'busy'
        );
        
        return {
            activeRiderCount: activeRiders.length,
            riderDetails: activeRiders.map(rider => ({
                riderId: rider.id || rider.rider_id,
                status: rider.status,
                active_seconds: rider.active_seconds
            }))
        };
    }

    // Call this method after loading the page to debug
    initDebug() {
        // Only enable in development environment
        if (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') {
            window.debugRiderTimes = () => {
                const debugInfo = this.debugActiveTime();
                console.table(debugInfo.riderDetails);
                return `${debugInfo.activeRiderCount} active riders found`;
            };
            
            // Add a method to manually adjust backend tracking for testing
            window.toggleServerTracking = () => {
                fetch('/toggle_active_time_tracking')
                    .then(response => response.json())
                    .catch(error => {
                        console.error('Error toggling server tracking:', error);
                    });
            };
        }
    }

    // New methods for rider accordion functionality

    updateRiderAccordion() {
        const riderAccordion = document.getElementById('riderAccordion');
        if (!riderAccordion) return;
        
        // Track which riders are currently expanded
        const expandedRiders = new Set();
        const expandedItems = riderAccordion.querySelectorAll('.rider-item.open');
        expandedItems.forEach(item => {
            expandedRiders.add(item.getAttribute('data-rider-id'));
        });
        
        // Track which rider elements already exist to avoid recreating them
        const existingRiderElements = {};
        const existingItems = riderAccordion.querySelectorAll('.rider-item');
        existingItems.forEach(item => {
            const riderId = item.getAttribute('data-rider-id');
            if (riderId) {
                existingRiderElements[riderId] = item;
            }
        });
        
        // Find items being hovered - preserve these completely
        const hoveredItems = Array.from(riderAccordion.querySelectorAll('.rider-item:hover, .rider-item *:hover')).map(el => {
            return el.closest('.rider-item')?.getAttribute('data-rider-id');
        }).filter(Boolean);
        
        // Sort riders by login time (oldest first)
        const sortedRiders = Object.values(this.riders).sort((a, b) => {
            const aTime = this.riderLoginTimes[a.id] ? this.riderLoginTimes[a.id].getTime() : Infinity;
            const bTime = this.riderLoginTimes[b.id] ? this.riderLoginTimes[b.id].getTime() : Infinity;
            return aTime - bTime;
        });
        
        // Keep track of riders we've already seen
        const processedRiders = new Set();
        
        // First update any existing riders
        sortedRiders.forEach(rider => {
            processedRiders.add(rider.id);
            
            // Element already exists - update it in place regardless of hover state
            if (existingRiderElements[rider.id]) {
                const existingItem = existingRiderElements[rider.id];
                
                // Only update the status text and values that should be real-time
                // Skip layout-affecting changes if item is hovered
                const statusEl = existingItem.querySelector('.rider-status');
                if (statusEl) {
                    // Format status for display
                    let statusDisplay = rider.status.replace(/_/g, ' ');
                    statusDisplay = statusDisplay.split(' ').map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ');
                    
                    // Create status class (for CSS styling)
                    const statusClass = rider.status.replace(/_/g, '-').toLowerCase();
                    
                    // Update status text and classes
                    statusEl.textContent = statusDisplay;
                    
                    // Clear existing status classes and add the new one
                    statusEl.className = 'rider-status';
                    statusEl.classList.add(statusClass);
                }
                
                // Update real-time stats that won't cause layout shifts
                const statElements = {
                    'current_speed': '.rider-detail-value:contains("km/h")',
                    'orders_completed': '.rider-detail-value:contains("Orders Completed")',
                    'total_distance': '.rider-detail-value:contains("Total Distance")'
                };
                
                // Update specific values that should remain real-time
                // If rider is being hovered, we'll selectively update only numeric values
                const isHovered = hoveredItems.includes(rider.id);
                
                // Always update current speed and logged time (these are critical real-time values)
                const speedEl = existingItem.querySelector('.rider-detail-item:first-child .rider-detail-value');
                if (speedEl) {
                    speedEl.textContent = `${rider.current_speed ? rider.current_speed.toFixed(1) : '0.0'} km/h`;
                }
                
                // Find logged time element and update it
                const labels = existingItem.querySelectorAll('.rider-detail-label');
                labels.forEach(label => {
                    if (label.textContent.includes('Logged Time')) {
                        const valueEl = label.nextElementSibling;
                        if (valueEl) {
                            const activeTime = this.calculateActiveTime(rider.id);
                            valueEl.textContent = rider.logged_time !== undefined 
                                ? this.formatDuration(rider.logged_time) 
                                : (activeTime > 0 ? this.formatDuration(activeTime) : 'N/A');
                        }
                    }
                });
                
                // Update earnings and distance values if not hovered (these won't cause layout shifts)
                if (!isHovered) {
                    // Find all detail labels to locate the right elements
                    labels.forEach(label => {
                        if (label.textContent.includes('Total Distance')) {
                            const valueEl = label.nextElementSibling;
                            if (valueEl && rider.total_distance) {
                                valueEl.textContent = `${rider.total_distance.toFixed(2)} km`;
                            }
                        }
                        else if (label.textContent.includes('Orders Completed')) {
                            const valueEl = label.nextElementSibling;
                            if (valueEl) {
                                valueEl.textContent = rider.orders_completed || '0';
                            }
                        }
                    });
                }
            } else {
                // Create new item for new riders
                const riderItem = this.createRiderAccordionItem(rider);
                
                // Restore expanded state if it was previously open
                if (expandedRiders.has(rider.id)) {
                    riderItem.classList.add('open');
                    const content = riderItem.querySelector('.rider-content');
                    const toggleIcon = riderItem.querySelector('.rider-toggle i');
                    
                    content.style.padding = '15px';
                    content.style.maxHeight = 'none';
                    toggleIcon.style.transform = 'rotate(180deg)';
                }
                
                // Append to the end
                riderAccordion.appendChild(riderItem);
            }
        });
        
        // Remove any riders that no longer exist
        existingItems.forEach(item => {
            const riderId = item.getAttribute('data-rider-id');
            if (riderId && !processedRiders.has(riderId) && !hoveredItems.includes(riderId)) {
                item.remove();
            }
        });
    }
    
    createRiderAccordionItem(rider) {
        const riderItem = document.createElement('div');
        riderItem.className = 'rider-item';
        riderItem.setAttribute('data-rider-id', rider.id);
        
        // Format status for display
        let statusDisplay = rider.status.replace(/_/g, ' ');
        statusDisplay = statusDisplay.split(' ').map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ');
        
        // Create status class (for CSS styling)
        const statusClass = rider.status.replace(/_/g, '-').toLowerCase();
        
        // Create formatted time strings using backend data if available
        let loginTime = 'N/A';
        let logoffTime = 'N/A';
        let idleTime = 0;
        let hasIdleTime = false;
        
        // Use shift_start_time as login_time to ensure consistency
        if (rider.shift_start_time) {
            loginTime = this.formatTime(new Date(rider.shift_start_time));
        } else if (rider.login_time) {
            loginTime = this.formatTime(new Date(rider.login_time));
        } else if (this.riderLoginTimes[rider.id]) {
            loginTime = this.formatTime(this.riderLoginTimes[rider.id]);
        }
        
        // Use rider.logoff_time from backend if available
        if (rider.logoff_time) {
            logoffTime = this.formatTime(new Date(rider.logoff_time));
        } else if (this.riderLogoffTimes[rider.id]) {
            logoffTime = this.formatTime(this.riderLogoffTimes[rider.id]);
        }
        
        // Calculate active time
        const activeTime = this.calculateActiveTime(rider.id);
        const hasActiveTime = activeTime > 0;
        
        // Use idle_time from backend if available
        if (rider.idle_time !== undefined) {
            idleTime = rider.idle_time;
            hasIdleTime = true;
        } else if (rider.idle_seconds !== undefined) {
            idleTime = rider.idle_seconds;
            hasIdleTime = true;
        } else if (this.riderIdleTime[rider.id]) {
            idleTime = this.riderIdleTime[rider.id];
            hasIdleTime = true;
        }
        
        // Calculate average earnings per order - only if we have actual data
        const hasEarnings = rider.earnings_total !== undefined;
        const hasOrdersCompleted = rider.orders_completed > 0;
        // Use pre-calculated values from backend if available
        const avgEarningsPerOrder = rider.earnings_per_order !== undefined ? 
            rider.earnings_per_order.toFixed(2) : 
            ((hasEarnings && hasOrdersCompleted) ? 
                (rider.earnings_total / rider.orders_completed).toFixed(2) : 'N/A');
        
        // Use pre-calculated earnings per hour from backend if available
        const earningsPerHour = rider.earnings_per_hour !== undefined ? 
            rider.earnings_per_hour.toFixed(2) : 
            ((hasEarnings && hasActiveTime) ? 
                ((rider.earnings_total) / (activeTime / 3600)).toFixed(2) : 'N/A');
        
        // Check if distance data is actually available
        const hasDistanceData = rider.total_distance > 0;
        const totalDistance = rider.total_distance || 0;
        const firstMileTotal = rider.first_mile_total || 0;
        const lastMileTotal = rider.last_mile_total || 0;
        const emptyMileTotal = rider.empty_mile_total || 0;
        
        // Calculate percentages only if there's actual distance data
        const firstMilePercentage = hasDistanceData ? (firstMileTotal / totalDistance * 100).toFixed(1) : 'N/A';
        const lastMilePercentage = hasDistanceData ? (lastMileTotal / totalDistance * 100).toFixed(1) : 'N/A';
        const emptyMilePercentage = hasDistanceData ? (emptyMileTotal / totalDistance * 100).toFixed(1) : 'N/A';
        
        // Time Section
        const timeSection = document.createElement('div');
        timeSection.className = 'rider-content-section';
        
        // Format shift times
        let shiftStartTime = loginTime; // Ensure shift start time matches login time for consistency
        let shiftEndTime = 'N/A';
        let shiftPattern = 'Standard';
        let shiftHours = 'N/A';
        let shiftTimeRemaining = '';
        let onBreak = rider.on_break || false;
        let breaksTaken = rider.breaks_taken || [];
        let totalBreakTime = rider.total_break_time || 0;
        let riderType = rider.type || rider.rider_type || 'unknown';
        
        // Format rider type for display (capitalize and replace underscores with spaces)
        let formattedRiderType = riderType
            .split('_')
            .map(word => word.charAt(0).toUpperCase() + word.slice(1))
            .join(' ');
        
        if (rider.shift_start_time) {
            const startTime = new Date(rider.shift_start_time);
            shiftStartTime = this.formatTime(startTime);
        }
        
        if (rider.shift_end_time) {
            const endTime = new Date(rider.shift_end_time);
            shiftEndTime = this.formatTime(endTime);
            
            // Calculate time remaining in shift
            const now = new Date();
            if (now < endTime && rider.status !== 'offline') {
                const remainingMs = endTime - now;
                const remainingHours = Math.floor(remainingMs / (1000 * 60 * 60));
                const remainingMinutes = Math.floor((remainingMs % (1000 * 60 * 60)) / (1000 * 60));
                shiftTimeRemaining = `${remainingHours}h ${remainingMinutes}m remaining`;
            } else {
                // Show 'Shift complete' when either past end time or rider is offline
                shiftTimeRemaining = 'Shift complete';
            }
        }
        
        if (rider.shift_pattern) {
            shiftPattern = rider.shift_pattern.charAt(0).toUpperCase() + rider.shift_pattern.slice(1);
        }
        
        if (rider.shift_hours) {
            shiftHours = `${rider.shift_hours.toFixed(1)} hours`;
        }
        
        // Format break information
        const formattedBreakTime = totalBreakTime ? `${(totalBreakTime / 60).toFixed(0)} min` : '0 min';
        const breakStatus = onBreak ? 
            '<span class="break-status on-break">On Break</span>' : 
            `<span class="break-status">${breaksTaken.length} breaks taken</span>`;
        
        timeSection.innerHTML = `
            <h4 class="rider-content-title">Time & Shift</h4>
            <div class="rider-detail-grid">
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Login Time</div>
                    <div class="rider-detail-value">${loginTime}</div>
                </div>
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Logged Time</div>
                    <div class="rider-detail-value">${rider.logged_time !== undefined ? this.formatDuration(rider.logged_time) : (hasActiveTime ? this.formatDuration(activeTime) : 'N/A')}</div>
                </div>
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Shift Pattern</div>
                    <div class="rider-detail-value">${shiftPattern}</div>
                </div>
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Shift Duration</div>
                    <div class="rider-detail-value">${shiftHours}</div>
                </div>
            </div>
            
            <div class="shift-details">
                <div class="shift-row">
                    <div class="shift-label">Rider Type:</div>
                    <div class="shift-value">${formattedRiderType}</div>
                </div>
                <div class="shift-row">
                    <div class="shift-label">Shift Start:</div>
                    <div class="shift-value">${shiftStartTime}</div>
                </div>
                <div class="shift-row">
                    <div class="shift-label">Shift End:</div>
                    <div class="shift-value">${shiftEndTime}</div>
                </div>
                <div class="shift-row">
                    <div class="shift-label">Remaining:</div>
                    <div class="shift-value">${shiftTimeRemaining}</div>
                </div>
                <div class="shift-row">
                    <div class="shift-label">Break Time:</div>
                    <div class="shift-value">${formattedBreakTime} ${breakStatus}</div>
                </div>
            </div>
            
            ${breaksTaken.length > 0 ? `
                <div class="breaks-history">
                    <h5 class="break-history-title">Break History</h5>
                    <div class="breaks-list">
                        ${breaksTaken.map(breakItem => `
                            <div class="break-item ${breakItem.type}">
                                <span class="break-type">${breakItem.type === 'meal_break' ? 'Meal Break' : 'Short Break'}</span>
                                <span class="break-time">${this.formatTime(new Date(breakItem.start_time))}</span>
                                <span class="break-duration">${(breakItem.duration / 60).toFixed(1)} min</span>
                            </div>
                        `).join('')}
                    </div>
                </div>
            ` : ''}
        `;
        
        // Create header
        const riderHeader = document.createElement('div');
        riderHeader.className = 'rider-header';
        riderHeader.innerHTML = `
            <div class="rider-header-info">
                <div class="rider-id">Rider ${rider.id}</div>
                <div class="rider-status ${statusClass}">${statusDisplay}</div>
            </div>
            <div class="rider-toggle">
                <i class="fas fa-chevron-down"></i>
            </div>
        `;
        
        // Create content
        const riderContent = document.createElement('div');
        riderContent.className = 'rider-content';
        
        // Status & Speed Section
        const statusSpeedSection = document.createElement('div');
        statusSpeedSection.className = 'rider-content-section';
        statusSpeedSection.innerHTML = `
            <h4 class="rider-content-title">Status & Speed</h4>
            <div class="rider-detail-grid">
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Current Speed</div>
                    <div class="rider-detail-value">${rider.current_speed ? rider.current_speed.toFixed(1) : '0.0'} km/h</div>
                </div>
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Average Speed</div>
                    <div class="rider-detail-value">${rider.avg_speed !== undefined && rider.avg_speed !== null ? rider.avg_speed.toFixed(1) : '0.0'} km/h</div>
                    <div class="rider-detail-note">Distance/Movement Time</div>
                </div>
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Current Status</div>
                    <div class="rider-detail-value">${statusDisplay}</div>
                </div>
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Platform</div>
                    <div class="rider-detail-value">${rider.platform ? rider.platform.charAt(0).toUpperCase() + rider.platform.slice(1) : 'Unknown'}</div>
                </div>
            </div>
        `;
        
        // Orders & Earnings combined section
        const ordersEarningsSection = document.createElement('div');
        ordersEarningsSection.className = 'rider-content-section';
        ordersEarningsSection.innerHTML = `
            <h4 class="rider-content-title">Performance</h4>
            <div class="rider-detail-grid">
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Orders Completed</div>
                    <div class="rider-detail-value">${hasOrdersCompleted ? rider.orders_completed : '0'}</div>
                </div>
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Total Earnings</div>
                    <div class="rider-detail-value">${hasEarnings ? `₹${rider.earnings_total.toFixed(2)}` : 'N/A'}</div>
                </div>
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Earnings/Order</div>
                    <div class="rider-detail-value">${avgEarningsPerOrder !== 'N/A' ? `₹${avgEarningsPerOrder}` : 'N/A'}</div>
                </div>
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Earnings/Hour</div>
                    <div class="rider-detail-value">${earningsPerHour !== 'N/A' ? `₹${earningsPerHour}` : 'N/A'}</div>
                </div>
            </div>
        `;
        
        // Distance Section
        const distanceSection = document.createElement('div');
        distanceSection.className = 'rider-content-section';
        
        distanceSection.innerHTML = `
            <h4 class="rider-content-title">Distance</h4>
            <div class="rider-detail-grid">
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Total Distance</div>
                    <div class="rider-detail-value">${hasDistanceData ? `${totalDistance.toFixed(2)} km` : 'N/A'}</div>
                </div>
                <div class="rider-detail-item">
                    <div class="rider-detail-label">Empty Mile %</div>
                    <div class="rider-detail-value">${hasDistanceData ? `${emptyMilePercentage}%` : 'N/A'}</div>
                </div>
            </div>
            <div class="rider-distance-breakdown">
                <div class="distance-item">
                    <div class="distance-label">First Mile Total</div>
                    <div class="distance-value">${hasDistanceData ? `${firstMileTotal.toFixed(2)} km (${firstMilePercentage}%)` : 'N/A'}</div>
                </div>
                <div class="distance-item">
                    <div class="distance-label">Last Mile Total</div>
                    <div class="distance-value">${hasDistanceData ? `${lastMileTotal.toFixed(2)} km (${lastMilePercentage}%)` : 'N/A'}</div>
                </div>
                <div class="distance-item">
                    <div class="distance-label">Empty Mile Total</div>
                    <div class="distance-value">${hasDistanceData ? `${emptyMileTotal.toFixed(2)} km (${emptyMilePercentage}%)` : 'N/A'}</div>
                </div>
            </div>
        `;
        
        // Create Order History Button
        const orderHistoryBtn = document.createElement('button');
        orderHistoryBtn.className = 'rider-order-history-btn';
        orderHistoryBtn.textContent = 'View Order History';
        orderHistoryBtn.setAttribute('data-rider-id', rider.id);
        orderHistoryBtn.setAttribute('data-action', 'view-history');
        orderHistoryBtn.addEventListener('click', (e) => {
            e.stopPropagation(); // Prevent accordion toggle
            e.preventDefault(); // Prevent any default button behavior
            this.openRiderOrderHistory(rider.id);
        });
        
        // Append all sections to the content
        riderContent.appendChild(statusSpeedSection);
        riderContent.appendChild(timeSection);
        riderContent.appendChild(ordersEarningsSection);
        riderContent.appendChild(distanceSection);
        riderContent.appendChild(orderHistoryBtn);
        
        // Append header and content to the item
        riderItem.appendChild(riderHeader);
        riderItem.appendChild(riderContent);
        
        // Add click event listener to toggle accordion
        riderHeader.addEventListener('click', () => {
            riderItem.classList.toggle('open');
            const content = riderItem.querySelector('.rider-content');
            const toggleIcon = riderItem.querySelector('.rider-toggle i');
            
            if (riderItem.classList.contains('open')) {
                content.style.padding = '15px';
                content.style.maxHeight = 'none';
                toggleIcon.style.transform = 'rotate(180deg)';
            } else {
                content.style.padding = '0';
                content.style.maxHeight = '0';
                toggleIcon.style.transform = 'rotate(0deg)';
            }
        });
        
        return riderItem;
    }
    
    calculateActiveTime(riderId) {
        const rider = this.riders[riderId];
        if (!rider) return 0;
        
        // Prioritize a direct logged_time value from the backend if available
        if (rider.logged_time !== undefined) {
            return rider.logged_time;
        }

        // Then use active_seconds from backend if available
        if (rider.active_seconds !== undefined) {
            return rider.active_seconds;
        }
        
        // Use shift_start_time as the authoritative spawn time
        if (rider.shift_start_time) {
            try {
                const now = new Date();
                const spawnTime = new Date(rider.shift_start_time);
                
                // Validate the parsed time is correct
                if (isNaN(spawnTime.getTime())) {
                    console.error(`Invalid shift_start_time for rider ${riderId}: ${rider.shift_start_time}`);
                    return 0;
                }
                
                // Add validation - Check if shift start time is unreasonably old (e.g., more than 24 hours)
                // This helps catch potential date parsing or timezone issues
                const maxReasonableShiftLength = 24 * 60 * 60 * 1000; // 24 hours in milliseconds
                if ((now - spawnTime) > maxReasonableShiftLength) {
                    console.warn(`Suspiciously long shift detected for rider ${riderId}: ${rider.shift_start_time}`);
                    return 0; // Return 0 instead of a calculated value to indicate an issue
                }
                
                // If rider is logged off, use logoff time as end time
                if (rider.status === 'offline' && rider.logoff_time) {
                    const logoffTime = new Date(rider.logoff_time);
                    if (!isNaN(logoffTime.getTime())) {
                        return Math.floor((logoffTime - spawnTime) / 1000);
                    }
                }
                
                // Return seconds elapsed since spawn time
                return Math.floor((now - spawnTime) / 1000);
            } catch (e) {
                console.error(`Error calculating active time for rider ${riderId}:`, e);
                return 0;
            }
        }
        
        // Last resort: use login_time if available
        if (rider.login_time) {
            try {
                const now = new Date();
                const loginTime = new Date(rider.login_time);
                
                if (!isNaN(loginTime.getTime())) {
                    return Math.floor((now - loginTime) / 1000);
                }
            } catch (e) {
                console.error(`Error using login_time for rider ${riderId}:`, e);
            }
        }
        
        return 0;
    }
    
    formatTime(date) {
        if (!date || isNaN(date.getTime())) {
            return 'N/A';
        }
        
        let hours = date.getHours();
        const minutes = date.getMinutes();
        const ampm = hours >= 12 ? 'PM' : 'AM';
        
        hours = hours % 12;
        hours = hours ? hours : 12; // the hour '0' should be '12'
        
        const formattedMinutes = minutes < 10 ? '0' + minutes : minutes;
        
        return `${hours}:${formattedMinutes} ${ampm}`;
    }
    
    formatDuration(seconds) {
        if (!seconds) return '00:00:00';
        
        // Ensure seconds is a number
        const numSeconds = typeof seconds === 'number' ? seconds : parseFloat(seconds);
        
        // If parsing failed, return a default value
        if (isNaN(numSeconds)) {
            console.error(`Invalid duration value: ${seconds}`);
            return '00:00:00';
        }
        
        // Add validation - Check if the time value seems unreasonable (e.g., more than 24 hours)
        // Cap to reasonable value and log warning
        if (numSeconds > 86400) { // 24 hours in seconds
            console.warn(`Unreasonably large duration detected: ${numSeconds} seconds. This may indicate an issue with time calculation.`);
            
            // Calculate days for better display
            const days = Math.floor(numSeconds / 86400);
            const remainingSeconds = numSeconds % 86400;
            
            // Format the remaining time normally
            const hours = Math.floor(remainingSeconds / 3600);
            const minutes = Math.floor((remainingSeconds % 3600) / 60);
            const secs = Math.floor(remainingSeconds % 60);
            
            // Return time in a more readable format that indicates days
            return `${days}d ${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
        }
        
        const hours = Math.floor(numSeconds / 3600);
        const minutes = Math.floor((numSeconds % 3600) / 60);
        const secs = Math.floor(numSeconds % 60);
        
        return `${hours.toString().padStart(2, '0')}:${minutes.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
    }
    
    openRiderOrderHistory(riderId) {
        const modal = document.getElementById('riderOrderHistoryModal');
        const riderIdSpan = document.getElementById('riderHistoryId');
        const orderPillsContainer = document.getElementById('riderOrderPills');
        
        if (!modal || !riderIdSpan || !orderPillsContainer) return;
        
        // Set rider ID in modal title
        riderIdSpan.textContent = riderId;
        
        // Clear existing order pills
        orderPillsContainer.innerHTML = '';
        
        // Filter orders for this rider
        const riderOrders = Object.values(this.orderHistory || {}).filter(order => order.assigned_to === riderId);
        
        // If no orders, show message
        if (!riderOrders || riderOrders.length === 0) {
            orderPillsContainer.innerHTML = '<div class="no-orders-message">No orders found for this rider.</div>';
        } else {
            // Sort orders by creation time (newest first)
            riderOrders.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
            
            // Create order pills
            riderOrders.forEach(order => {
                const orderPill = this.createOrderPill(order);
                orderPillsContainer.appendChild(orderPill);
            });
        }
        
        // Show modal - use the same class pattern as orderDetailsModal
        modal.classList.add('active');
        
        // Store the modal-open state before we opened this modal
        const wasModalOpen = document.body.classList.contains('modal-open');
        document.body.classList.add('modal-open');
        
        // Add event listener to close button
        const closeBtn = document.getElementById('closeRiderOrderHistory');
        if (closeBtn) {
            closeBtn.onclick = (e) => {
                // Prevent the event from bubbling up to other modals
                e.stopPropagation();
                
                modal.classList.remove('active');
                
                // Only remove modal-open class if no modal was open before we opened this one
                if (!wasModalOpen) {
                    document.body.classList.remove('modal-open');
                }
            };
        }
        
        // Close when clicking overlay
        const overlay = modal.querySelector('.modal-overlay');
        if (overlay) {
            overlay.onclick = (e) => {
                // Prevent the event from bubbling up to other modals
                e.stopPropagation();
                
                modal.classList.remove('active');
                
                // Only remove modal-open class if no modal was open before we opened this one
                if (!wasModalOpen) {
                    document.body.classList.remove('modal-open');
                }
            };
        }
        
        // Add escape key listener
        const escapeHandler = (e) => {
            if (e.key === 'Escape') {
                modal.classList.remove('active');
                
                // Only remove modal-open class if no modal was open before we opened this one
                if (!wasModalOpen) {
                    document.body.classList.remove('modal-open');
                }
                
                document.removeEventListener('keydown', escapeHandler);
            }
        };
        document.addEventListener('keydown', escapeHandler);
    }
    
    createOrderPill(order) {
        const orderPill = document.createElement('div');
        orderPill.className = 'order-pill';
        orderPill.setAttribute('data-order-id', order.id);
        
        // Format created time - handle multiple possible timestamp fields
        let createdDate;
        const possibleDateFields = ['created_at', 'timestamp', 'creation_time', 'assigned_at'];
        
        for (const field of possibleDateFields) {
            if (order[field] && order[field] !== 'undefined') {
                try {
                    createdDate = new Date(order[field]);
                    if (!isNaN(createdDate.getTime())) {
                        break; // Found a valid date
                    }
                } catch (e) {
                    // Invalid date - continue trying other fields
                }
            }
        }
        
        const formattedTime = this.formatTime(createdDate);
        
        // Determine status and class using the new status system
        let statusText = 'Unknown';
        let statusClass = '';
        
        if (order.status === 'completed') {
            statusText = 'Completed';
            statusClass = 'completed';
        } else if (order.status === 'cancelled') {
            statusText = 'Cancelled';
            statusClass = 'cancelled';
        } else if (order.status === 'pending') {
            statusText = 'Pending';
            statusClass = 'pending';
        } else if (order.status === 'assigned') {
            statusText = 'Assigned';
            statusClass = 'assigned';
        } else if (order.status === 'delivering') {
            statusText = 'Delivering';
            statusClass = 'delivering';
        } else if (order.status === 'active' && order.phase === 'moving_to_pickup') {
            statusText = 'Assigned';
            statusClass = 'assigned';
        } else if (order.status === 'active' && (order.phase === 'moving_to_dropoff' || order.phase === 'dropping_off')) {
            statusText = 'Delivering';
            statusClass = 'delivering';
        } else if (order.status === 'active') {
            statusText = 'Assigned';
            statusClass = 'assigned';
        }
        
        // Set platform class
        const platformClass = order.platform ? order.platform.toLowerCase() : '';
        
        orderPill.innerHTML = `
            <div class="order-pill-header">
                <div class="order-pill-id">Order #${order.id}</div>
                <div class="order-pill-platform ${platformClass}">${order.platform || 'N/A'}</div>
            </div>
            <div class="order-pill-details">
                <div class="order-pill-detail">
                    <i class="fas fa-calendar"></i> ${formattedTime}
                </div>
                <div class="order-pill-detail">
                    <i class="fas fa-route"></i> ${(order.total_distance || 0).toFixed(2)} km
                </div>
                <div class="order-pill-status ${statusClass}">
                    ${statusText}
                </div>
            </div>
        `;
        
        // Add click event to open order details
        orderPill.addEventListener('click', (e) => {
            // Stop propagation to prevent closing the rider history modal
            e.stopPropagation();
            
            // Use existing order details modal functionality
            const event = new CustomEvent('openOrderDetails', { 
                detail: { 
                    orderId: order.id,
                    keepRiderModalOpen: true // Flag to indicate we should keep the rider modal open
                } 
            });
            document.dispatchEvent(event);
        });
        
        return orderPill;
    }
    
    // Update rider accordion periodically
    startRiderAccordionUpdates() {
        let updateThrottleTimer = null;
        let userInteractionInProgress = false;
        let lastUpdateTime = Date.now();
        const minStatUpdateInterval = 250; // Quick updates for stats (ms)
        const minFullUpdateInterval = 800; // Slower updates for full layout changes (ms)
        const accordion = document.getElementById('riderAccordion');
        
        const checkUserInteraction = () => {
            // Check if any rider item or button is being hovered
            const hoveredRiders = document.querySelectorAll('.rider-item:hover, .rider-order-history-btn:hover, .rider-header:hover');
            return hoveredRiders.length > 0;
        };
        
        // Create a mutation observer to detect when users interact with accordion
        if (accordion) {
            // Use event capture for better detection of hover states
            accordion.addEventListener('mouseenter', (e) => {
                const target = e.target;
                const isRiderItemOrChild = target.closest('.rider-item') !== null;
                if (isRiderItemOrChild) {
                    userInteractionInProgress = true;
                }
            }, true);
            
            accordion.addEventListener('mouseleave', (e) => {
                const target = e.target;
                const isRiderItemOrChild = target.closest('.rider-item') !== null;
                if (isRiderItemOrChild) {
                    // Delay resetting to prevent flickering during quick mouse movements
                    setTimeout(() => {
                        if (!checkUserInteraction()) {
                            userInteractionInProgress = false;
                        }
                    }, 200);
                }
            }, true);
            
            // Also detect clicks which indicate user interaction
            accordion.addEventListener('click', () => {
                userInteractionInProgress = true;
                // Reset after a longer delay when user has clicked
                setTimeout(() => {
                    if (!checkUserInteraction()) {
                        userInteractionInProgress = false;
                    }
                }, 1000);
            }, true);
        }
        
        // Fast timer for updating just the stats
        setInterval(() => {
            // Only update stats if accordion exists and we have riders
            if (accordion && Object.keys(this.riders).length > 0) {
                const now = Date.now();
                
                // Update idle times for idle riders
                Object.keys(this.riders).forEach(riderId => {
                    const rider = this.riders[riderId];
                    if (rider.status === 'available' || rider.status === 'waiting_for_new_order') {
                        if (!this.riderIdleTime[riderId]) {
                            this.riderIdleTime[riderId] = 0;
                        }
                        this.riderIdleTime[riderId] += 0.25; // Add 0.25 second (250ms)
                    }
                });

                // Update existing rider items with all their stats
                const riderItems = accordion.querySelectorAll('.rider-item');
                riderItems.forEach(item => {
                    const riderId = item.getAttribute('data-rider-id');
                    if (!riderId || !this.riders[riderId]) return;
                    
                    const rider = this.riders[riderId];
                    
                    // Update current speed - always
                    const speedEl = item.querySelector('.rider-detail-item:first-child .rider-detail-value');
                    if (speedEl) {
                        speedEl.textContent = `${rider.current_speed ? rider.current_speed.toFixed(1) : '0.0'} km/h`;
                    }
                    
                    // Update performance metrics - orders completed, total earnings
                    const labels = item.querySelectorAll('.rider-detail-label');
                    labels.forEach(label => {
                        if (label.textContent.includes('Logged Time')) {
                            const valueEl = label.nextElementSibling;
                            if (valueEl) {
                                const activeTime = this.calculateActiveTime(riderId);
                                valueEl.textContent = rider.logged_time !== undefined 
                                    ? this.formatDuration(rider.logged_time) 
                                    : (activeTime > 0 ? this.formatDuration(activeTime) : 'N/A');
                            }
                        }
                        else if (label.textContent.includes('Orders Completed')) {
                            const valueEl = label.nextElementSibling;
                            if (valueEl) {
                                valueEl.textContent = rider.orders_completed || '0';
                            }
                        }
                        else if (label.textContent.includes('Total Earnings')) {
                            const valueEl = label.nextElementSibling;
                            if (valueEl && rider.earnings_total !== undefined) {
                                valueEl.textContent = `₹${rider.earnings_total.toFixed(2)}`;
                            }
                        }
                        else if (label.textContent.includes('Earnings/Order')) {
                            const valueEl = label.nextElementSibling;
                            if (valueEl) {
                                const hasEarnings = rider.earnings_total !== undefined;
                                const hasOrdersCompleted = rider.orders_completed > 0;
                                // Use pre-calculated values from backend if available
                                const avgEarningsPerOrder = rider.earnings_per_order !== undefined ? 
                                    rider.earnings_per_order.toFixed(2) : 
                                    ((hasEarnings && hasOrdersCompleted) ? 
                                        (rider.earnings_total / rider.orders_completed).toFixed(2) : 'N/A');
                                
                                valueEl.textContent = avgEarningsPerOrder !== 'N/A' ? `₹${avgEarningsPerOrder}` : 'N/A';
                            }
                        }
                        else if (label.textContent.includes('Earnings/Hour')) {
                            const valueEl = label.nextElementSibling;
                            if (valueEl) {
                                const hasEarnings = rider.earnings_total !== undefined;
                                const activeTime = this.calculateActiveTime(riderId);
                                const hasActiveTime = activeTime > 0;
                                
                                // Use pre-calculated earnings per hour from backend if available
                                const earningsPerHour = rider.earnings_per_hour !== undefined ? 
                                    rider.earnings_per_hour.toFixed(2) : 
                                    ((hasEarnings && hasActiveTime) ? 
                                        ((rider.earnings_total) / (activeTime / 3600)).toFixed(2) : 'N/A');
                                
                                valueEl.textContent = earningsPerHour !== 'N/A' ? `₹${earningsPerHour}` : 'N/A';
                            }
                        }
                        else if (label.textContent.includes('Total Distance')) {
                            const valueEl = label.nextElementSibling;
                            if (valueEl && rider.total_distance) {
                                valueEl.textContent = `${rider.total_distance.toFixed(2)} km`;
                            }
                        }
                    });
                    
                    // Update distance breakdown values
                    const distanceItems = item.querySelectorAll('.distance-item');
                    distanceItems.forEach(distItem => {
                        const distLabel = distItem.querySelector('.distance-label');
                        const distValue = distItem.querySelector('.distance-value');
                        
                        if (!distLabel || !distValue) return;
                        
                        if (distLabel.textContent.includes('First Mile')) {
                            if (rider.first_mile_total !== undefined && rider.total_distance > 0) {
                                const percentage = (rider.first_mile_total / rider.total_distance * 100).toFixed(1);
                                distValue.textContent = `${rider.first_mile_total.toFixed(2)} km (${percentage}%)`;
                            }
                        }
                        else if (distLabel.textContent.includes('Last Mile')) {
                            if (rider.last_mile_total !== undefined && rider.total_distance > 0) {
                                const percentage = (rider.last_mile_total / rider.total_distance * 100).toFixed(1);
                                distValue.textContent = `${rider.last_mile_total.toFixed(2)} km (${percentage}%)`;
                            }
                        }
                        else if (distLabel.textContent.includes('Empty Mile')) {
                            if (rider.empty_mile_total !== undefined && rider.total_distance > 0) {
                                const percentage = (rider.empty_mile_total / rider.total_distance * 100).toFixed(1);
                                distValue.textContent = `${rider.empty_mile_total.toFixed(2)} km (${percentage}%)`;
                            }
                        }
                    });
                    
                    // Update percentage in Empty Mile % field
                    const emptyMileLabels = item.querySelectorAll('.rider-detail-label');
                    emptyMileLabels.forEach(label => {
                        if (label.textContent.includes('Empty Mile %')) {
                            const valueEl = label.nextElementSibling;
                            if (valueEl && rider.empty_mile_total !== undefined && rider.total_distance > 0) {
                                const percentage = (rider.empty_mile_total / rider.total_distance * 100).toFixed(1);
                                valueEl.textContent = `${percentage}%`;
                            }
                        }
                    });
                });
            }
        }, minStatUpdateInterval);
        
        // Slower timer for full layout updates
        setInterval(() => {
            // Check time since last update
            const now = Date.now();
            const timeSinceLastUpdate = now - lastUpdateTime;
            
            // Only update if:
            // 1. No user interaction is happening
            // 2. We're not already waiting for an update
            // 3. Enough time has passed since last update
            if (!userInteractionInProgress && 
                !updateThrottleTimer && 
                timeSinceLastUpdate >= minFullUpdateInterval) {
                
                // Double-check for user interaction at the moment of scheduling
                if (!checkUserInteraction()) {
                    updateThrottleTimer = setTimeout(() => {
                        // Triple-check for user interaction right before updating
                        if (!checkUserInteraction()) {
                            this.updateRiderAccordion();
                            lastUpdateTime = Date.now();
                        }
                        updateThrottleTimer = null;
                    }, 50); // Quick timeout just to yield to the event loop
                }
            }
        }, 1000);
    }

    /**
     * Determines if simplified markers should be used based on several factors
     * @returns {boolean} True if simplified markers should be used
     */
    shouldUseSimplifiedMarkers() {
        // Check our explicit flag first (set by refreshMarkers)
        if (this.hasSimplifiedMarkers) {
            return true;
        }
        
        // Check rider count - this is the primary indicator
        if (Object.keys(this.riders).length > 100) {
            return true;
        }
        
        // Check DOM for optimization indicator
        const optimizationIndicator = document.getElementById('optimization-status');
        if (optimizationIndicator && 
            (optimizationIndicator.textContent.includes('Simplified') ||
             optimizationIndicator.textContent.includes('Extreme'))) {
            return true;
        }
        
        return false;
    }
} 