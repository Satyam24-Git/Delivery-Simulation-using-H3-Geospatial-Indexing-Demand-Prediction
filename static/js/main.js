import { initializeMap, darkStores } from './modules/mapConfig.js';
import { OrderManager } from './modules/orderManagement.js';
import { RiderManager } from './modules/riderManagement.js';
import { DarkStoreManager } from './modules/darkStoreManagement.js';
import { UIManager } from './modules/uiHandlers.js';
import { SocketManager } from './modules/socketHandlers.js';
import { ClockManager } from './modules/clockManager.js';
import { AdvancedMetricsDashboard } from './modules/advancedMetricsDashboard.js';
// Import the map optimizer
import { initMapOptimizer, updateOptimizationStrategy, getOptimizationStatus } from './modules/mapOptimizer.js';
// Import H3 hotspot visualization
import { H3HotspotVisualization } from './modules/h3HotspotVisualization.js';

// Wait for DOM to be fully loaded
document.addEventListener('DOMContentLoaded', () => {
    // Initialize map
    const map = initializeMap();
    
    // Try to initialize map optimizer with error handling
    let optimizerInitialized = false;
    try {
        optimizerInitialized = initMapOptimizer(map);
        console.log("Map optimizer initialization " + (optimizerInitialized ? "successful" : "failed"));
    } catch (error) {
        console.error("Failed to initialize map optimizer:", error);
        optimizerInitialized = false;
    }

    // Initialize socket connection with reconnection options
    const socket = io({
        reconnection: true,
        reconnectionAttempts: Infinity,
        reconnectionDelay: 1000,
        reconnectionDelayMax: 5000,
        timeout: 20000,
        pingTimeout: 60000,
        pingInterval: 25000,
        forceNew: false,
        transports: ['websocket', 'polling'],
        upgrade: true,
        autoConnect: true
    });

    // Initialize managers
    const orderManager = new OrderManager();
    const riderManager = new RiderManager();
    const darkStoreManager = new DarkStoreManager(socket);
    const uiManager = new UIManager(socket);
    const clockManager = new ClockManager();
    const advancedMetricsDashboard = new AdvancedMetricsDashboard(socket);
    
    // Initialize H3 hotspot visualization
    const h3HotspotViz = new H3HotspotVisualization(map, socket);
    h3HotspotViz.initializeSocketListeners();
    
    // Make h3HotspotViz globally accessible for button toggle
    window.h3HotspotViz = h3HotspotViz;

    // Make dashboard globally accessible for socket handlers - both names for compatibility
    window.networkMetricsDashboard = advancedMetricsDashboard; // Keep for legacy socket handlers
    window.advancedMetricsDashboard = advancedMetricsDashboard;

    // Initialize socket manager after all other objects are set up
    const socketManager = new SocketManager(socket, orderManager, riderManager, darkStoreManager, uiManager, clockManager);

    // Set map reference in managers
    socketManager.setMap(map);
    darkStoreManager.setMap(map);
    riderManager.setMap(map);
    
    // Connect riderManager to uiManager for accordion updates
    uiManager.setRiderManager(riderManager);
    
    // Ensure control buttons are in the correct initial state
    const startButton = document.getElementById('startButton');
    
    // Enable start button initially
    if (startButton) {
        startButton.disabled = false;
    }

    // Handle speed changes
    document.getElementById('speedSlider').addEventListener('input', (e) => {
        const speed = parseFloat(e.target.value);
        clockManager.setSpeed(speed);
        document.getElementById('speedValue').textContent = speed.toFixed(1) + 'x';
        socket.emit('set_speed', speed);
    });
    
    // Handle H3 hotspots toggle
    const toggleH3Btn = document.getElementById('toggleH3HotspotsBtn');
    if (toggleH3Btn) {
        let h3HotspotsVisible = true;
        toggleH3Btn.classList.add('active');
        
        toggleH3Btn.addEventListener('click', () => {
            h3HotspotsVisible = !h3HotspotsVisible;
            h3HotspotViz.setEnabled(h3HotspotsVisible);
            
            // Update button appearance
            if (h3HotspotsVisible) {
                toggleH3Btn.classList.add('active');
                console.log("H3 hotspots enabled");
            } else {
                toggleH3Btn.classList.remove('active');
                console.log("H3 hotspots disabled");
            }
        });
    }
    
    // Handle Excel export
    document.getElementById('exportExcelBtn').addEventListener('click', () => {
        const exportBtn = document.getElementById('exportExcelBtn');
        const originalText = exportBtn.innerHTML;
        
        // Disable button and show loading state
        exportBtn.disabled = true;
        exportBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i>';
        
        // Create a link element and trigger download
        const link = document.createElement('a');
        link.href = '/export-excel';
        link.target = '_blank';
        link.download = 'simulation_data.xlsx';
        
        // Add event listener to handle completion
        link.addEventListener('click', () => {
            // Reset button state after a short delay
            setTimeout(() => {
                exportBtn.disabled = false;
                exportBtn.innerHTML = originalText;
            }, 1500);
        });
        
        // Trigger download
        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);
        
        // Fallback reset in case the click event doesn't fire
        setTimeout(() => {
            exportBtn.disabled = false;
            exportBtn.innerHTML = originalText;
        }, 5000);
    });

    // Sync order history between managers
    socket.on('new_order', () => {
        riderManager.updateOrderHistory(orderManager.orderHistory);
    });

    socket.on('order_completed', () => {
        riderManager.updateOrderHistory(orderManager.orderHistory);
    });
    
    // Handle openOrderDetails event for showing order details from rider history
    document.addEventListener('openOrderDetails', (e) => {
        const orderId = e.detail.orderId;
        const keepRiderModalOpen = e.detail.keepRiderModalOpen === true;
        
        if (orderId && orderManager.orderHistory[orderId]) {
            const order = orderManager.orderHistory[orderId];
            orderManager.showOrderDetails(order, keepRiderModalOpen);
        }
    });

    // Initialize rider debug functionality
    riderManager.initDebug();

    // Reset order history view when clicking outside order sidebar
    document.addEventListener('click', (e) => {
        if (!e.target.closest('#orderHistorySidebar')) {
            riderManager.resetOrderHistoryView();
        }
    });
    
    // Update map optimization based on rider count
    const updateMapOptimization = () => {
        if (!optimizerInitialized) return;
        
        const riderCount = Object.keys(riderManager.riders).length;
        console.log(`Checking map optimization strategy for ${riderCount} riders`);
        updateOptimizationStrategy(riderCount);
    };
    
    // Listen for marker refresh events from map optimizer
    document.addEventListener('refreshMarkers', (e) => {
        if (!optimizerInitialized) return;
        
        if (typeof riderManager.refreshMarkers === 'function') {
            riderManager.refreshMarkers(e.detail.markerType);
        } else {
            console.warn("RiderManager.refreshMarkers is not defined");
        }
    });
    
    // Listen for rider count changes to immediately update optimization
    document.addEventListener('riderCountChanged', (e) => {
        if (!optimizerInitialized) return;
        console.log(`Rider count changed to ${e.detail.count}, updating optimization immediately`);
        updateMapOptimization();
    });
    
    // Initial optimization update
    setTimeout(updateMapOptimization, 1000);
    
    // Schedule periodic optimization updates more frequently
    setInterval(updateMapOptimization, 5000); // Check every 5 seconds instead of 10
    
    // Force optimization check on rider updates
    socket.on('rider_update', () => {
        setTimeout(updateMapOptimization, 500);
    });
    
    // Also trigger optimization check on multiple riders update
    socket.on('rider_locations', () => {
        setTimeout(updateMapOptimization, 500);
    });
    
    // Add rider count threshold indicator to the UI
    const addOptimizationIndicator = () => {
        if (!optimizerInitialized) return;
        
        const legendElem = document.querySelector('.map-legend');
        if (legendElem) {
            const optimizationStatus = document.createElement('div');
            optimizationStatus.id = 'optimization-status';
            optimizationStatus.style.marginTop = '10px';
            optimizationStatus.style.padding = '5px';
            optimizationStatus.style.fontSize = '10px';
            optimizationStatus.style.borderTop = '1px solid rgba(255,255,255,0.2)';
            optimizationStatus.textContent = 'Map optimization: Standard';
            legendElem.appendChild(optimizationStatus);
            
            // Update the indicator periodically
            setInterval(() => {
                if (!optimizerInitialized) {
                    optimizationStatus.textContent = 'Map optimization: Disabled';
                    optimizationStatus.style.color = '#999';
                    return;
                }
                
                const status = getOptimizationStatus();
                let text = 'Map optimization: ';
                
                if (status.riderCount > status.thresholds.extreme) {
                    text += 'Extreme (Clustering + Simplified)';
                    optimizationStatus.style.color = '#ff5252';
                } else if (status.riderCount > status.thresholds.high) {
                    text += 'High (Clustering)';
                    optimizationStatus.style.color = '#ff9800';
                } else if (status.riderCount > status.thresholds.medium) {
                    text += 'Medium (Simplified)';
                    optimizationStatus.style.color = '#ffc107';
                } else {
                    text += 'Standard';
                    optimizationStatus.style.color = '#4caf50';
                }
                
                // Add text about pickup/dropoff simplification
                if (status.simplifyPickupDropMarkers) {
                    text += ' + Simple Locations';
                }
                
                optimizationStatus.textContent = text;
            }, 5000);
        }
    };
    
    // Add the indicator after a slight delay to ensure DOM is ready
    setTimeout(addOptimizationIndicator, 2000);
}); 