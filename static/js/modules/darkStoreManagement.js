export class DarkStoreManager {
    constructor(socket) {
        this.socket = socket;
        this.darkStoreMarkers = {};
        this.darkStoreRiderCounts = {};
        this.darkStoreStats = {};
        this.stores = {};  // Add store information storage
        this.map = null;  // Initialize map reference as null
        
        this.initializeSocketHandlers();
    }

    setMap(map) {
        this.map = map;
        // Initialize any existing darkstores if we have them
        Object.values(this.stores).forEach(store => {
            this.handleNewDarkStore({
                store: store,
                store_id: store.id
            });
        });
    }

    initializeSocketHandlers() {
        this.socket.on('darkstore_queue_update', (data) => {
            this.updateQueueInfo(data.store_id, data.queue_length, data.utilization);
        });

        this.socket.on('darkstore_stats_update', (data) => {
            this.updateDarkstoreStats(data.store_id, data.stats);
        });

        this.socket.on('darkstore_forecast_update', (data) => {
            this.updateDarkstoreForecast(data.store_id, data.hourly_demand, data.max_queue_length, data.current_demand);
        });

        this.socket.on('new_darkstore', (data) => {
            this.handleNewDarkStore(data);
        });
    }

    getUtilizationClass(utilization) {
        if (utilization >= 0.8) return 'high-utilization';
        if (utilization >= 0.5) return 'medium-utilization';
        return 'low-utilization';
    }

    getUtilizationText(count) {
        if (count <= 3) return 'Low';
        if (count <= 7) return 'Medium';
        return 'High';
    }

    createTooltipContent(store, color) {
        // More detailed tooltip with enhanced styling
        return `
            <div class="enhanced-tooltip">
                <h3>${store.platform} Darkstore</h3>
                <div class="info-row">
                    <span class="info-label">Location:</span>
                    <span class="info-value">${store.name || store.address || 'Unknown'}</span>
                </div>
                <div class="info-row">
                    <span class="info-label">Active Riders:</span>
                    <span class="info-value">${this.darkStoreRiderCounts[store.id] || 0}</span>
                </div>
                ${this.darkStoreStats[store.id] ? `
                <div class="info-row">
                    <span class="info-label">Pending Orders:</span>
                    <span class="info-value">${this.darkStoreStats[store.id].pending_orders || 0}</span>
                </div>
                <div class="info-row">
                    <span class="info-label">Completed Today:</span>
                    <span class="info-value">${this.darkStoreStats[store.id].completed_orders || 0}</span>
                </div>
                ` : ''}
                <div class="info-row">
                    <span class="info-label">Platform:</span>
                    <span class="platform-indicator" style="background-color: ${color}; color: ${store.platform.toLowerCase() === 'blinkit' ? '#000000' : '#FFFFFF'}">
                        ${store.platform}
                    </span>
                </div>
            </div>
        `;
    }

    _getUtilizationClass(utilization) {
        if (!utilization) return 'low';
        if (utilization >= 0.8) return 'critical';
        if (utilization >= 0.5) return 'warning';
        return 'normal';
    }

    initializeDarkStores(darkStores, map) {
        // Store map reference if provided
        if (map) {
            this.map = map;
        }

        // If map is not initialized yet, store the darkstores and return
        if (!this.map) {
            darkStores.forEach(store => {
                this.stores[store.id] = store;
            });
            return;
        }

        darkStores.forEach(store => {
            this.stores[store.id] = store;  // Store the store information
            const platformClass = store.platform.toLowerCase();
            const color = {
                'zepto': '#9C27B0',  // Purple
                'blinkit': '#FFEB3B',  // Yellow
                'instamart': '#FF9800'  // Orange
            }[store.platform.toLowerCase()] || '#757575';

            // Create enhanced darkstore marker
            const markerHtml = `
                <div class="marker-container enhanced-marker">
                    <div class="darkstore-marker-enhanced ${platformClass}">
                        <div class="darkstore-icon-enhanced ${this.getUtilizationClass(0)}">
                            <i class="fas fa-warehouse" style="color: ${color}"></i>
                        </div>
                        <div class="darkstore-rider-count-enhanced">0</div>
                    </div>
                    <div class="marker-label">${store.platform}</div>
                </div>
            `;

            const marker = L.marker([store.lat, store.lng], {
                icon: L.divIcon({
                    className: 'custom-div-icon',
                    html: markerHtml,
                    iconSize: [24, 24],
                    iconAnchor: [12, 28]
                })
            });

            // Add the marker to the map
            marker.addTo(this.map);

            // Create enhanced tooltip
            const tooltipContent = this.createTooltipContent(store, color);
            
            marker.bindTooltip(tooltipContent, {
                permanent: false,
                direction: 'top',
                className: 'enhanced-tooltip',
                offset: [0, -30]
            });

            this.darkStoreMarkers[store.id] = marker;
            this.darkStoreRiderCounts[store.id] = 0;
        });
    }

    handleNewDarkStore(data) {
        const store = data.store;
        const storeId = data.store_id;
        
        this.stores[storeId] = store;  // Store the store information
        
        // If map is not initialized yet, just store the data and return
        if (!this.map) {
            return;
        }
        
        const platformClass = store.platform.toLowerCase();
        const color = {
            'zepto': '#9C27B0',
            'blinkit': '#FFEB3B',
            'instamart': '#FF9800'
        }[store.platform.toLowerCase()] || '#757575';
        
        // Create enhanced darkstore marker
        const markerHtml = `
            <div class="marker-container enhanced-marker">
                <div class="darkstore-marker-enhanced ${platformClass}">
                    <div class="darkstore-icon-enhanced ${this.getUtilizationClass(0)}">
                        <i class="fas fa-warehouse" style="color: ${color}"></i>
                    </div>
                    <div class="darkstore-rider-count-enhanced">0</div>
                </div>
                <div class="marker-label">${store.platform}</div>
            </div>
        `;
        
        const marker = L.marker([store.lat, store.lng], {
            icon: L.divIcon({
                className: 'custom-div-icon',
                html: markerHtml,
                iconSize: [24, 24],
                iconAnchor: [12, 28]
            })
        });
        
        // Add the marker to the map
        marker.addTo(this.map);
        
        // Create enhanced tooltip
        const tooltipContent = this.createTooltipContent(store, color);
        
        marker.bindTooltip(tooltipContent, {
            permanent: false,
            direction: 'top',
            className: 'enhanced-tooltip',
            offset: [0, -30]
        });

        this.darkStoreMarkers[storeId] = marker;
        this.darkStoreRiderCounts[storeId] = 0;
        this.darkStoreStats[storeId] = {};
    }

    updateRiderCount(storeId, count) {
        if (this.darkStoreMarkers[storeId]) {
            const marker = this.darkStoreMarkers[storeId];
            const markerElement = marker.getElement();
            
            if (markerElement) {
                // Update the count in the enhanced marker
                const countElement = markerElement.querySelector('.darkstore-rider-count-enhanced');
                if (countElement) {
                    countElement.textContent = count;
                }
                
                // Update the icon utilization class
                const iconElement = markerElement.querySelector('.darkstore-icon-enhanced');
                if (iconElement) {
                    iconElement.className = `darkstore-icon-enhanced ${this.getUtilizationClass(count)}`;
                }
            }
            
            this.darkStoreRiderCounts[storeId] = count;
            this.updateTooltip(storeId);
        }
    }

    handleDarkStoresUpdate(data, map) {
        if (!data || !Array.isArray(data)) {
            console.error('Invalid dark stores data received:', data);
            return;
        }
        
        // Clear existing dark store markers
        Object.values(this.darkStoreMarkers).forEach(marker => {
            if (marker.isDarkStore) {
                map.removeLayer(marker);
            }
        });
        this.darkStoreMarkers = {};
        this.darkStoreRiderCounts = {};

        // Add new dark store markers
        data.forEach(store => {
            if (!store.lat || !store.lng) {
                console.error('Invalid store coordinates:', store);
                return;
            }
            
            this.handleNewDarkStore({
                store: store,
                store_id: store.id
            });
        });
    }

    updateQueueInfo(storeId, queueLength, utilization) {
        if (!this.darkStoreStats[storeId]) {
            this.darkStoreStats[storeId] = {};
        }
        
        this.darkStoreStats[storeId].queue_length = queueLength;
        this.darkStoreStats[storeId].utilization = utilization;

        const marker = this.darkStoreMarkers[storeId];
        if (marker) {
            const icon = marker.getElement()?.querySelector('.darkstore-icon');
            if (icon) {
                icon.className = `darkstore-icon ${this.getUtilizationClass(utilization)}`;
            }
        }

        this.updateTooltip(storeId);
    }

    updateDarkstoreStats(storeId, stats) {
        if (!this.darkStoreStats[storeId]) {
            this.darkStoreStats[storeId] = {};
        }
        
        // Ensure we preserve existing values while updating with new ones
        this.darkStoreStats[storeId] = {
            ...this.darkStoreStats[storeId],
            ...stats,
            queue_length: stats.queue_length ?? this.darkStoreStats[storeId].queue_length,
            utilization: stats.utilization ?? this.darkStoreStats[storeId].utilization,
            current_demand: stats.current_demand ?? this.darkStoreStats[storeId].current_demand,
            max_queue_length: stats.max_queue_length ?? this.darkStoreStats[storeId].max_queue_length,
            spawned_riders: stats.spawned_riders ?? this.darkStoreStats[storeId].spawned_riders,
            available_riders: stats.available_riders ?? this.darkStoreStats[storeId].available_riders,
            hourly_demand: stats.hourly_demand ?? this.darkStoreStats[storeId].hourly_demand ?? {}
        };

        // Update marker icon based on utilization
        const marker = this.darkStoreMarkers[storeId];
        if (marker) {
            const icon = marker.getElement()?.querySelector('.darkstore-icon');
            if (icon) {
                icon.className = `darkstore-icon ${this.getUtilizationClass(stats.utilization)}`;
            }
        }

        this.updateTooltip(storeId);
    }

    updateDarkstoreForecast(storeId, hourlyDemand, maxQueueLength, currentDemand) {
        if (!this.darkStoreStats[storeId]) {
            this.darkStoreStats[storeId] = {};
        }

        // Update forecast data while preserving other stats
        this.darkStoreStats[storeId] = {
            ...this.darkStoreStats[storeId],
            hourly_demand: hourlyDemand,
            max_queue_length: maxQueueLength,
            current_demand: currentDemand
        };

        this.updateTooltip(storeId);
    }

    updateTooltip(storeId) {
        const marker = this.darkStoreMarkers[storeId];
        const store = this.stores[storeId];
        if (marker && store) {
            const color = {
                'zepto': '#9C27B0',
                'blinkit': '#FFEB3B',
                'instamart': '#FF9800'
            }[store.platform.toLowerCase()] || '#757575';

            const tooltipContent = this.createTooltipContent(
                store,
                color
            );
            
            marker.setTooltipContent(tooltipContent);
        }
    }
} 