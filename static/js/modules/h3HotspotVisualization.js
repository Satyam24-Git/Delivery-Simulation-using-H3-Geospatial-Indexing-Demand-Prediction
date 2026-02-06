/** H3 Hotspot Visualization Module
 * 
 * Renders H3 hexagon polygons on the map to visualize predicted high-demand areas.
 * Uses H3 library to convert hex IDs to polygon coordinates and Leaflet to render them.
 */

export class H3HotspotVisualization {
    constructor(map, socket) {
        this.map = map;
        this.socket = socket;
        this.h3Layer = null;  // Leaflet layer group for H3 polygons
        this.hotspots = {};  // Cache of current hotspots
        this.cachedHotspotData = null;  // Cache hotspot data before H3 library loads
        this.enabled = true;
        this.minDemandThreshold = 0.0;  // Minimum predicted orders to display
        this.h3LibraryReady = false;  // Track if H3 library is ready
        
        // Simulation time tracking for dynamic updates
        this.lastSimulationTime = null;  // Last simulation time when hotspots were updated
        this.updateIntervalMinutes = 5;  // Update hotspots every 5 minutes of simulation time (more responsive)
        
        // Create layer group for H3 polygons first
        this.h3Layer = L.layerGroup().addTo(this.map);
        console.log("H3 layer group created and added to map");
        
        // Initialize H3 library (load from CDN if not available)
        this.initH3Library();
    }
    
    initH3Library() {
        // Check if H3 library is already loaded
        if (typeof h3 !== 'undefined') {
            console.log("H3 library already loaded");
            this.onH3LibraryReady();
            return;
        }
        
        // Check if script is already being loaded
        if (document.querySelector('script[src*="h3-js"]')) {
            console.log("H3 library script already in DOM, waiting for load...");
            // Wait for it to load
            const checkInterval = setInterval(() => {
                if (typeof h3 !== 'undefined') {
                    clearInterval(checkInterval);
                    this.onH3LibraryReady();
                }
            }, 100);
            return;
        }
        
        // Load H3 library from CDN
        const script = document.createElement('script');
        script.src = 'https://unpkg.com/h3-js@4.1.0/dist/h3-js.umd.js';
        script.async = true;
        script.onload = () => {
            console.log("H3 library loaded successfully");
            if (typeof h3 === 'undefined') {
                console.error("H3 library loaded but h3 object is undefined");
                return;
            }
            console.log("H3 object available:", typeof h3);
            console.log("H3.cellToBoundary available:", typeof h3.cellToBoundary);
            this.onH3LibraryReady();
        };
        script.onerror = () => {
            console.error("Failed to load H3 library from CDN");
            // Try alternative CDN
            const altScript = document.createElement('script');
            altScript.src = 'https://cdn.jsdelivr.net/npm/h3-js@4.1.0/dist/h3-js.umd.js';
            altScript.async = true;
            altScript.onload = () => {
                console.log("H3 library loaded from alternative CDN");
                this.onH3LibraryReady();
            };
            altScript.onerror = () => {
                console.error("Failed to load H3 library from alternative CDN");
            };
            document.head.appendChild(altScript);
        };
        document.head.appendChild(script);
    }
    
    onH3LibraryReady() {
        this.h3LibraryReady = true;
        console.log("H3 library is ready for use");
        
        // Render cached data if available
        if (this.cachedHotspotData) {
            console.log("Rendering cached hotspot data after H3 library load");
            this.updateHotspots(this.cachedHotspotData);
        } else if (this.hotspots && Object.keys(this.hotspots).length > 0) {
            // Fallback: re-render existing hotspots
            const hotspotsData = {
                hotspots: Object.values(this.hotspots).map(h => h.data)
            };
            this.updateHotspots(hotspotsData);
        } else if (this.enabled) {
            // Request hotspots if we don't have any yet
            console.log("Requesting hotspots after H3 library ready");
            if (this.socket) {
                this.socket.emit('get_ml_hotspots');
            }
        }
    }
    
    /**
     * Update hotspots visualization
     * @param {Object} hotspotsData - Hotspot data from server
     */
    updateHotspots(hotspotsData) {
        if (!this.enabled) {
            console.log("H3 hotspots disabled, skipping update");
            return;
        }
        
        // Cache the data even if H3 isn't loaded yet
        this.cachedHotspotData = hotspotsData;
        
        // Check if H3 is available
        if (typeof h3 === 'undefined') {
            console.warn("H3 library not yet loaded, data cached for later rendering");
            // Try to initialize H3 library again
            this.initH3Library();
            return;
        }
        
        // Log update details
        const hotspotCount = hotspotsData?.hotspots?.length || 0;
        const simTime = hotspotsData?.simulation_time || 'unknown';
        console.log(`Updating H3 hotspots: ${hotspotCount} hotspots at simulation time ${simTime}`);
        
        // Verify H3 functions are available
        if (typeof h3.cellToBoundary !== 'function' && typeof h3.h3ToGeoBoundary !== 'function') {
            console.error("H3 library loaded but cellToBoundary function not available");
            console.log("Available H3 functions:", Object.keys(h3).filter(k => typeof h3[k] === 'function'));
            return;
        }
        
        try {
            // Clear existing polygons
            this.h3Layer.clearLayers();
            this.hotspots = {};
            
            if (!hotspotsData || !hotspotsData.hotspots || !Array.isArray(hotspotsData.hotspots)) {
                console.warn("Invalid hotspots data:", hotspotsData);
                return;
            }
            
            if (hotspotsData.hotspots.length === 0) {
                console.log("No hotspots to display");
                return;
            }
            
            // Process each hotspot
            hotspotsData.hotspots.forEach(hotspot => {
                if (!hotspot.hex_id || !hotspot.lat || !hotspot.lng) {
                    return;
                }
                
                // Filter by minimum demand threshold
                if (hotspot.predicted_orders < this.minDemandThreshold) {
                    console.log(`Skipping hotspot ${hotspot.hex_id}: predicted_orders ${hotspot.predicted_orders} < threshold ${this.minDemandThreshold}`);
                    return;
                }
                
                console.log(`Processing hotspot: ${hotspot.hex_id}, orders: ${hotspot.predicted_orders}, lat: ${hotspot.lat}, lng: ${hotspot.lng}`);
                
                try {
                    // Get H3 cell boundary (polygon coordinates)
                    let hexBoundary;
                    let latlngs;
                    
                    // Try different H3 API variations
                    if (typeof h3.cellToBoundary === 'function') {
                        try {
                            // h3-js v4+ API: cellToBoundary(hex, formatAsGeoJson)
                            // formatAsGeoJson=false returns [[lat, lng], ...]
                            hexBoundary = h3.cellToBoundary(hotspot.hex_id, false);
                        } catch (e) {
                            // Try without formatAsGeoJson parameter
                            hexBoundary = h3.cellToBoundary(hotspot.hex_id);
                        }
                    } else if (typeof h3.h3ToGeoBoundary === 'function') {
                        // Alternative API name
                        hexBoundary = h3.h3ToGeoBoundary(hotspot.hex_id);
                    } else {
                        console.error("H3 cellToBoundary function not found");
                        return;
                    }
                    
                    if (!hexBoundary || !Array.isArray(hexBoundary) || hexBoundary.length === 0) {
                        console.error(`Empty or invalid boundary for hex ${hotspot.hex_id}:`, hexBoundary);
                        return;
                    }
                    
                    // Convert H3 boundary to Leaflet LatLng array
                    // H3 typically returns [[lat, lng], ...] or [[lng, lat], ...]
                    latlngs = hexBoundary.map((coord, idx) => {
                        if (Array.isArray(coord) && coord.length >= 2) {
                            // Try both [lat, lng] and [lng, lat] formats
                            // Leaflet uses [lat, lng]
                            const lat = coord[0];
                            const lng = coord[1];
                            
                            // Validate: lat should be between -90 and 90, lng between -180 and 180
                            // If lat > 90 or lat < -90, they're probably swapped
                            if (Math.abs(lat) <= 90 && Math.abs(lng) <= 180) {
                                return [lat, lng];
                            } else {
                                // Coordinates are swapped, fix them
                                return [lng, lat];
                            }
                        } else if (coord && typeof coord === 'object') {
                            // Handle object format {lat, lng} or {0: lat, 1: lng}
                            return [coord.lat || coord[0] || 0, coord.lng || coord[1] || 0];
                        } else {
                            console.error(`Invalid coordinate at index ${idx}:`, coord);
                            return null;
                        }
                    }).filter(coord => coord !== null && coord[0] !== 0 && coord[1] !== 0);
                    
                    if (latlngs.length < 3) {
                        console.error(`Not enough valid boundary points for hex ${hotspot.hex_id}: ${latlngs.length}`);
                        return;
                    }
                    
                    // Close the polygon by adding first point at the end
                    if (latlngs[0][0] !== latlngs[latlngs.length - 1][0] || 
                        latlngs[0][1] !== latlngs[latlngs.length - 1][1]) {
                        latlngs.push([latlngs[0][0], latlngs[0][1]]);
                    }
                    
                    console.log(`Processing hex ${hotspot.hex_id}, boundary points: ${latlngs.length}`);
                    
                    // Calculate color based on predicted demand
                    const color = this.getColorForDemand(hotspot.predicted_orders);
                    const opacity = this.getOpacityForConfidence(hotspot.confidence || 0.6);
                    
                    // Create polygon with explicit styling
                    const polygon = L.polygon(latlngs, {
                        color: color,
                        fillColor: color,
                        fillOpacity: opacity,
                        weight: 2,
                        opacity: 0.8,
                        interactive: true,
                        bubblingMouseEvents: true
                    });
                    
                    // Ensure polygon is visible
                    polygon.setStyle({
                        fillOpacity: opacity,
                        opacity: 0.8
                    });
                    
                    // Add tooltip
                    const tooltipContent = this.createTooltipContent(hotspot);
                    polygon.bindTooltip(tooltipContent, {
                        permanent: false,
                        direction: 'top',
                        className: 'h3-hotspot-tooltip'
                    });
                    
                    // Add popup with more details
                    const popupContent = this.createPopupContent(hotspot);
                    polygon.bindPopup(popupContent, {
                        className: 'h3-hotspot-popup'
                    });
                    
                    // Add to layer
                    polygon.addTo(this.h3Layer);
                    
                    // Verify polygon was added
                    if (!this.h3Layer.hasLayer(polygon)) {
                        console.error(`Failed to add polygon for hex ${hotspot.hex_id} to layer`);
                        return;
                    }
                    
                    // Cache hotspot
                    this.hotspots[hotspot.hex_id] = {
                        polygon: polygon,
                        data: hotspot
                    };
                    
                    console.log(`Successfully added polygon for hex ${hotspot.hex_id} at [${latlngs[0][0]}, ${latlngs[0][1]}]`);
                    
                } catch (error) {
                    console.error(`Error rendering H3 hex ${hotspot.hex_id}:`, error);
                    console.error('Error details:', error.stack);
                }
            });
            
            const renderedCount = Object.keys(this.hotspots).length;
            console.log(`Rendered ${renderedCount} H3 hotspot polygons`);
            
            // Verify layer has polygons
            const layerCount = this.h3Layer.getLayers().length;
            console.log(`H3 layer contains ${layerCount} polygons`);
            
            if (renderedCount !== layerCount) {
                console.warn(`Mismatch: ${renderedCount} hotspots cached but ${layerCount} in layer`);
            }
            
            // Log some sample hotspots for debugging
            if (Object.keys(this.hotspots).length > 0) {
                const sample = Object.values(this.hotspots)[0];
                const bounds = sample.polygon.getBounds();
                console.log("Sample hotspot:", {
                    hex_id: sample.data.hex_id,
                    predicted_orders: sample.data.predicted_orders,
                    lat: sample.data.lat,
                    lng: sample.data.lng,
                    bounds: bounds.toBBoxString()
                });
                
            // Check if sample is in map bounds
            if (this.map) {
                const mapBounds = this.map.getBounds();
                const isInBounds = mapBounds.intersects(bounds);
                console.log(`Sample hotspot in map bounds: ${isInBounds}`);
                if (!isInBounds) {
                    console.warn("Hotspots may be outside current map view. Try zooming out.");
                    // Optionally fit map to show all hotspots
                    if (renderedCount > 0) {
                        const allBounds = L.latLngBounds(
                            Object.values(this.hotspots).map(h => {
                                const b = h.polygon.getBounds();
                                return [b.getSouth(), b.getWest(), b.getNorth(), b.getEast()];
                            }).flat()
                        );
                        // Don't auto-zoom, just log
                        console.log("Hotspot bounds:", allBounds.toBBoxString());
                    }
                }
                
                // Force map to invalidate size and redraw
                this.map.invalidateSize();
            }
            }
            
        } catch (error) {
            console.error("Error updating H3 hotspots:", error);
        }
    }
    
    /**
     * Get color for demand level
     * @param {number} demand - Predicted order count
     * @returns {string} Hex color code
     */
    getColorForDemand(demand) {
        // Color scale: green (low) -> yellow (medium) -> red (high)
        // Thresholds: < 10 = green, 10-20 = yellow, > 20 = red
        
        if (demand < 10) {
            // Green to yellow gradient
            const ratio = demand / 10;
            const r = Math.floor(34 + (255 - 34) * ratio);
            const g = 139;
            const b = Math.floor(34 + (193 - 34) * ratio);
            return `rgb(${r}, ${g}, ${b})`;
        } else if (demand < 20) {
            // Yellow to orange gradient
            const ratio = (demand - 10) / 10;
            const r = 255;
            const g = Math.floor(193 - (69 - 0) * ratio);
            const b = 0;
            return `rgb(${r}, ${g}, ${b})`;
        } else {
            // Orange to red gradient
            const ratio = Math.min((demand - 20) / 20, 1.0);
            const r = 255;
            const g = Math.floor(140 - 140 * ratio);
            const b = 0;
            return `rgb(${r}, ${g}, ${b})`;
        }
    }
    
    /**
     * Get opacity based on confidence
     * @param {number} confidence - Prediction confidence (0-1)
     * @returns {number} Opacity value (0-1)
     */
    getOpacityForConfidence(confidence) {
        // Map confidence (0-1) to opacity (0.3-0.7)
        return 0.3 + (confidence * 0.4);
    }
    
    /**
     * Create tooltip content for hotspot
     * @param {Object} hotspot - Hotspot data
     * @returns {string} HTML content
     */
    createTooltipContent(hotspot) {
        return `
            <div class="h3-tooltip">
                <strong>Predicted Orders:</strong> ${hotspot.predicted_orders.toFixed(1)}<br>
                <small>${hotspot.source || 'prediction'}</small>
            </div>
        `;
    }
    
    /**
     * Create popup content for hotspot
     * @param {Object} hotspot - Hotspot data
     * @returns {string} HTML content
     */
    createPopupContent(hotspot) {
        let content = `
            <div class="h3-popup">
                <h4>High Demand Area</h4>
                <p><strong>Predicted Orders:</strong> ${hotspot.predicted_orders.toFixed(1)}</p>
                <p><strong>Source:</strong> ${this.formatSource(hotspot.source)}</p>
        `;
        
        if (hotspot.ml_prediction !== null && hotspot.ml_prediction !== undefined) {
            content += `<p><strong>ML Prediction:</strong> ${hotspot.ml_prediction.toFixed(1)}</p>`;
        }
        
        content += `
                <p><strong>Confidence:</strong> ${(hotspot.confidence * 100).toFixed(0)}%</p>
                <p><small>H3 Hex: ${hotspot.hex_id}</small></p>
            </div>
        `;
        
        return content;
    }
    
    /**
     * Format source name for display
     * @param {string} source - Source identifier
     * @returns {string} Formatted source name
     */
    formatSource(source) {
        const sourceMap = {
            'known_future_orders': 'Known Future Orders',
            'prediction': 'Statistical Prediction',
            'ml_prediction': 'ML Prediction',
            'ml_enhanced': 'ML Enhanced'
        };
        return sourceMap[source] || source;
    }
    
    /**
     * Toggle visualization on/off
     * @param {boolean} enabled - Whether to enable visualization
     */
    setEnabled(enabled) {
        this.enabled = enabled;
        if (!enabled) {
            this.h3Layer.clearLayers();
            this.hotspots = {};
        } else if (Object.keys(this.hotspots).length > 0) {
            // Re-render if we have cached hotspots
            this.updateHotspots({ hotspots: Object.values(this.hotspots).map(h => h.data) });
        }
    }
    
    /**
     * Set minimum demand threshold
     * @param {number} threshold - Minimum predicted orders to display
     */
    setMinDemandThreshold(threshold) {
        this.minDemandThreshold = threshold;
        // Re-render with new threshold
        if (Object.keys(this.hotspots).length > 0) {
            const hotspotsData = {
                hotspots: Object.values(this.hotspots).map(h => h.data)
            };
            this.updateHotspots(hotspotsData);
        }
    }
    
    /**
     * Clear all hotspots
     */
    clear() {
        this.h3Layer.clearLayers();
        this.hotspots = {};
    }
    
    /**
     * Initialize socket listeners
     */
    initializeSocketListeners() {
        if (!this.socket) {
            console.warn("Socket not provided, cannot initialize listeners");
            return;
        }
        
        // Listen for ML hotspot updates
        this.socket.on('ml_hotspots_update', (data) => {
            console.log("Received ML hotspots update:", data);
            if (data.success && data.hotspots) {
                console.log(`Updating ${data.hotspots.length} hotspots at simulation time: ${data.simulation_time || 'unknown'}`);
                this.updateHotspots(data);
            } else if (data.error) {
                console.error("Error receiving ML hotspots:", data.error);
            } else {
                console.warn("ML hotspots update received but no hotspots data:", data);
            }
        });
        
        // Request initial hotspots after a short delay to ensure socket is ready
        setTimeout(() => {
            console.log("Requesting initial ML hotspots...");
            this.socket.emit('get_ml_hotspots');
        }, 2000);
        
        // Periodically request updates (every 30 seconds) - fallback mechanism
        // This ensures updates even if time-based updates fail
        setInterval(() => {
            if (this.enabled && this.h3LibraryReady) {
                console.log("Periodic ML hotspots update request (fallback)");
                this.socket.emit('get_ml_hotspots');
            }
        }, 30000);
        
        // Listen to simulation time updates for time-based hotspot updates
        this.socket.on('simulation_time_update', (data) => {
            this.handleSimulationTimeUpdate(data);
        });
    }
    
    /**
     * Handle simulation time update events
     * @param {Object} data - Simulation time update data
     */
    handleSimulationTimeUpdate(data) {
        if (!this.enabled || !data || !data.timestamp) {
            return;
        }
        
        try {
            const currentSimTime = new Date(data.timestamp);
            
            // Check if we should update hotspots based on simulation time
            if (this.lastSimulationTime === null) {
                // First update - request hotspots immediately
                console.log(`First simulation time update received: ${currentSimTime.toLocaleTimeString()}, requesting initial hotspots`);
                this.lastSimulationTime = currentSimTime;
                if (this.h3LibraryReady) {
                    this.socket.emit('get_ml_hotspots');
                } else {
                    console.warn("H3 library not ready yet, will request when ready");
                }
                return;
            }
            
            // Calculate time difference in minutes
            const timeDiffMinutes = (currentSimTime - this.lastSimulationTime) / (1000 * 60);
            
            // Debug: log time progression (but not too frequently)
            if (timeDiffMinutes > 0.1) {  // Only log if meaningful time has passed
                console.log(`Simulation time: ${currentSimTime.toLocaleTimeString()}, time since last update: ${timeDiffMinutes.toFixed(2)} minutes`);
            }
            
            // Update if enough simulation time has passed
            if (timeDiffMinutes >= this.updateIntervalMinutes) {
                console.log(`Simulation time advanced ${timeDiffMinutes.toFixed(1)} minutes (from ${this.lastSimulationTime.toLocaleTimeString()} to ${currentSimTime.toLocaleTimeString()}), updating hotspots`);
                this.lastSimulationTime = currentSimTime;
                
                if (this.h3LibraryReady) {
                    console.log(`Requesting updated hotspots for simulation time: ${currentSimTime.toLocaleTimeString()}`);
                    this.socket.emit('get_ml_hotspots');
                } else {
                    console.warn("H3 library not ready, will update when ready");
                }
            }
        } catch (error) {
            console.error("Error handling simulation time update:", error);
            console.error("Error details:", error.stack);
        }
    }
}

