import { createTimelineItem } from './utils.js';
import { shouldUseSimplifiedLocationMarkers, createSimplifiedPickupMarker, createSimplifiedDropoffMarker } from './mapOptimizer.js';

export class OrderManager {
    constructor() {
        this.orders = {};
        this.orderHistory = {};
        this.markers = {};
        this.useSimplifiedMarkers = false; // Track if we should use simplified markers
        this.virtualScroll = {
            itemHeight: 0, // Will be calculated after first item render
            visibleItems: 30, // Number of items visible at once
            buffer: 15, // Buffer items above and below
            startIndex: 0,
            containerHeight: 0,
            allOrders: [], // Array to keep track of all orders for virtual scrolling
            lastScrollTop: 0
        };
        
        this.initVirtualScroll();
        
        // Listen for optimization changes
        document.addEventListener('optimizationChanged', (e) => {
            const wasSimplified = this.useSimplifiedMarkers;
            this.useSimplifiedMarkers = e.detail.simplifyPickupDropMarkers;
            console.log(`OrderManager: Simplified markers ${this.useSimplifiedMarkers ? 'enabled' : 'disabled'}`);
            
            // Only refresh markers if the simplification state changed
            if (wasSimplified !== this.useSimplifiedMarkers) {
                this.refreshAllLocationMarkers();
            }
        });
    }

    /**
     * Refresh all existing pickup and dropoff markers
     * This is called when the optimization level changes
     */
    refreshAllLocationMarkers() {
        if (!this.orders) return;
        
        console.log(`Refreshing all location markers (simplified=${this.useSimplifiedMarkers})`);
        
        // Get the map from an existing marker
        let map = null;
        for (const orderId in this.orders) {
            const order = this.orders[orderId];
            if (order.pickup && order.pickup._map) {
                map = order.pickup._map;
                break;
            } else if (order.dropoff && order.dropoff._map) {
                map = order.dropoff._map;
                break;
            }
        }
        
        if (!map) {
            console.warn("Could not find map reference for refreshing markers");
            return;
        }
        
        // Count of markers updated
        let pickupUpdated = 0;
        let dropoffUpdated = 0;
        
        // Iterate through all orders
        for (const orderId in this.orders) {
            const order = this.orders[orderId];
            const orderData = this.orderHistory[orderId];
            
            if (!orderData) continue;
            
            // Check if this is a darkstore order - we don't update these
            const platform = orderData.platform?.toLowerCase() || '';
            const isDarkstoreOrder = ['zepto', 'blinkit', 'instamart'].includes(platform);
            
            // Only update pickup markers for non-darkstore orders
            if (!isDarkstoreOrder && order.pickup) {
                const latlng = order.pickup.getLatLng();
                
                // Remove existing marker
                map.removeLayer(order.pickup);
                
                // Create new marker with current style
                if (this.useSimplifiedMarkers) {
                    order.pickup = createSimplifiedPickupMarker([latlng.lat, latlng.lng]).addTo(map);
                } else {
                    // Recreate full-featured marker
                    const markerHtml = `
                        <div class="marker-container enhanced-marker">
                            <div class="marker-pulse"></div>
                            <div class="pickup-marker-enhanced">
                                <i class="fas fa-utensils"></i>
                            </div>
                            <div class="marker-label">${platform}</div>
                        </div>
                    `;
                    
                    const pickupIcon = L.divIcon({
                        html: markerHtml,
                        className: 'custom-div-icon',
                        iconSize: [24, 24],
                        iconAnchor: [12, 28]
                    });
                    
                    order.pickup = L.marker([latlng.lat, latlng.lng], {
                        icon: pickupIcon
                    }).addTo(map);
                }
                
                pickupUpdated++;
            }
            
            // Update dropoff markers for all orders
            if (order.dropoff) {
                const latlng = order.dropoff.getLatLng();
                
                // Remove existing marker
                map.removeLayer(order.dropoff);
                
                // Create new marker with current style
                if (this.useSimplifiedMarkers) {
                    order.dropoff = createSimplifiedDropoffMarker([latlng.lat, latlng.lng]).addTo(map);
                } else {
                    // Recreate full-featured marker
                    const markerHtml = `
                        <div class="marker-container enhanced-marker">
                            <div class="marker-pulse"></div>
                            <div class="dropoff-marker-enhanced">
                                <i class="fas fa-home"></i>
                            </div>
                            <div class="marker-label">Delivery</div>
                        </div>
                    `;
                    
                    const dropoffIcon = L.divIcon({
                        html: markerHtml,
                        className: 'custom-div-icon',
                        iconSize: [24, 24],
                        iconAnchor: [12, 28]
                    });
                    
                    order.dropoff = L.marker([latlng.lat, latlng.lng], {
                        icon: dropoffIcon
                    }).addTo(map);
                }
                
                dropoffUpdated++;
            }
        }
        
        console.log(`Refreshed ${pickupUpdated} pickup markers and ${dropoffUpdated} dropoff markers`);
    }

    initVirtualScroll() {
        const container = document.getElementById('orderHistoryContainer');
        if (!container) {
            console.info('Order history container not found during initVirtualScroll - will be initialized when available');
            return;
        }

        // Preserve the original grid layout
        container.style.cssText += `
            position: relative;
            contain: strict;
            min-height: 100%;
        `;

        // Create a spacer element to maintain scroll height
        this.spacerElement = document.createElement('div');
        this.spacerElement.style.cssText = `
            position: absolute;
            width: 1px;
            opacity: 0;
            pointer-events: none;
        `;
        container.appendChild(this.spacerElement);

        // Add scroll event listener
        container.addEventListener('scroll', this.handleScroll.bind(this));

        // Add resize observer to handle container size changes
        const resizeObserver = new ResizeObserver(entries => {
            for (const entry of entries) {
                this.virtualScroll.containerHeight = entry.contentRect.height;
                this.updateVisibleItems();
            }
        });
        resizeObserver.observe(container);
    }

    handleScroll(event) {
        const container = event.target;
        const scrollTop = container.scrollTop;
        
        // Avoid unnecessary updates
        if (Math.abs(scrollTop - this.virtualScroll.lastScrollTop) < (this.virtualScroll.itemHeight / 2)) {
            return;
        }
        
        this.virtualScroll.lastScrollTop = scrollTop;
        this.updateVisibleItems();
    }

    updateVisibleItems() {
        if (!this.virtualScroll.itemHeight) return;

        const container = document.getElementById('orderHistoryContainer');
        if (!container) {
            console.info('Order history container not available during updateVisibleItems');
            return;
        }

        const scrollTop = container.scrollTop;
        const containerHeight = this.virtualScroll.containerHeight;
        const itemHeight = this.virtualScroll.itemHeight;
        const itemsPerRow = 3; // Based on the grid layout
        const rowHeight = itemHeight;

        // Calculate visible range
        const startRow = Math.floor(scrollTop / rowHeight) - this.virtualScroll.buffer;
        const endRow = Math.ceil((scrollTop + containerHeight) / rowHeight) + this.virtualScroll.buffer;
        
        const startIndex = Math.max(0, startRow * itemsPerRow);
        const endIndex = Math.min(this.virtualScroll.allOrders.length, endRow * itemsPerRow);

        // Update visible items
        const fragment = document.createDocumentFragment();
        const existingPills = new Set();

        // Remove pills that are no longer visible
        container.querySelectorAll('.order-pill').forEach(pill => {
            const orderId = pill.dataset.orderId;
            const orderIndex = this.virtualScroll.allOrders.findIndex(o => o.id === orderId);
            
            if (orderIndex < startIndex || orderIndex >= endIndex) {
                pill.remove();
            } else {
                existingPills.add(orderId);
            }
        });

        // Add new visible pills
        for (let i = startIndex; i < endIndex; i++) {
            const order = this.virtualScroll.allOrders[i];
            if (!order) continue;
            
            if (!existingPills.has(order.id)) {
                const orderPill = this.createOrderPill(order);
                
                // Position the pill absolutely
                const row = Math.floor(i / itemsPerRow);
                const col = i % itemsPerRow;
                orderPill.style.position = 'absolute';
                orderPill.style.top = `${row * rowHeight}px`;
                
                // Simple fixed solution: use exact percentages to position pills
                // For 3 columns, we use ~31% width and position at 0%, 33%, and 66%
                const pillWidth = 31; // Slightly less than 33.33% to account for gap
                const positions = [0, 33, 66]; // Left positions for each column
                
                orderPill.style.left = `${positions[col]}%`;
                orderPill.style.width = `${pillWidth}%`;
                
                // Set a fixed height to ensure consistent small size
                orderPill.style.height = '110px';
                
                fragment.appendChild(orderPill);

                // Calculate item height if not yet set
                if (!this.virtualScroll.itemHeight && orderPill.offsetHeight) {
                    // Use a fixed height value instead of dynamic calculation
                    this.virtualScroll.itemHeight = 110; // Set to match the CSS max-height
                    this.updateSpacerHeight();
                }
            }
        }

        container.appendChild(fragment);
    }

    updateSpacerHeight() {
        if (!this.virtualScroll.itemHeight || !this.spacerElement) return;
        
        const totalRows = Math.ceil(this.virtualScroll.allOrders.length / 3);
        const totalHeight = totalRows * this.virtualScroll.itemHeight;
        this.spacerElement.style.height = `${totalHeight}px`;
    }

    createOrderPill(order) {
        const orderPill = document.createElement('div');
        orderPill.className = `order-pill ${order.status || 'pending'}`;
        orderPill.dataset.orderId = order.id;
    
        orderPill.innerHTML = `
            <div class="order-header">
                <div class="order-id-container">
                    <div class="order-id">#${order.id}</div>
                    <div class="platform-pill ${(order.platform || 'unknown').toLowerCase()}">${order.platform || 'Unknown'}</div>
                </div>
                <div class="order-status ${order.status || 'pending'}">${(order.status || 'Pending').charAt(0).toUpperCase() + (order.status || 'pending').slice(1)}</div>
            </div>
        `;
    
        orderPill.addEventListener('click', () => {
            this.showOrderDetails(order);
        });
    
        return orderPill;
    }

    showOrderDetails(order, keepRiderModalOpen = false) {
        const modal = document.getElementById('orderDetailsModal');
        if (!modal) {
            console.error('Modal element not found');
            return;
        }
        
        // Always use order history data if available, as it contains the most up-to-date information
        const orderData = this.orderHistory[order.id];
        if (!orderData) {
            console.error('Order not found in history:', order.id);
            return;
        }
        
        // Clear existing modal content
        const modalContent = modal.querySelector('.order-details');
        modalContent.innerHTML = '';
        
        // Format values
        const firstMileDistance = orderData.first_mile_distance || 0;
        const lastMileDistance = orderData.last_mile_distance || 0;
        const totalDistance = orderData.total_distance || (firstMileDistance + lastMileDistance);
        const earnings = orderData.earnings || (totalDistance * 15);
        
        const qcPlatforms = ['zepto', 'blinkit', 'instamart'];
        const isQCOrder = qcPlatforms.includes(orderData.platform?.toLowerCase());
        
        // Prepare creation time
        let formattedCreationTime = '';
        if (orderData.timestamp) {
            const date = new Date(orderData.timestamp);
            formattedCreationTime = `${date.toLocaleDateString()}, ${date.toLocaleTimeString()}`;
        }
        
        // Create header with close button
        const headerHTML = `
            <div class="order-details-header">
                <div class="header-controls">
                    <button class="order-details-back">
                        <svg width="15" height="15" viewBox="0 0 15 15" fill="none" xmlns="http://www.w3.org/2000/svg">
                            <path d="M8.84182 3.13514C9.04327 3.32401 9.05348 3.64042 8.86462 3.84188L5.43521 7.49991L8.86462 11.1579C9.05348 11.3594 9.04327 11.6758 8.86462 11.8647C8.64036 12.0535 8.32394 12.0433 8.13508 11.8419L4.38508 7.84188C4.20477 7.64955 4.20477 7.35027 4.38508 7.15794L8.13508 3.15794C8.32394 2.95648 8.64036 2.94628 8.84182 3.13514Z" fill="currentColor" fill-rule="evenodd" clip-rule="evenodd"></path>
                        </svg>
                        Back
                    </button>
                </div>
                <h3>Order #${orderData.id}</h3>
                <button class="order-details-close">
                    <svg width="15" height="15" viewBox="0 0 15 15" fill="none" xmlns="http://www.w3.org/2000/svg">
                        <path d="M11.7816 4.03157C12.0062 3.80702 12.0062 3.44295 11.7816 3.2184C11.5571 2.99385 11.193 2.99385 10.9685 3.2184L7.50005 6.68682L4.03164 3.2184C3.80708 2.99385 3.44301 2.99385 3.21846 3.2184C2.99391 3.44295 2.99391 3.80702 3.21846 4.03157L6.68688 7.49999L3.21846 10.9684C2.99391 11.193 2.99391 11.557 3.21846 11.7816C3.44301 12.0061 3.80708 12.0061 4.03164 11.7816L7.50005 8.31316L10.9685 11.7816C11.193 12.0061 11.5571 12.0061 11.7816 11.7816C12.0062 11.557 12.0062 11.193 11.7816 10.9684L8.31322 7.49999L11.7816 4.03157Z" fill="currentColor" fill-rule="evenodd" clip-rule="evenodd"></path>
                    </svg>
                </button>
            </div>
        `;
        
        // Create simplified vertical layout for order details
        const orderDetailsHTML = `
            <div class="order-details-content">
                <div class="order-detail-row">
                    <div class="detail-label">Platform</div>
                    <div class="detail-value">
                        <span class="platform-pill ${(orderData.platform || 'unknown').toLowerCase()}">${orderData.platform || 'Unknown'}</span>
                    </div>
                </div>
                
                <div class="order-detail-row">
                    <div class="detail-label">Rider</div>
                    <div class="detail-value">
                        Rider ${orderData.assigned_to || 'Unassigned'}
                        ${orderData.status ? `<span class="status-badge ${orderData.status}">${orderData.status.charAt(0).toUpperCase() + orderData.status.slice(1)}</span>` : ''}
                    </div>
                </div>
                
                <div class="order-detail-row">
                    <div class="detail-label">First Mile Distance</div>
                    <div class="detail-value">${firstMileDistance.toFixed(2)} km</div>
                </div>
                
                <div class="order-detail-row">
                    <div class="detail-label">Last Mile Distance</div>
                    <div class="detail-value">${lastMileDistance.toFixed(2)} km</div>
                </div>
                
                <div class="order-detail-row">
                    <div class="detail-label">Total Distance</div>
                    <div class="detail-value">${totalDistance.toFixed(2)} km</div>
                </div>
                
                <div class="order-detail-row">
                    <div class="detail-label">Earnings</div>
                    <div class="detail-value">₹${earnings.toFixed(2)}</div>
                </div>
                
                <div class="order-detail-row">
                    <div class="detail-label">Created</div>
                    <div class="detail-value">${formattedCreationTime}</div>
                </div>
                
                <div class="order-detail-row">
                    <div class="detail-label">QC Mode</div>
                    <div class="detail-value">
                        <span class="qc-badge ${isQCOrder ? 'yes' : 'no'}">${isQCOrder ? 'Yes' : 'No'}</span>
                    </div>
                </div>
            </div>
        `;
        
        // Create timeline
        const timelineHTML = this.generateVerticalTimelineHTML(orderData);
        
        // Combine all HTML sections
        modalContent.innerHTML = headerHTML + orderDetailsHTML + timelineHTML;
        
        // Store the current state of modal-open before we show this modal
        const wasModalOpen = document.body.classList.contains('modal-open');
        
        // Show modal
        modal.classList.add('active');
        
        // Add modal-open class to body for blur effect if not already applied
        document.body.classList.add('modal-open');
        
        // Set up close handlers with the keepRiderModalOpen flag and wasModalOpen state
        this.setupModalCloseHandlers(modal, keepRiderModalOpen, wasModalOpen);
    }

    formatTimeOnly(timestamp) {
        if (!timestamp) return 'N/A';
        
        try {
            const date = new Date(timestamp);
            if (isNaN(date.getTime())) return 'N/A';
            
            let hours = date.getHours();
            const minutes = date.getMinutes();
            const seconds = date.getSeconds();
            
            // Format as HH:MM:SS AM/PM
            const ampm = hours >= 12 ? 'PM' : 'AM';
            hours = hours % 12;
            hours = hours ? hours : 12; // the hour '0' should be '12'
            
            const formattedMinutes = minutes < 10 ? '0' + minutes : minutes;
            const formattedSeconds = seconds < 10 ? '0' + seconds : seconds;
            
            return `${hours}:${formattedMinutes}:${formattedSeconds} ${ampm}`;
        } catch (error) {
            console.error('Error formatting time:', error);
            return 'N/A';
        }
    }

    generateVerticalTimelineHTML(orderData) {
        // Set up timeline events in expected order
        const timelineEvents = [
            { label: 'Order Created', timestamp: orderData.timestamp || orderData.creation_time },
            { label: 'Assigned to Rider', timestamp: orderData.assigned_at },
            { label: 'Moving to Pickup', timestamp: orderData.moving_to_pickup_at },
            { label: 'Arrived at Pickup', timestamp: orderData.arrived_at_pickup_at },
            { label: 'Picked Up', timestamp: orderData.picked_at || orderData.pickup_time },
            { label: 'Moving to Dropoff', timestamp: orderData.moving_to_dropoff_at },
            { label: 'Arrived at Dropoff', timestamp: orderData.arrived_at_dropoff_at },
            { label: 'Delivered', timestamp: orderData.delivered_at || orderData.delivery_time },
            { label: 'Completed', timestamp: orderData.completion_time }
        ];
        
        // Start timeline HTML
        let timelineHTML = '<div class="order-timeline-vertical">';
        
        // Add each timeline event if it has a timestamp
        for (const event of timelineEvents) {
            if (event.timestamp) {
                const formattedTime = this.formatTimeOnly(event.timestamp);
                
                timelineHTML += `
                    <div class="timeline-event">
                        <div class="timeline-label">${event.label}</div>
                        <div class="timeline-time">${formattedTime}</div>
                    </div>
                `;
            }
        }
        
        // Close timeline container
        timelineHTML += '</div>';
        
        return timelineHTML;
    }

    generateOrderTimelineHTML(orderData) {
        // Set up timeline events in expected order - use a simpler set for the marker popup
        const timelineEvents = [
            { label: 'Created', timestamp: orderData.timestamp || orderData.creation_time },
            { label: 'Assigned', timestamp: orderData.assigned_at },
            { label: 'Pickup', timestamp: orderData.picked_at || orderData.pickup_time },
            { label: 'Delivered', timestamp: orderData.delivered_at || orderData.delivery_time }
        ];
        
        // Start timeline HTML with a horizontal layout
        let timelineHTML = '<div class="order-timeline-horizontal">';
        
        // Add each timeline event if it has a timestamp
        timelineEvents.forEach((event, index) => {
            if (event.timestamp) {
                const formattedTime = this.formatTimeOnly(event.timestamp);
                
                timelineHTML += `
                    <div class="timeline-event-horizontal">
                        <div class="timeline-point"></div>
                        <div class="timeline-content">
                            <div class="timeline-label-small">${event.label}</div>
                            <div class="timeline-time-small">${formattedTime}</div>
                        </div>
                    </div>
                `;
                
                // Add connector line except after the last item
                if (index < timelineEvents.filter(e => e.timestamp).length - 1) {
                    timelineHTML += '<div class="timeline-connector"></div>';
                }
            }
        });
        
        // Close timeline container
        timelineHTML += '</div>';
        
        return timelineHTML;
    }

    setupModalCloseHandlers(modal, keepRiderModalOpen = false, wasModalOpen = false) {
        const closeButton = modal.querySelector('.order-details-close');
        const backButton = modal.querySelector('.order-details-back');
        const overlay = modal.querySelector('.modal-overlay');

        const closeModal = (e) => {
            // Prevent event from bubbling to other modals
            if (e) e.stopPropagation();
            
            modal.classList.remove('active');
            
            // Only remove modal-open if we don't need to keep the rider modal open
            // and if the modal wasn't open before showing this one
            if (!keepRiderModalOpen && !wasModalOpen) {
                document.body.classList.remove('modal-open');
            }
        };
        
        const goBack = (e) => {
            // Prevent event from bubbling to other modals
            if (e) e.stopPropagation();
            
            // Simply close the modal when back is clicked
            modal.classList.remove('active');
            
            // Only remove modal-open if we don't need to keep the rider modal open
            // and if the modal wasn't open before showing this one
            if (!keepRiderModalOpen && !wasModalOpen) {
                document.body.classList.remove('modal-open');
            }
        };

        closeButton.addEventListener('click', closeModal);
        if (backButton) {
            backButton.addEventListener('click', goBack);
        }
        overlay.addEventListener('click', closeModal);
        
        // Add escape key handler that will close this modal only
        const escapeHandler = (e) => {
            if (e.key === 'Escape') {
                closeModal();
                document.removeEventListener('keydown', escapeHandler);
            }
        };
        document.addEventListener('keydown', escapeHandler);
    }

    handleNewOrder(data, map) {
        const order = data.order;
        const orderId = data.order_id;
        
        // Normalize platform name consistently
        let platform = order.platform?.toLowerCase() || '';
        if (platform.includes('zepto')) platform = 'zepto';
        if (platform.includes('blinkit')) platform = 'blinkit';
        if (platform === 'swiggyinstamart' || platform.includes('instamart')) platform = 'instamart';
        
        // Initialize order history first, before handling markers
        this.orderHistory[orderId] = {
            ...order,
            platform: platform, // Store normalized platform
            id: orderId,  // Ensure ID is set
            status: 'pending',
            timestamp: order.timestamp || Date.now(),
            assigned_to: order.assigned_to || null,
            first_mile_distance: order.first_mile_distance || 0,
            last_mile_distance: order.last_mile_distance || 0,
            total_distance: order.total_distance || 0,
            earnings: order.earnings || 0
        };

        // Add to virtual scroll array and update
        this.virtualScroll.allOrders.unshift(this.orderHistory[orderId]);
        this.updateSpacerHeight();
        this.updateVisibleItems();

        // Check if this is a darkstore order
        const qcPlatforms = ['zepto', 'blinkit', 'instamart'];
        const isDarkstoreOrder = qcPlatforms.includes(platform);
        
        // Debug log for new QC orders
        if (isDarkstoreOrder) {
            console.log(`New QC order ${orderId}:`, {
                platform: platform,
                originalPlatform: order.platform
            });
        }
        
        if (isDarkstoreOrder) {
            // Create or get darkstore marker
            const color = {
                'zepto': '#9C27B0',  // Purple
                'blinkit': '#FFEB3B',  // Yellow
                'instamart': '#FF9800'  // Orange
            }[platform];
            
            const darkstoreId = `${platform}-${order.pickup_lat}-${order.pickup_lng}`.replace(/\./g, '_');
            
            if (!this.markers[darkstoreId]) {
                const platformClass = platform;
                
                // Create enhanced darkstore marker
                const markerHtml = `
                    <div class="marker-container enhanced-marker">
                        <div class="darkstore-marker-enhanced ${platformClass}">
                            <div class="darkstore-icon-enhanced">
                                <i class="fas fa-warehouse" style="color: ${color}"></i>
                            </div>
                            <div class="darkstore-rider-count-enhanced">0</div>
                        </div>
                        <div class="marker-label">${platform}</div>
                    </div>
                `;
                
                const darkstoreMarker = L.marker([order.pickup_lat, order.pickup_lng], {
                    icon: L.divIcon({
                        className: 'custom-div-icon',
                        html: markerHtml,
                        iconSize: [24, 24],
                        iconAnchor: [12, 28]
                    })
                }).addTo(map);
                
                // Create enhanced tooltip
                const tooltipContent = `
                    <div class="enhanced-tooltip">
                        <h3>${platform} Darkstore</h3>
                        <div class="info-row">
                            <span class="info-label">Location:</span>
                            <span class="info-value">${order.pickup_name || 'Unknown'}</span>
                        </div>
                        <div class="info-row">
                            <span class="info-label">Pending Orders:</span>
                            <span class="info-value">0</span>
                        </div>
                        <div class="info-row">
                            <span class="info-label">Active Riders:</span>
                            <span class="info-value">0</span>
                        </div>
                    </div>
                `;
                
                darkstoreMarker.bindTooltip(tooltipContent, {
                    permanent: false,
                    direction: 'top',
                    className: 'darkstore-tooltip',
                    offset: [0, -30]
                });
                
                this.markers[darkstoreId] = darkstoreMarker;
            }
            
            // Store the darkstore marker reference for this order
            this.orders[orderId] = {
                pickup: this.markers[darkstoreId]
            };
        } else {
            // Create enhanced restaurant pickup marker
            let pickupMarker;
            
            if (this.useSimplifiedMarkers || shouldUseSimplifiedLocationMarkers()) {
                // Use simplified marker
                pickupMarker = createSimplifiedPickupMarker([order.pickup_lat, order.pickup_lng]).addTo(map);
            } else {
                // Create enhanced restaurant pickup marker
                const markerHtml = `
                    <div class="marker-container enhanced-marker">
                        <div class="marker-pulse"></div>
                        <div class="pickup-marker-enhanced">
                            <i class="fas fa-utensils"></i>
                        </div>
                        <div class="marker-label">${platform}</div>
                    </div>
                `;
                
                const pickupIcon = L.divIcon({
                    html: markerHtml,
                    className: 'custom-div-icon',
                    iconSize: [24, 24],
                    iconAnchor: [12, 28]
                });
                
                pickupMarker = L.marker([order.pickup_lat, order.pickup_lng], {
                    icon: pickupIcon
                }).addTo(map);
            }
            
            // Enhanced popup content
            const popupContent = `
                <div class="enhanced-popup-content">
                    <h3>Pickup Point</h3>
                    <div class="popup-info-grid">
                        <div class="popup-info-item">
                            <span class="popup-label">Order ID</span>
                            <span class="popup-value">${orderId}</span>
                        </div>
                        <div class="popup-info-item">
                            <span class="popup-label">Platform</span>
                            <span class="popup-value">${platform}</span>
                        </div>
                        <div class="popup-info-item">
                            <span class="popup-label">Restaurant</span>
                            <span class="popup-value">${order.pickup_name || 'Unknown'}</span>
                        </div>
                        <div class="popup-info-item">
                            <span class="popup-label">Status</span>
                            <span class="popup-value">${order.status || 'Pending'}</span>
                        </div>
                    </div>
                    <div class="marker-timeline">
                        ${this.generateOrderTimelineHTML({...order, id: orderId})}
                    </div>
                </div>
            `;
            
            const popup = L.popup({
                className: 'enhanced-popup',
                maxWidth: 300
            }).setContent(popupContent);
            
            pickupMarker.bindPopup(popup);
            
            this.orders[orderId] = {
                pickup: pickupMarker
            };
        }
        
        // Create enhanced dropoff marker
        let dropoffMarker;
        
        if (this.useSimplifiedMarkers || shouldUseSimplifiedLocationMarkers()) {
            // Use simplified marker
            dropoffMarker = createSimplifiedDropoffMarker([order.dropoff_lat, order.dropoff_lng]).addTo(map);
        } else {
            // Create enhanced dropoff marker
            const markerHtml = `
                <div class="marker-container enhanced-marker">
                    <div class="marker-pulse"></div>
                    <div class="dropoff-marker-enhanced">
                        <i class="fas fa-home"></i>
                    </div>
                    <div class="marker-label">Delivery</div>
                </div>
            `;
            
            const dropoffIcon = L.divIcon({
                html: markerHtml,
                className: 'custom-div-icon',
                iconSize: [24, 24],
                iconAnchor: [12, 28]
            });
            
            dropoffMarker = L.marker([order.dropoff_lat, order.dropoff_lng], {
                icon: dropoffIcon
            }).addTo(map);
        }
        
        // Enhanced popup content
        const dropoffPopupContent = `
            <div class="enhanced-popup-content">
                <h3>Dropoff Point</h3>
                <div class="popup-info-grid">
                    <div class="popup-info-item">
                        <span class="popup-label">Order ID</span>
                        <span class="popup-value">${orderId}</span>
                    </div>
                    <div class="popup-info-item">
                        <span class="popup-label">Platform</span>
                        <span class="popup-value">${platform}</span>
                    </div>
                    <div class="popup-info-item">
                        <span class="popup-label">Customer</span>
                        <span class="popup-value">${order.customer_name || 'Anonymous'}</span>
                    </div>
                    <div class="popup-info-item">
                        <span class="popup-label">ETA</span>
                        <span class="popup-value">${order.eta || 'Calculating...'}</span>
                    </div>
                </div>
                <div class="marker-timeline">
                    ${this.generateOrderTimelineHTML({...order, id: orderId})}
                </div>
            </div>
        `;
        
        const dropoffPopup = L.popup({
            className: 'enhanced-popup',
            maxWidth: 300
        }).setContent(dropoffPopupContent);
        
        dropoffMarker.bindPopup(dropoffPopup);
        
        this.orders[orderId].dropoff = dropoffMarker;
        
        // Restore DOM manipulation but use prepend instead of append to show latest orders first
        const container = document.getElementById('orderHistoryContainer');
        if (container) {
            const orderPill = this.createOrderPill({...order, id: orderId});
            container.prepend(orderPill); // Use prepend instead of appendChild to keep latest orders at the top
        } else {
            console.info('Order history container not found in the DOM yet. Order', orderId, 'will be added to history object but not displayed until container is available.');
        }
    }

    handleRiderUpdate(data) {
        const riderId = data.rider_id;
        const orderId = data.current_order || data.orderId;  // Handle both current_order and orderId fields
        const phase = data.phase;
        const assignedAt = data.assigned_at;
        const timestamp = data.timestamp;

        // Only process updates that have an order ID
        if (orderId && this.orderHistory[orderId]) {
            const orderData = this.orderHistory[orderId];

            // Update status based on phase
            if (phase === 'assigned' || phase === 'picking_up' || phase === 'moving_to_pickup') {
                orderData.assigned_to = riderId;
                orderData.status = 'assigned';
            } else if (phase === 'moving_to_dropoff' || phase === 'dropping_off') {
                orderData.assigned_to = riderId;
                orderData.status = 'delivering';
            } else if (phase === 'completed') {
                orderData.status = 'completed';
            } else if (phase === 'available' && orderData.assigned_to === riderId) {
                // If the rider becomes available and was assigned to this order, don't clear the assignment
                // as they might just be transitioning between phases
            }

            // Store all the phase timestamps and update phase
            const phaseTimestamps = {
                ...orderData,
                status: orderData.status,
                phase: phase,
                assigned_to: orderData.assigned_to,  // Keep the rider assignment
                assigned_at: assignedAt || orderData.assigned_at || new Date().toISOString()
            };

            // Use a consistent approach for all order types
            // Use the timestamps provided by the backend
            if (timestamp) {
                switch (phase) {
                    case 'assigned':
                        phaseTimestamps.assigned_at = assignedAt || timestamp;
                        break;
                    case 'moving_to_pickup':
                        phaseTimestamps.moving_to_pickup_at = timestamp;
                        break;
                    case 'picking_up':
                        phaseTimestamps.arrived_at_pickup_at = timestamp;
                        break;
                    case 'moving_to_dropoff':
                        phaseTimestamps.moving_to_dropoff_at = timestamp;
                        // For backward compatibility
                        if (!phaseTimestamps.picked_at) {
                            phaseTimestamps.picked_at = timestamp;
                        }
                        break;
                    case 'dropping_off':
                        phaseTimestamps.arrived_at_dropoff_at = timestamp;
                        break;
                    case 'completed':
                        // Completion will be handled by handleOrderCompleted
                        break;
                }
            }

            // Update order history
            this.orderHistory[orderId] = phaseTimestamps;

            // Update the order pill in the UI
            const orderPill = document.querySelector(`.order-pill[data-order-id="${orderId}"]`);
            if (orderPill) {
                orderPill.className = `order-pill ${orderData.status}`;
                const statusElement = orderPill.querySelector('.order-status');
                statusElement.className = `order-status ${orderData.status}`;
                statusElement.textContent = orderData.status.charAt(0).toUpperCase() + orderData.status.slice(1);
            }

            // Update the modal if it's open and showing this order
            const modal = document.getElementById('orderDetailsModal');
            if (modal && modal.classList.contains('active')) {
                const modalOrderId = modal.querySelector('.order-details-header h3')?.textContent?.trim().replace('Order #', '');
                if (modalOrderId === orderId) {
                    this.showOrderDetails(phaseTimestamps);
                }
            }

            // Notify RiderManager of the updated order history
            if (window.riderManager) {
                window.riderManager.updateOrderHistory(this.orderHistory);
            }
        }
    }

    handleOrderCompleted(data) {
        if (!data || !data.order_id) {
            console.error('Invalid order completion data:', data);
            return;
        }
        
        const orderId = data.order_id;
        
        if (this.orderHistory[orderId]) {
            const currentOrder = this.orderHistory[orderId];
            let platform = (currentOrder.platform || '').toLowerCase();
            
            // Normalize platform names consistently
            if (platform.includes('zepto')) platform = 'zepto';
            if (platform.includes('blinkit')) platform = 'blinkit';
            if (platform === 'swiggyinstamart' || platform.includes('instamart')) platform = 'instamart';
            
            const isQCOrder = ['zepto', 'blinkit', 'instamart'].includes(platform);
            
            // Create a completed order object with updated fields
            const completedOrder = {
                ...currentOrder,
                platform: platform, // Store normalized platform name
                status: 'completed',
                completion_time: data.completion_time,  // Use backend's completion time
                first_mile_distance: data.first_mile_distance || currentOrder.first_mile_distance || 0,
                last_mile_distance: data.last_mile_distance || currentOrder.last_mile_distance || 0,
                total_distance: data.total_distance || currentOrder.total_distance || 0,
                earnings: data.earnings !== undefined ? data.earnings : (currentOrder.earnings || 0)
            };
            
            // Process all timestamps from the order_completed event
            // Use the timestamps provided by the backend if available
            const timestampKeys = [
                'timestamp', 'creation_time', 'assigned_at',
                'moving_to_pickup_at', 'arrived_at_pickup_at',
                'pickup_time', 'picked_at',
                'moving_to_dropoff_at', 'arrived_at_dropoff_at',
                'delivery_time', 'delivered_at'
            ];
            
            // Log timestamps received in the completion event
            const receivedTimestamps = {};
            for (const key of timestampKeys) {
                if (data[key]) {
                    receivedTimestamps[key] = data[key];
                }
            }
            
            // Apply any timestamps from the event data
            for (const key of timestampKeys) {
                if (data[key]) {
                    completedOrder[key] = data[key];
                }
            }
            
            // Check if we're missing critical timestamps and log it
            const missingTimestamps = [];
            for (const key of ['moving_to_pickup_at', 'arrived_at_pickup_at', 'moving_to_dropoff_at', 'arrived_at_dropoff_at']) {
                if (!completedOrder[key]) {
                    missingTimestamps.push(key);
                }
            }
            
            if (missingTimestamps.length > 0) {
                // Only use estimates as a last resort for completed orders with missing timestamps
                this.fillMissingTimestamps(completedOrder);
            }

            this.orderHistory[orderId] = completedOrder;
            
            // Debug log for QC orders to check platform normalization
            if (isQCOrder) {
                console.log(`Completed QC order ${orderId}:`, {
                    platform: completedOrder.platform,
                    originalPlatform: currentOrder.platform
                });
            }

            // Update the order pill in the UI
            const orderPill = document.querySelector(`.order-pill[data-order-id="${orderId}"]`);
            if (orderPill) {
                orderPill.className = `order-pill completed`;
                const statusElement = orderPill.querySelector('.order-status');
                statusElement.className = 'order-status completed';
                statusElement.textContent = 'Completed';
            }
            
            // Remove pickup and drop markers for completed order, but preserve darkstore markers
            if (this.orders[orderId]) {
                const order = this.orders[orderId];

                const isDarkstorePickup = isQCOrder && order.pickup;
                
                // Only remove pickup marker if it's not a darkstore
                if (!isDarkstorePickup && order.pickup && typeof order.pickup.remove === 'function') {
                    try {
                        order.pickup.remove();
                    } catch (e) {
                        console.error('Error removing pickup marker:', e);
                    }
                    order.pickup = null;
                }
                
                // Always remove dropoff marker
                if (order.dropoff && typeof order.dropoff.remove === 'function') {
                    try {
                        order.dropoff.remove();
                    } catch (e) {
                        console.error('Error removing dropoff marker:', e);
                    }
                    order.dropoff = null;
                }

                // If this is not a darkstore order, we can remove the entire order entry
                if (!isDarkstorePickup) {
                    delete this.orders[orderId];
                }
            }
        }
    }

    // Add a new method to estimate missing timestamps for better UI display
    fillMissingTimestamps(order) {
        // Only for completed orders
        if (order.status !== 'completed') {
            return;
        }
        
        
        // Check if we have all required timestamps already
        const requiredKeys = [
            'assigned_at',
            'moving_to_pickup_at',
            'arrived_at_pickup_at',
            'pickup_time',
            'moving_to_dropoff_at',
            'arrived_at_dropoff_at',
            'delivery_time',
            'completion_time'
        ];
        
        // Count how many timestamps are missing
        const missingKeys = requiredKeys.filter(key => !order[key]);
        if (missingKeys.length === 0) {
            return;
        }

        
        // Track if we've added any estimated timestamps
        let hasAddedEstimates = false;
        
        // Define the timestamp sequence in expected order
        const timestampSequence = [
            'timestamp', 'creation_time',
            'assigned_at',
            'moving_to_pickup_at',
            'arrived_at_pickup_at',
            'picked_at', 'pickup_time',
            'moving_to_dropoff_at',
            'arrived_at_dropoff_at',
            'delivered_at', 'delivery_time',
            'completion_time'
        ];
        
        // First, ensure aliases are set
        if (order.timestamp && !order.creation_time) {
            order.creation_time = order.timestamp;
        } else if (order.creation_time && !order.timestamp) {
            order.timestamp = order.creation_time;
        }
        
        if (order.pickup_time && !order.picked_at) {
            order.picked_at = order.pickup_time;
        } else if (order.picked_at && !order.pickup_time) {
            order.pickup_time = order.picked_at;
        }
        
        if (order.delivery_time && !order.delivered_at) {
            order.delivered_at = order.delivery_time;
        } else if (order.delivered_at && !order.delivery_time) {
            order.delivery_time = order.delivered_at;
        }
        
        // Find the earliest and latest valid timestamps
        let earliestTimestamp = null;
        let latestTimestamp = null;
        
        for (const key of timestampSequence) {
            if (order[key]) {
                const timestamp = new Date(order[key]);
                if (!isNaN(timestamp)) {
                    if (!earliestTimestamp || timestamp < earliestTimestamp.time) {
                        earliestTimestamp = { key, time: timestamp };
                    }
                    if (!latestTimestamp || timestamp > latestTimestamp.time) {
                        latestTimestamp = { key, time: timestamp };
                    }
                }
            }
        }
        
        // If we don't have at least two timestamps, we can't interpolate
        if (!earliestTimestamp || !latestTimestamp || earliestTimestamp.key === latestTimestamp.key) {
            return;
        }
        
        // Get the total time span
        const totalTimeSpan = latestTimestamp.time - earliestTimestamp.time;
        
        // If the total time span is 0 or negative, we can't interpolate
        if (totalTimeSpan <= 0) {
            return;
        }
        
        // Only apply this to orders with certain minimum and maximum time spans (5 minutes to 2 hours)
        // to avoid creating unrealistic timestamps
        const minTimeSpan = 5 * 60 * 1000; // 5 minutes in milliseconds
        const maxTimeSpan = 2 * 60 * 60 * 1000; // 2 hours in milliseconds
        
        if (totalTimeSpan < minTimeSpan || totalTimeSpan > maxTimeSpan) {

            return;
        }
        
        // Define the relative positions for each event in the timeline (0-1)
        // These values are estimated based on typical order flow
        const relativePositions = {
            'timestamp': 0,
            'creation_time': 0,
            'assigned_at': 0.1,
            'moving_to_pickup_at': 0.15,
            'arrived_at_pickup_at': 0.25,
            'picked_at': 0.3,
            'pickup_time': 0.3,
            'moving_to_dropoff_at': 0.35,
            'arrived_at_dropoff_at': 0.7,
            'delivered_at': 0.9,
            'delivery_time': 0.9,
            'completion_time': 1
        };
        
        // Now create estimates for missing timestamps
        for (const key of timestampSequence) {
            // Skip if this timestamp already exists
            if (order[key]) continue;
            
            // Skip creating timestamp if its alias exists
            if ((key === 'creation_time' && order.timestamp) ||
                (key === 'timestamp' && order.creation_time) ||
                (key === 'picked_at' && order.pickup_time) ||
                (key === 'pickup_time' && order.picked_at) ||
                (key === 'delivered_at' && order.delivery_time) ||
                (key === 'delivery_time' && order.delivered_at)) {
                continue;
            }
            
            // Calculate this timestamp's position in the timeline
            const position = relativePositions[key];
            const estimatedTime = new Date(earliestTimestamp.time.getTime() + (totalTimeSpan * position));
            
            // Add estimated timestamp
            order[key] = estimatedTime.toISOString();

            hasAddedEstimates = true;
        }
        
        // Mark the order as having estimated timestamps
        if (hasAddedEstimates) {
            order._has_estimated_timestamps = true;
        } else {
        }
        
        return order;
    }
} 