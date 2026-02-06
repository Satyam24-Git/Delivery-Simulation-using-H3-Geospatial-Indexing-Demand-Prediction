// mapOptimizer.js - Performance optimization for maps with many markers
// We access L.markerClusterGroup directly instead of importing

// Flag to track if clustering is active
let clusteringEnabled = false;
let canvasLayerEnabled = false;
let viewportFilteringEnabled = false;
let simplifyPickupDropMarkers = false;

// Store original markers when clustering is enabled
const originalMarkers = {};
let clusterGroup = null;
let map = null;
let currentViewport = null;
let markerType = 'dom'; // 'dom', 'canvas', or 'simplified'
let lastRiderCount = 0;

// Performance thresholds - lowered even further for testing
const THRESHOLD_MEDIUM = 100;  // Start simplifying markers (was 50)
const THRESHOLD_HIGH = 300;   // Enable clustering (was 500)
const THRESHOLD_EXTREME = 600; // Force aggressive optimizations (was 800)

/**
 * Initialize the map optimizer
 * @param {Object} leafletMap - The Leaflet map instance
 */
export function initMapOptimizer(leafletMap) {
    map = leafletMap;
    
    // Create cluster instance but don't add to map yet
    clusterGroup = new L.MarkerClusterGroup({
        disableClusteringAtZoom: 16, // Don't cluster when zoomed in
        spiderfyOnMaxZoom: false,
        showCoverageOnHover: false,
        zoomToBoundsOnClick: true,
        maxClusterRadius: function(zoom) {
            // More aggressive clustering at lower zoom levels
            if (zoom < 13) return 80;
            if (zoom < 15) return 50;
            return 30;
        },
        iconCreateFunction: function(cluster) {
            const count = cluster.getChildCount();
            
            // Choose class based on count
            let className = 'marker-cluster-';
            if (count < 10) className += 'small';
            else if (count < 50) className += 'medium';
            else className += 'large';
            
            return L.divIcon({ 
                html: `<div><span>${count}</span></div>`, 
                className: `marker-cluster ${className}`,
                iconSize: L.point(40, 40) 
            });
        }
    });
    
    // Track viewport changes
    map.on('moveend', updateViewport);
    
    // Add CSS for marker clusters if not already present
    if (!document.getElementById('marker-cluster-css')) {
        const style = document.createElement('style');
        style.id = 'marker-cluster-css';
        style.innerHTML = `
            .marker-cluster {
                background-clip: padding-box;
                border-radius: 20px;
            }
            .marker-cluster div {
                width: 30px;
                height: 30px;
                margin-left: 5px;
                margin-top: 5px;
                text-align: center;
                border-radius: 15px;
                font: 12px "Helvetica Neue", Arial, Helvetica, sans-serif;
                display: flex;
                align-items: center;
                justify-content: center;
            }
            .marker-cluster span {
                color: white;
            }
            .marker-cluster-small {
                background-color: rgba(181, 226, 140, 0.6);
            }
            .marker-cluster-small div {
                background-color: rgba(110, 204, 57, 0.8);
            }
            .marker-cluster-medium {
                background-color: rgba(241, 211, 87, 0.6);
            }
            .marker-cluster-medium div {
                background-color: rgba(240, 194, 12, 0.8);
            }
            .marker-cluster-large {
                background-color: rgba(253, 156, 115, 0.6);
            }
            .marker-cluster-large div {
                background-color: rgba(241, 128, 23, 0.8);
            }
            .simplified-marker {
                width: 8px !important;
                height: 8px !important;
                border-radius: 50%;
                opacity: 0.9;
            }
            .simplified-marker.available {
                background-color: #4CAF50;
            }
            .simplified-marker.busy {
                background-color: #f7b500;
            }
            .simplified-marker.offline, .simplified-marker.waiting {
                background-color: #999;
            }
            /* Simplified location markers */
            .simplified-location {
                width: 6px !important;
                height: 6px !important;
                border-radius: 50%;
                opacity: 0.9;
            }
            .simplified-location.pickup {
                background-color: #4CAF50;
            }
            .simplified-location.dropoff {
                background-color: #2196F3;
            }
        `;
        document.head.appendChild(style);
    }
    
    // Initialize viewport
    updateViewport();
    
    console.log("Map optimizer initialized");
    return true;
}

/**
 * Update the current viewport bounds
 */
function updateViewport() {
    if (!map) return;
    currentViewport = map.getBounds();
}

/**
 * Check if a marker is within the current viewport
 * @param {Array} latlng - [lat, lng] position
 * @returns {Boolean} true if in viewport
 */
function isInViewport(latlng) {
    if (!currentViewport || !latlng) return true;
    return currentViewport.contains(L.latLng(latlng[0], latlng[1]));
}

/**
 * Update optimization strategy based on rider count
 * @param {Number} riderCount - Number of riders
 */
export function updateOptimizationStrategy(riderCount) {
    lastRiderCount = riderCount;
    
    console.log(`%c MAP OPTIMIZATION: ${riderCount} riders detected (thresholds: M=${THRESHOLD_MEDIUM}, H=${THRESHOLD_HIGH}, E=${THRESHOLD_EXTREME})`, 'background: #333; color: #fff; padding: 4px; font-weight: bold;');
    
    // Determine the appropriate strategy based on rider count
    if (riderCount > THRESHOLD_EXTREME) {
        // Extreme load - clustering + simplified markers + viewport filtering
        enableClustering(true);
        setMarkerType('simplified');
        enableViewportFiltering(true);
        // Simplify pickup/drop locations
        simplifyPickupDropMarkers = true;
        console.log(`%c EXTREME LOAD (${riderCount} riders): Full optimization active`, 'background: #ff5252; color: white; padding: 3px;');
    } 
    else if (riderCount > THRESHOLD_HIGH) {
        // High load - clustering + viewport filtering
        enableClustering(true);
        setMarkerType('dom');
        enableViewportFiltering(true);
        // Simplify pickup/drop locations
        simplifyPickupDropMarkers = true;
        console.log(`%c HIGH LOAD (${riderCount} riders): Clustering and filtering active`, 'background: #ff9800; color: white; padding: 3px;');
    }
    else if (riderCount > THRESHOLD_MEDIUM) {
        // Medium load - simplified markers
        enableClustering(false);
        setMarkerType('simplified');
        enableViewportFiltering(true);
        // Simplify pickup/drop locations
        simplifyPickupDropMarkers = true;
        console.log(`%c MEDIUM LOAD (${riderCount} riders): Using simplified markers`, 'background: #ffc107; color: black; padding: 3px;');
    }
    else {
        // Normal load - standard markers
        enableClustering(false);
        setMarkerType('dom');
        enableViewportFiltering(false);
        // Normal pickup/drop locations
        simplifyPickupDropMarkers = false;
        console.log(`%c NORMAL LOAD (${riderCount} riders): Standard rendering`, 'background: #4caf50; color: white; padding: 3px;');
    }
    
    // Dispatch event for pickup/dropoff marker handling
    document.dispatchEvent(new CustomEvent('optimizationChanged', { 
        detail: { 
            simplifyPickupDropMarkers,
            riderCount,
            threshold: THRESHOLD_MEDIUM
        } 
    }));
}

/**
 * Enable or disable marker clustering
 * @param {Boolean} enable - Whether to enable clustering
 */
function enableClustering(enable) {
    if (enable === clusteringEnabled) return;
    
    if (enable) {
        // Enable clustering
        if (!map || !clusterGroup) return;
        
        // Store original markers
        Object.keys(originalMarkers).forEach(id => {
            const marker = originalMarkers[id];
            if (marker) {
                map.removeLayer(marker);
                clusterGroup.addLayer(marker);
            }
        });
        
        map.addLayer(clusterGroup);
        clusteringEnabled = true;
        console.log("Clustering enabled");
    } else {
        // Disable clustering
        if (!map || !clusterGroup) return;
        
        map.removeLayer(clusterGroup);
        
        // Restore original markers if viewport filtering is not enabled
        if (!viewportFilteringEnabled) {
            Object.keys(originalMarkers).forEach(id => {
                const marker = originalMarkers[id];
                if (marker) {
                    map.addLayer(marker);
                }
            });
        } else {
            // If viewport filtering is on, only restore markers in viewport
            Object.keys(originalMarkers).forEach(id => {
                const marker = originalMarkers[id];
                if (marker && isInViewport([marker.getLatLng().lat, marker.getLatLng().lng])) {
                    map.addLayer(marker);
                }
            });
        }
        
        clusteringEnabled = false;
        console.log("Clustering disabled");
    }
}

/**
 * Enable or disable viewport filtering
 * @param {Boolean} enable - Whether to enable viewport filtering
 */
function enableViewportFiltering(enable) {
    if (enable === viewportFilteringEnabled) return;
    
    viewportFilteringEnabled = enable;
    
    if (enable) {
        console.log("Viewport filtering enabled");
    } else {
        console.log("Viewport filtering disabled");
    }
}

/**
 * Set the marker rendering type
 * @param {String} type - 'dom', 'canvas', or 'simplified'
 */
function setMarkerType(type) {
    if (type === markerType) return;
    markerType = type;
    console.log(`Marker type set to: ${type}`);
    
    // Recreate all markers with the new type
    refreshAllMarkers();
}

/**
 * Refresh all markers to apply new rendering type
 */
function refreshAllMarkers() {
    // This would need to be implemented by the RiderManager
    // We'll dispatch a custom event that can be listened for
    document.dispatchEvent(new CustomEvent('refreshMarkers', { 
        detail: { markerType } 
    }));
}

/**
 * Update a marker on the map
 * @param {String} id - Marker ID
 * @param {Array} latlng - [lat, lng] position
 * @param {Object} options - Marker options including icon, tooltip, etc.
 * @param {L.Marker} existingMarker - Existing marker instance if available
 * @returns {L.Marker} The marker instance
 */
export function updateMarker(id, latlng, options, existingMarker = null) {
    if (!map) return null;
    
    let marker = existingMarker;
    
    // Create new marker if it doesn't exist
    if (!marker) {
        // Create marker based on current type
        if (markerType === 'simplified') {
            const statusClass = options.status || 'available';
            const simplifiedIcon = L.divIcon({
                html: `<div class="simplified-marker ${statusClass}"></div>`,
                className: 'simplified-div-icon',
                iconSize: [8, 8],
                iconAnchor: [4, 4]
            });
            
            marker = L.marker(latlng, {
                icon: simplifiedIcon
            });
        } else {
            // Use the provided icon or create a default one
            marker = L.marker(latlng, {
                icon: options.icon || L.Icon.Default()
            });
        }
        
        // Add tooltip if provided
        if (options.tooltip) {
            marker.bindTooltip(options.tooltip);
        }
        
        // Store the new marker
        originalMarkers[id] = marker;
        
        // Add to correct layer based on current state
        if (clusteringEnabled) {
            clusterGroup.addLayer(marker);
        } else if (!viewportFilteringEnabled || isInViewport(latlng)) {
            map.addLayer(marker);
        }
    } else {
        // Update existing marker
        marker.setLatLng(latlng);
        
        // Update icon if marker type has changed
        if (markerType === 'simplified') {
            const statusClass = options.status || 'available';
            const simplifiedIcon = L.divIcon({
                html: `<div class="simplified-marker ${statusClass}"></div>`,
                className: 'simplified-div-icon',
                iconSize: [8, 8],
                iconAnchor: [4, 4]
            });
            marker.setIcon(simplifiedIcon);
        } else if (options.icon) {
            marker.setIcon(options.icon);
        }
        
        // Update tooltip
        if (options.tooltip) {
            marker.setTooltipContent(options.tooltip);
        }
        
        // Handle visibility based on viewport filtering
        if (viewportFilteringEnabled && !clusteringEnabled) {
            if (isInViewport(latlng)) {
                if (!map.hasLayer(marker)) {
                    map.addLayer(marker);
                }
            } else {
                if (map.hasLayer(marker)) {
                    map.removeLayer(marker);
                }
            }
        }
    }
    
    return marker;
}

/**
 * Remove a marker from the map
 * @param {String} id - Marker ID
 */
export function removeMarker(id) {
    const marker = originalMarkers[id];
    if (!marker) return;
    
    if (clusteringEnabled) {
        clusterGroup.removeLayer(marker);
    } else if (map.hasLayer(marker)) {
        map.removeLayer(marker);
    }
    
    delete originalMarkers[id];
}

/**
 * Get the current optimization status
 * @returns {Object} Current optimization status
 */
export function getOptimizationStatus() {
    return {
        riderCount: lastRiderCount,
        clusteringEnabled,
        viewportFilteringEnabled,
        markerType,
        simplifyPickupDropMarkers,
        thresholds: {
            medium: THRESHOLD_MEDIUM,
            high: THRESHOLD_HIGH,
            extreme: THRESHOLD_EXTREME
        }
    };
}

/**
 * Create a simplified pickup location marker
 * @param {Array} latlng - [lat, lng] position
 * @param {String} tooltipContent - Optional tooltip content
 * @returns {L.Marker} The marker instance
 */
export function createSimplifiedPickupMarker(latlng) {
    if (!map) return null;
    
    const simplifiedIcon = L.divIcon({
        html: `<div class="simplified-location pickup"></div>`,
        className: 'simplified-div-icon',
        iconSize: [6, 6],
        iconAnchor: [3, 3]
    });
    
    const marker = L.marker(latlng, {
        icon: simplifiedIcon
    });
    
    return marker;
}

/**
 * Create a simplified dropoff location marker
 * @param {Array} latlng - [lat, lng] position
 * @param {String} tooltipContent - Optional tooltip content
 * @returns {L.Marker} The marker instance
 */
export function createSimplifiedDropoffMarker(latlng) {
    if (!map) return null;
    
    const simplifiedIcon = L.divIcon({
        html: `<div class="simplified-location dropoff"></div>`,
        className: 'simplified-div-icon',
        iconSize: [6, 6],
        iconAnchor: [3, 3]
    });
    
    const marker = L.marker(latlng, {
        icon: simplifiedIcon
    });
    
    return marker;
}

/**
 * Should we use simplified pickup/dropoff markers?
 * @returns {Boolean} Whether to use simplified location markers
 */
export function shouldUseSimplifiedLocationMarkers() {
    return simplifyPickupDropMarkers;
} 