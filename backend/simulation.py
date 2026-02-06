# simulation.py

import logging
import time
import traceback
import simpy
import math
from datetime import datetime, timedelta
from pathlib import Path
from .socket_manager import socketio
from .delivery_state import delivery_state
from .order import load_orders, find_nearest_rider
from .rider.rider import cleanup_simulation_state, log_off_rider
# Import rider_process from rider_order_handling module
from .rider.rider_order_handling import rider_process
# Import repositioning from rider_positioning instead of rider_movement
from .rider.rider_positioning import strategic_repositioning, enhanced_proactive_positioning
# Import functions from rider_lifecycle module
from .rider.rider_lifecycle import (
    create_new_rider, 
    check_rider_shifts, 
    initialize_rider_lifecycle_processes,
    MAX_DAILY_DISTANCE
)
from .metrics import update_metrics
from .hotspot import hotspot_manager
from .darkstore import get_or_create_darkstore, add_rider_to_queue, get_next_rider_from_queue, DARK_STORES, initialize_darkstores
from .osrm import calculate_distance, find_nearest_rider as find_nearest_rider_base
from .darkstore_queue import queue_manager
from .utils import reset_random_state, get_next_random_distance, get_next_random_bearing, simpy_now_to_datetime, get_simpy_now_formatted
from .restaurant_clusters import restaurant_cluster_manager
import os
import threading
from flask_socketio import emit
import json
import random
import numpy as np
from dotenv import load_dotenv

# ================== GLOBAL CONFIGURATION ==================
# Set the default orders file here - the only place you need to change
DEFAULT_ORDERS_FILE = "test_orderset.json"
# =========================================================

logger = logging.getLogger(__name__)

# Rider creation/assignment tuning
# Percentage threshold (0-100) before auto-creating a new rider.
# Override via env SIMPY_RIDER_CREATION_UTILIZATION.
RIDER_CREATION_UTILIZATION_THRESHOLD = float(os.environ.get("SIMPY_RIDER_CREATION_UTILIZATION", "90.0"))
# Hard cap on total riders to avoid unbounded creation (default ~100).
# Override via env SIMPY_MAX_RIDERS.
RIDER_CREATION_MAX_RIDERS = int(os.environ.get("SIMPY_MAX_RIDERS", "100"))

# Add rider count thresholds for throttling
RIDER_COUNT_MEDIUM = 300  # Medium load threshold
RIDER_COUNT_HIGH = 700    # High load threshold
RIDER_COUNT_EXTREME = 1000  # Extreme load threshold

def run_simulation(mode):
    """Run the simulation for the specified mode.
    
    This function initializes the simulation environment and starts 
    the simulation thread for the specified mode.
    """
    # Cleanup previous simulation state
    cleanup_simulation_state()
    
    # Reset random variations with explicit seed for reproducibility
    reset_random_state()
    
    # Initialize darkstores before starting simulation
    initialize_darkstores()
    
    # Memory optimization - force garbage collection
    try:
        import gc
        gc.collect()
        logger.info("Garbage collection performed before simulation start")
    except Exception as e:
        logger.error(f"Error during memory optimization: {e}")
    
    # Load restaurant data for food rider repositioning
    try:
        restaurant_cluster_manager.load_restaurant_data()
        logger.info("Restaurant data loaded successfully for food rider repositioning")
    except Exception as e:
        logger.error(f"Error loading restaurant data: {e}")
    
    # Store the simulation mode
    delivery_state.simulation_mode = mode
    
    # Initialize order counters and sync with metrics dictionary
    delivery_state.total_orders = 0
    delivery_state.completed_orders = 0
    with delivery_state._metrics_lock:
        delivery_state.metrics['total_orders'] = 0
        delivery_state.metrics['completed_orders'] = 0
    
    # IMPORTANT FIX: Add simulation parameters tracking for debugging
    delivery_state.simulation_params = {
        'mode': mode,
        'speed': delivery_state.speed,
        'started_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    }
    
    # Set simulation running state
    delivery_state.is_running = True
    delivery_state.is_paused = False
    
    # Initialize rider lifecycle processes
    initialize_rider_lifecycle_processes(delivery_state.env)
    
    # Start the simulation thread
    simulation_thread_obj = threading.Thread(target=simulation_thread)
    simulation_thread_obj.daemon = True
    simulation_thread_obj.start()
    
    return True

def process_orders(orders, mode):
    """Process orders based on the given mode."""
    env = delivery_state.env
    
    # Sort orders chronologically
    orders.sort(key=lambda x: datetime.strptime(x['timestamp'], '%Y-%m-%d %H:%M:%S'))
    
    # Store total count and track order processing metrics
    original_order_count = len(orders)
    logger.info(f"Starting to process {original_order_count} orders in {mode} mode")
    
    # Store the total expected order count for verification later
    delivery_state.original_order_count = original_order_count
    
    # Calculate and store the expected time range for orders
    if original_order_count > 0:
        first_order_time = datetime.strptime(orders[0]['timestamp'], '%Y-%m-%d %H:%M:%S')
        last_order_time = datetime.strptime(orders[-1]['timestamp'], '%Y-%m-%d %H:%M:%S')
        time_span = (last_order_time - first_order_time).total_seconds()
        logger.info(f"Orders span from {first_order_time} to {last_order_time} ({time_span/60:.1f} minutes)")
        
        # Store expected processing completion time for simulation monitoring
        delivery_state.expected_last_order_time = last_order_time
        expected_completion_simpy_time = (last_order_time - delivery_state.simulation_start_reference).total_seconds()
        delivery_state.expected_order_processing_completion_time = expected_completion_simpy_time
    
    # Track order IDs for completion checking
    delivery_state.all_expected_order_ids = set(f"O{i+1}" for i in range(original_order_count))
    
    # Process orders chronologically
    orders_processed = 0
    for i, order in enumerate(orders):
        if not delivery_state.is_running:
            # Save progress before exiting
            delivery_state.orders_processed_count = orders_processed
            logger.info(f"Simulation stopped during processing at order {i}/{original_order_count}")
            return

        # Extract order time
        order_time = datetime.strptime(order['timestamp'], '%Y-%m-%d %H:%M:%S')
        
        # Calculate seconds to wait until this order relative to simulation start
        seconds_to_wait = 0
        if i == 0:
            # First order - wait from simulation start to first order time
            seconds_to_wait = (order_time - delivery_state.simulation_start_reference).total_seconds()
        else:
            # Subsequent orders - wait from previous order time
            prev_order_time = datetime.strptime(orders[i-1]['timestamp'], '%Y-%m-%d %H:%M:%S')
            seconds_to_wait = (order_time - prev_order_time).total_seconds()
            
            # Log unusually long gaps between orders
            if seconds_to_wait > 1800:  # More than 30 minutes
                logger.info(f"Long gap between orders {i-1} and {i}: {seconds_to_wait/60:.1f} minutes")
        
        if seconds_to_wait > 0:
            # Properly yield back to SimPy environment until order time
            yield env.timeout(seconds_to_wait)
        
        # Now process this order at the right simulation time
        order_id = f"O{i+1}"
        order['id'] = order_id
        order['status'] = 'active'
        order['assigned_to'] = None
        
        # Record that this order has been added to the system
        if not hasattr(delivery_state, 'processed_order_ids'):
            delivery_state.processed_order_ids = set()
        delivery_state.processed_order_ids.add(order_id)
        
        # Update count of orders processed
        orders_processed += 1
        delivery_state.orders_processed_count = orders_processed
        
        # Set creation timestamp using SimPy time
        order['creation_time'] = get_simpy_now_formatted()
        
        # Track order for hotspot analysis
        hotspot_manager.track_order(order)
        
        # Convert datetimes to strings
        for tkey in ['timestamp', 'completion_time', 'assigned_at']:
            if tkey in order and isinstance(order[tkey], datetime):
                order[tkey] = order[tkey].strftime('%Y-%m-%d %H:%M:%S')
        
        # Thread-safe addition of order to delivery state
        delivery_state.add_order(order_id, order)
        
        # Log progress periodically
        if i % 100 == 0 or i == original_order_count - 1:
            logger.info(f"Processed {orders_processed}/{original_order_count} orders ({(orders_processed/original_order_count)*100:.1f}%)")
        
        # Only increment the counter once when adding a new order
        with delivery_state._metrics_lock:
            # Only increment if we haven't counted this order yet
            if not delivery_state.metrics.get('processed_order_ids', set()):
                delivery_state.metrics['processed_order_ids'] = set()
            
            if order_id not in delivery_state.metrics['processed_order_ids']:
                # Add this order ID to the processed set
                delivery_state.metrics['processed_order_ids'].add(order_id)
                
                # Increment the total orders counter
                if 'total_orders' not in delivery_state.metrics:
                    delivery_state.metrics['total_orders'] = 1
                else:
                    delivery_state.metrics['total_orders'] += 1
                
                # Synchronize both counters
                delivery_state.total_orders = delivery_state.metrics['total_orders']

        # Emit new_order event
        socketio.emit('new_order', {
            'order_id': order_id,
            'order': order
        })
        
        is_quick_commerce = order.get('platform', '').lower() in ['instamart', 'zepto', 'blinkit']
        
        # Check if we need to create a new rider for this order
        should_create_rider = False
        new_rider_params = None
        
        if is_quick_commerce:
            # Process QC order
            store_id, order_darkstore = get_or_create_darkstore(
                order['pickup_lat'],
                order['pickup_lng'],
                order['platform']
            )
            if not order_darkstore:
                logger.error(f"Failed to get/create darkstore for order {order_id}")
                # Yield control to SimPy to prevent blocking
                yield env.timeout(0)
                continue
            
            # Add the darkstore ID to the order
            order['darkstore_id'] = store_id
            
            # Try to find an existing rider using the wrapper function
            nearest_rider = find_nearest_rider(order)
            
            if not nearest_rider:
                # No existing rider found, need to create a new one
                should_create_rider = True
                new_rider_params = {
                    'lat': order_darkstore['lat'],
                    'lng': order_darkstore['lng'],
                    'platform': order['platform'],
                    'is_qc_rider': True,
                    'locked_darkstore': store_id
                }
        else:
            # Process non-QC food delivery order using the wrapper function
            nearest_rider = find_nearest_rider(order)
            
            if not nearest_rider:
                # No existing rider found, need to create a new one
                should_create_rider = True
                
                # FIXED: Ensure we're enforcing stricter distance limits in network mode
                # Reduce radius from 1.0km to 0.8km for network mode to account for road distances
                if delivery_state.simulation_mode == "network":
                    radius = 0.6
                    logger.info(f"Creating new rider for network mode with tighter radius of {radius}km")
                else:
                    radius = 2.0 
                
                # Calculate position within the radius
                lat = math.radians(order['pickup_lat'])
                lon = math.radians(order['pickup_lng'])
                earth_radius = 6371.0
                
                random_distance = get_next_random_distance(0.1, radius)  # Min 100m, max radius
                random_bearing = get_next_random_bearing()
                
                lat2 = math.asin(math.sin(lat) * math.cos(random_distance/earth_radius) +
                               math.cos(lat) * math.sin(random_distance/earth_radius) * math.cos(random_bearing))
                
                lon2 = lon + math.atan2(math.sin(random_bearing) * math.sin(random_distance/earth_radius) * math.cos(lat),
                                      math.cos(random_distance/earth_radius) - math.sin(lat) * math.sin(lat2))
                
                new_lat = math.degrees(lat2)
                new_lng = math.degrees(lon2)
                
                # Double check the straight-line distance to ensure it's within the radius
                straight_line_distance = calculate_distance(
                    new_lat, new_lng, 
                    order['pickup_lat'], order['pickup_lng']
                )
                
                if straight_line_distance > radius:
                    logger.warning(f"Generated distance {straight_line_distance}km exceeds radius {radius}km, adjusting position")
                    # If somehow the distance exceeds the radius, scale it back
                    scaling_factor = radius / straight_line_distance
                    # Adjust position linearly towards pickup point
                    new_lat = order['pickup_lat'] + (new_lat - order['pickup_lat']) * scaling_factor
                    new_lng = order['pickup_lng'] + (new_lng - order['pickup_lng']) * scaling_factor
                    straight_line_distance = calculate_distance(
                        new_lat, new_lng, 
                        order['pickup_lat'], order['pickup_lng']
                    )
                    logger.info(f"Adjusted position, new distance: {straight_line_distance}km")
                
                new_rider_params = {
                    'lat': new_lat,
                    'lng': new_lng,
                    'platform': order['platform'],
                    'is_qc_rider': False,
                    'locked_darkstore': None
                }
        
        # Create new rider if needed - event-driven rider creation based on simulation state
        if should_create_rider and new_rider_params:
            # Respect global rider cap
            current_riders = len(delivery_state.riders)
            if current_riders >= RIDER_CREATION_MAX_RIDERS:
                logger.info(
                    f"Skipping new rider creation for order {order_id} at initial assignment "
                    f"because cap {RIDER_CREATION_MAX_RIDERS} reached (current={current_riders})"
                )
            else:
                # FIX: Create rider directly without yielding to reduce delay
                nearest_rider = create_rider_safely(
                    delivery_state.env,
                    new_rider_params['lat'],
                    new_rider_params['lng'],
                    new_rider_params['platform'],
                    new_rider_params['is_qc_rider'],
                    new_rider_params['locked_darkstore']
                )
        
        # Process the order with the available rider
        if nearest_rider:
            # Get the rider info
            rider = delivery_state.get_rider(nearest_rider)
            if not rider:
                logger.error(f"Rider {nearest_rider} not found in delivery state")
                # FIX: Minimal yield time for error handling
                yield env.timeout(0) 
                continue
                
            # If rider is already assigned or busy, skip
            if rider['status'] not in ['available', 'waiting']:
                logger.warning(f"Rider {nearest_rider} is already {rider['status']}, skipping assignment")
                # FIX: Minimal yield time for rider availability checks
                yield env.timeout(0)
                continue
                
            # FIX: Start the rider process for this order immediately - don't delay
            logger.info(f"Assigning order {order_id} to rider {nearest_rider}")
            env.process(rider_process(env, nearest_rider, order_id))
            
        else:
            logger.warning(f"No rider available for order {order_id}, leaving unassigned")
        
        # Use minimal yield for batch processing to maintain event control
        if i % 5 == 0:
            yield env.timeout(0.01)  # Minimal yield to allow other processes to run
        
        # Update metrics
        update_metrics()
    
    # Set flag to indicate all orders have been successfully added to the system
    logger.info(f"Completed processing all {original_order_count} orders in dataset")
    delivery_state.all_orders_processed = True
    delivery_state.order_processing_completed_at = env.now
    
    # Check for unassigned orders at the end of processing
    unassigned_orders = []
    for order_id, order in delivery_state.orders.items():
        if order['status'] == 'active' and not order.get('assigned_to'):
            unassigned_orders.append(order_id)
    
    if unassigned_orders:
        logger.warning(f"Finished processing all orders but {len(unassigned_orders)} orders remain unassigned: {unassigned_orders}")
        
        # Last attempt to assign unassigned orders to any available riders
        for order_id in unassigned_orders:
            order = delivery_state.get_order(order_id)
            if not order:
                continue
                
            # Determine if this is QC order
            is_quick_commerce = order.get('platform', '').lower() in ['blinkit', 'instamart', 'zepto']
            is_network_mode = delivery_state.simulation_mode == "network"
            
            # Set appropriate max distance based on order type and mode
            # Increased by 20% to reduce rider creation and improve utilization
            # This is the extended fallback search before creating new riders
            if is_quick_commerce:
                if is_network_mode:
                    max_distance = 3.0  # Extended fallback: 3.0km (vs normal 2.4km)
                else:
                    max_distance = 0.4  # increased from 0.2 to 0.4 to reduce rider creation and improve utilization
            else:
                max_distance = 7.0  # Extended fallback: 7.0km (vs normal 6.0km)
            
            # Find any available rider with extended distance limit
            nearest_rider = None
            
            if is_quick_commerce:
                # For QC orders, try to find riders near the store
                store_id = order.get('darkstore_id')
                if store_id and store_id in DARK_STORES:
                    store = DARK_STORES[store_id]
                    nearest_rider, distance = find_nearest_rider_base(
                        store['lat'],
                        store['lng'],
                        max_distance=max_distance,
                        platform_limited=False  # Allow any platform as last resort
                    )
            else:
                # For food orders, try to find riders near pickup
                nearest_rider, distance = find_nearest_rider_base(
                    order['pickup_lat'],
                    order['pickup_lng'],
                    max_distance=max_distance,
                    platform_limited=False  # Allow any platform as last resort
                )
                
            if nearest_rider:
                logger.info(f"Last attempt assignment: Order {order_id} to rider {nearest_rider}, distance: {distance:.2f}km")
                
                # IMPORTANT: Verify the distance is within the maximum allowed limit
                # This prevents assignments beyond our strict distance limits
                if distance <= max_distance:
                    rider = delivery_state.get_rider(nearest_rider)
                    if rider and rider['status'] in ['available', 'waiting']:
                        # Start the rider process for this order
                        env.process(rider_process(env, nearest_rider, order_id))
                        yield env.timeout(0.1)  # Allow time for assignment
                else:
                    logger.warning(f"Rejected last-attempt assignment for order {order_id} - rider {nearest_rider} is too far: {distance:.2f}km > {max_distance:.2f}km limit")
                    nearest_rider = None  # Reset to None so we can create a new rider instead
            
            # Before creating new rider, check rider utilization
            # If riders are underutilized, try harder to assign to existing riders
            # Calculate average rider utilization
            total_utilization = 0.0
            rider_count = 0
            avg_utilization = 100.0  # Default to 100% if no riders exist
            
            if not nearest_rider:
                # Calculate average rider utilization
                for rid, rider in delivery_state.riders.items():
                    if rid in delivery_state.metrics.get('rider_stats', {}):
                        stats = delivery_state.metrics['rider_stats'][rid]
                        utilization = stats.get('utilization_rate', 0.0)
                        total_utilization += utilization
                        rider_count += 1
                
                if rider_count > 0:
                    avg_utilization = total_utilization / rider_count
                
                # If average utilization is low (< 70%), try extended search before creating new rider
                if avg_utilization < 70.0 and rider_count > 0:
                    logger.info(f"Average rider utilization is {avg_utilization:.1f}% - trying extended search before creating new rider")
                    extended_max_distance = max_distance * 1.5  # Increase by 50%
                    
                    if is_quick_commerce:
                        store_id = order.get('darkstore_id')
                        if store_id and store_id in DARK_STORES:
                            store = DARK_STORES[store_id]
                            nearest_rider, distance = find_nearest_rider_base(
                                store['lat'],
                                store['lng'],
                                max_distance=extended_max_distance,
                                platform_limited=False
                            )
                    else:
                        nearest_rider, distance = find_nearest_rider_base(
                            order['pickup_lat'],
                            order['pickup_lng'],
                            max_distance=extended_max_distance,
                            platform_limited=False
                        )
                    
                    if nearest_rider and distance <= extended_max_distance:
                        rider = delivery_state.get_rider(nearest_rider)
                        if rider and rider['status'] in ['available', 'waiting']:
                            logger.info(f"Extended search found rider {nearest_rider} at {distance:.2f}km for order {order_id}")
                            env.process(rider_process(env, nearest_rider, order_id))
                            yield env.timeout(0.1)
                            continue
            
            if not nearest_rider:
                utilization_threshold = RIDER_CREATION_UTILIZATION_THRESHOLD
                new_rider_id = None
                current_rider_count = len(delivery_state.riders)

                # Hard cap: do not create beyond configured max riders
                if current_rider_count >= RIDER_CREATION_MAX_RIDERS:
                    logger.info(
                        f"Skipping new rider creation for order {order_id} because rider cap "
                        f"{RIDER_CREATION_MAX_RIDERS} is reached (current={current_rider_count})"
                    )
                    continue
                
                # Allow creation only if utilization crosses threshold or no riders exist
                if rider_count == 0:
                    logger.info(f"No existing riders - creating new rider for order {order_id}")
                elif avg_utilization >= utilization_threshold:
                    logger.info(f"Riders at {avg_utilization:.1f}% utilization (>= {utilization_threshold:.1f}%) - creating new rider for order {order_id}")
                else:
                    logger.info(f"Skipping new rider creation for order {order_id} because utilization is {avg_utilization:.1f}% (< {utilization_threshold:.1f}%)")
                    continue
                
                # Create new rider based on order type
                if is_quick_commerce:
                    # Create QC rider at darkstore
                    store_id = order.get('darkstore_id')
                    if store_id and store_id in DARK_STORES:
                        store = DARK_STORES[store_id]
                        new_rider_id = create_rider_safely(
                            env,
                            store['lat'],
                            store['lng'],
                            order['platform'],
                            is_qc_rider=True,
                            locked_darkstore=store_id
                        )
                else:
                    # Create food delivery rider near pickup
                    # Set appropriate radius based on mode
                    # Reduced radius in network mode to 0.3km to reduce initial empty miles
                    radius = 0.3 if is_network_mode else 2.0
                    
                    # Calculate position within the radius
                    lat = math.radians(order['pickup_lat'])
                    lon = math.radians(order['pickup_lng'])
                    earth_radius = 6371.0
                    
                    random_distance = get_next_random_distance(0.1, radius)
                    random_bearing = get_next_random_bearing()
                    
                    lat2 = math.asin(math.sin(lat) * math.cos(random_distance/earth_radius) +
                                  math.cos(lat) * math.sin(random_distance/earth_radius) * math.cos(random_bearing))
                    
                    lon2 = lon + math.atan2(math.sin(random_bearing) * math.sin(random_distance/earth_radius) * math.cos(lat),
                                         math.cos(random_distance/earth_radius) - math.sin(lat) * math.sin(lat2))
                    
                    new_lat = math.degrees(lat2)
                    new_lng = math.degrees(lon2)
                    
                    # Create the new rider
                    new_rider_id = create_rider_safely(
                        env,
                        new_lat,
                        new_lng,
                        order['platform'],
                        is_qc_rider=False,
                        locked_darkstore=None
                    )
                
                # Assign order to the new rider if created successfully
                if new_rider_id:
                    logger.info(f"Created and assigned new rider {new_rider_id} for order {order_id}")
                    env.process(rider_process(env, new_rider_id, order_id))
                    yield env.timeout(0.1)  # Allow time for assignment
                else:
                    logger.error(f"Failed to create new rider for order {order_id}")
    
    logger.info("Completed processing all orders in mode: " + mode)

def load_combined_orders():
    """Load and combine both food and QC orders."""
    import os
    
    # ================== DIRECT OVERRIDE FIX ==================
    # ALWAYS use the default orders file regardless of any settings
    orders_filename = DEFAULT_ORDERS_FILE
    
    # Force-set the environment variable to match our direct choice
    os.environ['SIMPY_ORDERS_FILE'] = orders_filename
    
    logger.error(f"FORCE OVERRIDE: Using orders file: {orders_filename}")
    # =========================================================
    
    project_root = Path(__file__).parent.parent
    orders_file = project_root / 'data' / orders_filename
    
    if not orders_file.exists():
        logger.error(f"Orders file not found: {orders_file}")
        return []  # Return empty list instead of None

    # Keep only this critical log to know the file path
    logger.error(f"NOT ERROR: Loading orders from: {orders_file}")
    all_orders = load_orders(orders_file) or []
    if not all_orders:
        logger.error("No orders loaded!")
        return []  # Return empty list instead of None
        
    # Normalize platform names
    for order in all_orders:
        if order.get('platform', '').lower() == 'swiggyinstamart':
            order['platform'] = 'instamart'

    # Define platform types
    qc_platforms = ['blinkit', 'instamart', 'zepto']
    food_platforms = ['zomato', 'swiggy']
    all_supported_platforms = qc_platforms + food_platforms
    
    # Check if platform filter is applied (for fleet mode only)
    current_mode = os.environ.get('SIMPY_CURRENT_MODE', 'unknown')
    platform_filter = os.environ.get('SIMPY_PLATFORMS')
    
    # Count orders by platform
    platform_counts = {}
    for order in all_orders:
        platform = order.get('platform', 'unknown').lower()
        platform_counts[platform] = platform_counts.get(platform, 0) + 1
    
    # Detect single platform datasets (where the premature completion issue can occur)
    present_platforms = list(platform_counts.keys())
    if len(present_platforms) == 1 and present_platforms[0] in qc_platforms:
        logger.info(f"Single QC platform detected: {present_platforms[0]} with {platform_counts[present_platforms[0]]} orders")
    
    if platform_filter and current_mode == 'fleet':
        # Parse comma-separated platforms
        selected_platforms = [p.strip().lower() for p in platform_filter.split(',')]
        logger.info(f"Filtering orders by platforms in {current_mode} mode: {selected_platforms}")
        
        # Validate platform names
        invalid_platforms = [p for p in selected_platforms if p not in all_supported_platforms]
        if invalid_platforms:
            logger.warning(f"Ignoring invalid platforms: {invalid_platforms}")
            print(f"WARNING: Ignoring invalid platforms: {invalid_platforms}")
            print(f"Supported platforms: {all_supported_platforms}")
            # Remove invalid platforms
            selected_platforms = [p for p in selected_platforms if p in all_supported_platforms]
        
        if not selected_platforms:
            logger.warning("No valid platforms specified, using all platforms")
            print("WARNING: No valid platforms specified, using all platforms")
        else:
            # Filter orders by selected platforms
            filtered_orders = [order for order in all_orders 
                            if order.get('platform', '').lower() in selected_platforms]
            
            logger.info(f"Filtered from {len(all_orders)} to {len(filtered_orders)} orders")
            all_orders = filtered_orders
    elif platform_filter and current_mode != 'fleet':
        logger.info(f"Platform filtering is only applied in fleet mode, ignoring in {current_mode} mode")

    # Split orders by platform type
    food_orders = [order for order in all_orders if order.get('platform', '').lower() in food_platforms]
    qc_orders = [order for order in all_orders if order.get('platform', '').lower() in qc_platforms]

    # Combine orders and sort by timestamp
    combined_orders = food_orders + qc_orders
    combined_orders.sort(key=lambda x: datetime.strptime(x['timestamp'], '%Y-%m-%d %H:%M:%S'))
    
    # Store original order count for verification later
    delivery_state.original_order_count = len(combined_orders)
    
    return combined_orders

def run_fleet_mode():
    """Fleet Mode: Combined Food and QC
    
    This function is a SimPy generator that properly yields to the environment.
    It loads orders and processes them in fleet mode, where riders are restricted
    to their platform.
    """
    # Removed logger.info call for running fleet mode
    
    # Set simulation mode for environment variable check in load_combined_orders
    os.environ['SIMPY_CURRENT_MODE'] = 'fleet'
    
    # Load orders
    orders = load_combined_orders()
    if not orders:
        logger.error("No orders loaded for fleet mode")
        delivery_state.is_running = False
        socketio.emit('simulation_stopped')  # Notify frontend
        return
    
    # Removed logger.info call for loaded orders count
    
    # Reset metrics for this run
    delivery_state.metrics = {
        'total_orders': 0,
        'completed_orders': 0,
        'active_riders': 0,
        'available_riders': 0,
        'rider_stats': {},
        'platform_stats': {},
        'simulation_mode': 'fleet'
    }
    
    # Process the orders in fleet mode
    # This properly yields control back to the SimPy environment
    yield from process_orders(orders, mode="fleet")
    
    # Wait for all active orders to complete
    max_wait_time = 30 * 60  # Maximum 30 minutes of simulation time to wait
    wait_time = 0
    check_interval = 5  # Check every 5 seconds
    
    while wait_time < max_wait_time and delivery_state.is_running:
        active_orders = sum(1 for o in delivery_state.orders.values() if o['status'] != 'completed')
        if active_orders > 0:
            # Removed logger.info call for waiting for active orders
            yield delivery_state.env.timeout(check_interval)
            wait_time += check_interval
        else:
            # Removed logger.info call for all orders completed
            logger.info(f"All orders in fleet mode have been completed at simulation time {delivery_state.env.now}")
            break
    
    # Check if we timed out waiting for orders
    if wait_time >= max_wait_time and delivery_state.is_running:
        uncompleted_orders = [oid for oid, o in delivery_state.orders.items() if o['status'] != 'completed']
        logger.error(f"Timed out waiting for orders to complete: {uncompleted_orders}")
        
        # Log detailed information about uncompleted orders by platform
        platform_uncompleted = {}
        for oid in uncompleted_orders:
            order = delivery_state.get_order(oid)
            if not order:
                continue
            platform = order.get('platform', 'unknown').lower()
            status = order.get('status', 'unknown')
            assigned_to = order.get('assigned_to')
            
            if platform not in platform_uncompleted:
                platform_uncompleted[platform] = []
            
            platform_uncompleted[platform].append({
                'order_id': oid,
                'status': status,
                'assigned_to': assigned_to,
                'created_at': order.get('creation_time'),
                'assigned_at': order.get('assigned_at')
            })
        
        for platform, orders in platform_uncompleted.items():
            logger.error(f"Uncompleted orders for platform {platform}: {len(orders)}")
            for order_info in orders:
                logger.error(f"  - Order {order_info['order_id']}: status={order_info['status']}, assigned_to={order_info['assigned_to']}")
        
        # Log QC-specific orders that are still active
        qc_platforms = ['blinkit', 'instamart', 'zepto']
        qc_uncompleted = [oid for oid, o in delivery_state.orders.items() 
                        if o['status'] != 'completed' and o.get('platform', '').lower() in qc_platforms]
        food_uncompleted = [oid for oid, o in delivery_state.orders.items() 
                           if o['status'] != 'completed' and o.get('platform', '').lower() not in qc_platforms]
        logger.error(f"Uncompleted QC orders: {len(qc_uncompleted)}/{len(qc_platforms)}. QC order IDs: {qc_uncompleted}")
        logger.error(f"Uncompleted food orders: {len(food_uncompleted)}. Food order IDs: {food_uncompleted}")
        
        # IMPORTANT FIX: Update simulation state to paused instead of leaving it in an ambiguous state
        logger.info("Setting simulation to paused state due to timeout")
        delivery_state.is_paused = True
        socketio.emit('simulation_paused')
        
        # Final metrics update for the timeout case
        update_metrics()
    
    # Final metrics update
    update_metrics()
    
    # Store the final metrics for A/B comparison
    delivery_state.fleet_food_metrics = delivery_state.metrics.copy()
    
    # Signal that fleet mode is complete
    logger.info("Fleet mode processing complete")
    
    return delivery_state.metrics

def run_network_mode():
    """Network Mode: Combined Food and QC
    
    This function is a SimPy generator that properly yields to the environment.
    It loads orders and processes them in network mode, where riders can take
    orders from any platform.
    """
    # Removed logger.info call for running network mode
    
    # Set simulation mode for environment variable check in load_combined_orders
    os.environ['SIMPY_CURRENT_MODE'] = 'network'
    
    # Load orders - platform filtering is ignored in network mode
    orders = load_combined_orders()
    if not orders:
        logger.error("No orders loaded for network mode")
        delivery_state.is_running = False
        socketio.emit('simulation_stopped')  # Notify frontend
        return
    
    # Reset metrics for this run
    delivery_state.metrics = {
        'total_orders': 0,
        'completed_orders': 0,
        'active_riders': 0,
        'available_riders': 0,
        'rider_stats': {},
        'platform_stats': {},
        'simulation_mode': 'network'
    }
    
    # Process the orders in network mode
    # This properly yields control back to the SimPy environment
    yield from process_orders(orders, mode="network")
    
    # Wait for all active orders to complete
    max_wait_time = 30 * 60  # Maximum 30 minutes of simulation time to wait
    wait_time = 0
    check_interval = 5  # Check every 5 seconds
    
    while wait_time < max_wait_time and delivery_state.is_running:
        active_orders = sum(1 for o in delivery_state.orders.values() if o['status'] != 'completed')
        if active_orders > 0:
            # Removed logger.info call for waiting for active orders
            yield delivery_state.env.timeout(check_interval)
            wait_time += check_interval
        else:
            # Removed logger.info call for all orders completed
            logger.info(f"All orders in network mode have been completed at simulation time {delivery_state.env.now}")
            break
    
    # Check if we timed out waiting for orders
    if wait_time >= max_wait_time and delivery_state.is_running:
        uncompleted_orders = [oid for oid, o in delivery_state.orders.items() if o['status'] != 'completed']
        logger.error(f"Timed out waiting for orders to complete: {uncompleted_orders}")
        
        # Log detailed information about uncompleted orders by platform
        platform_uncompleted = {}
        for oid in uncompleted_orders:
            order = delivery_state.get_order(oid)
            if not order:
                continue
            platform = order.get('platform', 'unknown').lower()
            status = order.get('status', 'unknown')
            assigned_to = order.get('assigned_to')
            
            if platform not in platform_uncompleted:
                platform_uncompleted[platform] = []
            
            platform_uncompleted[platform].append({
                'order_id': oid,
                'status': status,
                'assigned_to': assigned_to,
                'created_at': order.get('creation_time'),
                'assigned_at': order.get('assigned_at')
            })
        
        for platform, orders in platform_uncompleted.items():
            logger.error(f"Uncompleted orders for platform {platform}: {len(orders)}")
            for order_info in orders:
                logger.error(f"  - Order {order_info['order_id']}: status={order_info['status']}, assigned_to={order_info['assigned_to']}")
        
        # Log QC-specific orders that are still active
        qc_platforms = ['blinkit', 'instamart', 'zepto']
        qc_uncompleted = [oid for oid, o in delivery_state.orders.items() 
                        if o['status'] != 'completed' and o.get('platform', '').lower() in qc_platforms]
        food_uncompleted = [oid for oid, o in delivery_state.orders.items() 
                           if o['status'] != 'completed' and o.get('platform', '').lower() not in qc_platforms]
        logger.error(f"Uncompleted QC orders: {len(qc_uncompleted)}/{len(qc_platforms)}. QC order IDs: {qc_uncompleted}")
        logger.error(f"Uncompleted food orders: {len(food_uncompleted)}. Food order IDs: {food_uncompleted}")
        
        # IMPORTANT FIX: Update simulation state to paused instead of leaving it in an ambiguous state
        logger.info("Setting simulation to paused state due to timeout")
        delivery_state.is_paused = True
        socketio.emit('simulation_paused')
        
        # Final metrics update for the timeout case
        update_metrics()
    
    # Final metrics update
    update_metrics()
    
    # Store the final metrics - no need for comparison anymore
    delivery_state.network_food_metrics = delivery_state.metrics.copy()
    
    # Signal that network mode is complete
    logger.info("Network mode processing complete")
    
    return delivery_state.metrics

def setup_simulation_time(orders):
    """Setup simulation time based on orders.
    
    This function sets up the authoritative time sources for the simulation:
    1. The initial time (current_simulation_time) from the first order
    2. The end time (end_time) from the last order plus buffer time
    
    Time management in the simulation is centered around SimPy's env.now,
    which starts at 0 and represents elapsed seconds in the simulation.
    """
    if not orders:
        logger.error("Cannot setup simulation time: no orders provided")
        # Use current time as fallback, though this is only used for initialization
        # and not for actual simulation time tracking
        from .utils import get_simpy_now_formatted
        # When no orders, set a reference time based on current time
        # This will be the base for all simulation timing
        current_time = datetime.now()
        delivery_state.current_simulation_time = current_time
        delivery_state.end_time = current_time + timedelta(minutes=30)
        delivery_state.simulation_start_reference = current_time
        
        # Log the setup for debugging
        logger.info(f"Initialized simulation time with fallback: {current_time.strftime('%Y-%m-%d %H:%M:%S')}")
        return

    # Sort orders by timestamp
    orders.sort(key=lambda x: datetime.strptime(x['timestamp'], '%Y-%m-%d %H:%M:%S'))

    # Initialize simulation time with first order's timestamp
    first_order_time = datetime.strptime(orders[0]['timestamp'], '%Y-%m-%d %H:%M:%S')
    
    # Set a buffer before the first order (5 minutes) to allow simulation initialization
    delivery_state.simulation_start_reference = first_order_time - timedelta(minutes=5)
    delivery_state.current_simulation_time = delivery_state.simulation_start_reference
    
    # Log the actual start time for debugging
    logger.info(f"Setting simulation reference time to: {delivery_state.simulation_start_reference.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"First order will appear at: {first_order_time.strftime('%Y-%m-%d %H:%M:%S')}")
    logger.info(f"SimPy env.now = 0 maps to: {delivery_state.simulation_start_reference.strftime('%Y-%m-%d %H:%M:%S')}")

    # Set end time to the last order's timestamp plus 30 minutes
    last_order_time = datetime.strptime(orders[-1]['timestamp'], '%Y-%m-%d %H:%M:%S')
    delivery_state.end_time = last_order_time + timedelta(minutes=30)
    
    # Calculate and log the time range
    total_time_range = (delivery_state.end_time - delivery_state.current_simulation_time).total_seconds()
    hours = total_time_range // 3600
    minutes = (total_time_range % 3600) // 60
    seconds = total_time_range % 60
    
    logger.info(f"Simulation time range: {delivery_state.current_simulation_time.strftime('%Y-%m-%d %H:%M:%S')} to "
                f"{delivery_state.end_time.strftime('%Y-%m-%d %H:%M:%S')} "
                f"({hours:.0f}h {minutes:.0f}m {seconds:.0f}s)")
    
    # Store these key timestamps for future reference
    delivery_state.first_order_time = first_order_time
    delivery_state.last_order_time = last_order_time
    
    # Set reasonable simulation speed based on time range
    if total_time_range > 7200:  # If more than 2 hours
        logger.info("Long simulation time range detected, adjusting default speed")
        delivery_state.speed = min(delivery_state.speed, 5.0)  # Cap speed for long simulations
    elif total_time_range < 1800:  # If less than 30 minutes
        logger.info("Short simulation time range detected, ensuring minimum speed")
        delivery_state.speed = max(delivery_state.speed, 1.0)  # Ensure minimum speed for short simulations

def simulation_process():
    """Main simulation process that runs the selected mode and handles errors gracefully."""
    try:
        # Log simulation start
        mode = delivery_state.simulation_mode
        logger.info(f"Starting simulation in {mode} mode with SimPy environment at time={delivery_state.env.now}")
        socketio.emit('mode_updated', {'mode': mode})
        
        # Track major state transitions
        state_log = []
        state_log.append({
            'timestamp': get_simpy_now_formatted(),
            'sim_time': delivery_state.env.now,
            'event': 'simulation_started',
            'mode': mode
        })
        
        # Start the strategic repositioning process if in network mode
        if mode == 'network':
            # Start the process in the SimPy environment
            delivery_state.env.process(strategic_repositioning(delivery_state.env))
            logger.info("Started strategic repositioning process for network mode")
        
        # Run the selected mode with proper error handling
        try:
            if mode == 'fleet':
                yield from run_fleet_mode()
            else:  # network mode
                yield from run_network_mode()
        except Exception as mode_error:
            logger.error(f"Error in {mode} mode: {str(mode_error)}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            
            # Record error in state log
            state_log.append({
                'timestamp': get_simpy_now_formatted(),
                'sim_time': delivery_state.env.now,
                'event': 'mode_error',
                'mode': mode,
                'error': str(mode_error)
            })
            
            # Try to continue despite error
            logger.info(f"Attempting to continue simulation after error in {mode} mode")

        # Check if all orders are completed - this is the primary completion criteria
        all_orders_completed = False
        if delivery_state.orders:
            active_orders = sum(1 for o in delivery_state.orders.values() if o['status'] != 'completed')
            total_orders = len(delivery_state.orders)
            all_orders_completed = (active_orders == 0 and total_orders > 0)

        # Check if simulation was stopped manually or all orders completed
        if not delivery_state.is_running or all_orders_completed:
            if not delivery_state.is_running:
                logger.info(f"Simulation stopped during {mode} mode")
                stop_reason = "manual_stop"
            else:  # All orders completed
                logger.info(f"Simulation completed successfully - all {total_orders} orders processed")
                stop_reason = "all_orders_completed"
                # Ensure we set running flag to false
                delivery_state.is_running = False
            
            # Record simulation end in state log
            state_log.append({
                'timestamp': get_simpy_now_formatted(),
                'sim_time': delivery_state.env.now,
                'event': 'simulation_stopped',
                'mode': mode,
                'reason': stop_reason
            })
            
            # Store metrics for the current mode
            if mode == 'fleet':
                if delivery_state.metrics.get('order_type') == 'food':
                    delivery_state.fleet_food_metrics = delivery_state.metrics.copy()
                else:
                    delivery_state.fleet_qc_metrics = delivery_state.metrics.copy()
            else:
                if delivery_state.metrics.get('order_type') == 'food':
                    delivery_state.network_food_metrics = delivery_state.metrics.copy()
                else:
                    delivery_state.network_qc_metrics = delivery_state.metrics.copy()
            
            logger.info(f"{mode.capitalize()} mode completed, storing metrics")
            
            # Trigger excel export before ending simulation
            try:
                # Import at function level to avoid circular imports
                from .excel_export import generate_excel_export
                from flask import current_app
                
                # Generate Excel file
                excel_buffer = generate_excel_export()
                
                # Set filename with timestamp
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = f"simulation_data_{timestamp}.xlsx"
                
                # Emit event to frontend to trigger download with the file data
                socketio.emit('download_excel', {
                    'filename': filename,
                    'url': f"/export-excel?auto=true"
                })
                
                logger.info(f"Excel export triggered automatically at simulation completion")
            except Exception as e:
                logger.error(f"Error triggering Excel export: {e}")
            
            # Notify frontend that simulation has paused (not stopped)
            socketio.emit('simulation_paused')
            return

        # Store metrics for the current mode
        if mode == 'fleet':
            if delivery_state.metrics.get('order_type') == 'food':
                delivery_state.fleet_food_metrics = delivery_state.metrics.copy()
            else:
                delivery_state.fleet_qc_metrics = delivery_state.metrics.copy()
        else:
            if delivery_state.metrics.get('order_type') == 'food':
                delivery_state.network_food_metrics = delivery_state.metrics.copy()
            else:
                delivery_state.network_qc_metrics = delivery_state.metrics.copy()
        
        logger.info(f"{mode.capitalize()} mode completed, storing metrics")
        
        # Record completion in state log
        state_log.append({
            'timestamp': get_simpy_now_formatted(),
            'sim_time': delivery_state.env.now,
            'event': 'simulation_completed',
            'mode': mode
        })

        # Log the state transitions
        logger.info(f"Simulation state transitions: {state_log}")
        logger.info("Simulation completed successfully")
        
        # Notify frontend that simulation process has completed
        socketio.emit('simulation_stopped')

    except Exception as e:
        logger.error(f"Critical error in simulation process: {str(e)}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        
        # Ensure the simulation is marked as stopped
        delivery_state.is_running = False
        
        # IMPORTANT FIX: Properly set simulation state flags on crash
        delivery_state.is_paused = True  # Set to paused so UI can still access metrics
        
        # IMPORTANT FIX: Additional diagnostics on crash
        logger.error(f"Simulation crashed with parameters: {getattr(delivery_state, 'simulation_params', {})}")
        logger.error(f"Current rider count: {len(delivery_state.riders)}")
        logger.error(f"Current order count: {len(delivery_state.orders)}")
        
        # IMPORTANT FIX: Notify UI about crash and paused state
        try:
            socketio.emit('simulation_error', {
                'error': f"An error occurred in the simulation: {str(e)}",
                'recovery': "The simulation has been paused. You can access metrics or try to resume."
            })
            socketio.emit('simulation_paused')  # This will update UI to paused state
        except Exception as notify_error:
            logger.error(f"Failed to notify frontend of crash: {str(notify_error)}")

def simulation_thread():
    """Thread that runs the SimPy simulation."""
    try:
        # ================== DIRECT OVERRIDE FIX ==================
        # Force orders file to match our direct override
        import os
        orders_file = DEFAULT_ORDERS_FILE
        os.environ['SIMPY_ORDERS_FILE'] = orders_file
        logger.error(f"SIMULATION THREAD FORCE OVERRIDE: Using orders file: {orders_file}")
        # =========================================================
        
        # Check for custom speed setting
        custom_speed = os.environ.get('SIMPY_SPEED')
        if custom_speed:
            try:
                speed_value = float(custom_speed)
                delivery_state.speed = speed_value
                logger.info(f"Using custom simulation speed: {speed_value}x")
                
                # High-speed mode optimizations
                if speed_value > 10.0:
                    logger.info(f"High-speed mode detected ({speed_value}x). Applying optimizations...")
                    # Reduce UI update frequency at high speeds
                    ui_update_interval = min(900.0, max(120.0, 600.0 / speed_value))
                    # Reduce metrics update frequency
                    metrics_interval = min(1800.0, max(300.0, 1200.0 / speed_value))
                    # Increase checkpoint frequency for faster speeds
                    checkpoint_interval = min(240.0, max(60.0, 300.0 / speed_value))
                    # Adjust event batch size for high speeds
                    event_batch_size = max(10, min(50, int(speed_value / 2.0)))
                    logger.info(f"High-speed optimizations: UI={ui_update_interval}s, metrics={metrics_interval}s, checkpoints={checkpoint_interval}s, batch={event_batch_size}")
            except ValueError:
                logger.error(f"Invalid speed value: {custom_speed}, using default: {delivery_state.speed}x")
        
        # Auto-recovery enabled?
        auto_recover = os.environ.get('SIMPY_AUTO_RECOVER', '').lower() == 'true'
        if auto_recover:
            logger.info("Auto-recovery from errors is enabled")
            
        # Enable checkpointing
        checkpoint_interval = 300  # Save state every 5 minutes of simulation time
        last_checkpoint_time = 0
        checkpoint_path = "data/simulation_checkpoint.json"
        
        # Initialize metrics system to ensure proper tracking
        try:
            from .metrics.core import initialize_metrics
            initialize_metrics()
            logger.info("Metrics system initialized successfully")
        except Exception as metrics_error:
            logger.error(f"Failed to initialize metrics system: {str(metrics_error)}")
        
        # Create a new SimPy environment
        env = simpy.Environment()
        delivery_state.env = env
        
        # IMPORTANT FIX: Manual event tracking since env.trace() is not available
        # We'll track simulation events using step timestamps instead
        event_log = []
        last_step_time = 0
        
        # Load orders and setup simulation time
        orders = load_combined_orders()
        setup_simulation_time(orders)
        
        # Store the initial simulation time as the absolute reference point
        sim_start_reference = delivery_state.simulation_start_reference
        
        if sim_start_reference is None:
            logger.error("Failed to initialize simulation reference time")
            delivery_state.is_running = False
            return

        logger.info(f"Starting simulation with reference time: {sim_start_reference.strftime('%Y-%m-%d %H:%M:%S')}")
        logger.info(f"Simulation end time: {delivery_state.end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        
        # Calculate and log the time range
        total_time_range = (delivery_state.end_time - sim_start_reference).total_seconds()
        hours = total_time_range // 3600
        minutes = (total_time_range % 3600) // 60
        seconds = total_time_range % 60
        
        logger.info(f"Simulation time range: {hours:.0f}h {minutes:.0f}m {seconds:.0f}s")
        
        # Start the periodic background tasks
        # Add a new process for periodic metrics updates
        try:
            from .metrics.adapters import update_metrics_in_background
            env.process(periodic_metrics_update())
            logger.info("Started periodic metrics update process")
        except Exception as metrics_error:
            logger.error(f"Failed to start metrics updates: {str(metrics_error)}")
        
        # Start the simulation process
        env.process(simulation_process())

        # Start the idle rider check process with controlled timing
        env.process(check_idle_riders_process(env))
        
        # Start the rider shift check process to log off riders whose shifts have ended
        env.process(check_rider_shifts(env))
        logger.info("Started rider shift check process to enforce shift durations")

        # Emit initial time update
        socketio.emit('simulation_time_update', {
            'timestamp': sim_start_reference.strftime('%Y-%m-%d %H:%M:%S'),
            'end_time': delivery_state.end_time.strftime('%Y-%m-%d %H:%M:%S'),
            'speed': delivery_state.speed
        })
        
        # Main simulation loop with controlled timing
        last_ui_update_time = 0
        # Define update intervals (in simulated seconds)
        # These control how often we update the UI and metrics
        
        # OPTIMIZATION: Increase UI update intervals significantly to reduce browser load
        # Base interval calculation with higher minimum values
        ui_update_interval = min(600.0, max(60.0, 300.0 / delivery_state.speed))  # Much less frequent UI updates
        metrics_update_interval = min(1200.0, max(120.0, 600.0 / delivery_state.speed))  # Very infrequent metrics updates
        last_metrics_update_time = 0
        last_order_metrics_update_time = 0 # Track order metrics updates specifically
        
        # Define a longer update interval for order metrics
        order_metrics_update_interval = min(180.0, max(60.0, 90.0 / delivery_state.speed))  # Less frequent order metrics
        
        # Track step performance for diagnostics
        step_stats = {
            'step_count': 0,
            'total_real_time': 0,
            'min_step_time': float('inf'),
            'max_step_time': 0,
        }
        
        # IMPORTANT FIX: Track rider counts periodically to debug inconsistencies
        last_rider_check_time = 0
        rider_check_interval = 60  # Check every minute of simulation time
        
        # Track last time we checked for all orders completed
        last_orders_check_time = 0
        orders_check_interval = 60  # Check every minute of simulation time
        
        # OPTIMIZATION: Track the last time we adjusted UI intervals based on rider count
        last_throttle_check_time = 0
        throttle_check_interval = 30  # Check throttling needs every 30 seconds
        
        while delivery_state.is_running:
            if delivery_state.is_paused:
                socketio.sleep(0.1)  # Sleep while paused
                continue
                
            # Measure step start time for performance tracking
            step_start = time.time()
            
            # Run exactly one step of the SimPy environment
            try:
                env.step()
                step_stats['step_count'] += 1
                
                # Manual event tracking for debugging
                if len(event_log) < 100:
                    event_log.append({
                        'time': env.now,
                        'real_time': time.time(),
                        'step_duration': time.time() - step_start,
                        'rider_count': len(delivery_state.riders)
                    })
                    if len(event_log) == 100:
                        logger.info(f"Collected 100 event steps, first events: {event_log[:3]}")
            except simpy.core.EmptySchedule:
                logger.info("Simulation completed - no more events scheduled")
                delivery_state.is_running = False
                
                # Set simulation completed flag for terminal indicator
                if hasattr(socketio, 'simulation_completed'):
                    socketio.simulation_completed = True
                
                # Notify frontend that simulation has stopped
                socketio.emit('simulation_stopped')
                break
            except Exception as step_error:
                # Handle step errors gracefully if auto-recover is enabled
                if auto_recover:
                    logger.error(f"Error during simulation step: {step_error}")
                    logger.error(traceback.format_exc())
                    
                    # Try to continue with next step
                    logger.info("Auto-recovering from step error, continuing simulation")
                    
                    # Every 10 step errors, save a checkpoint as backup
                    if step_stats.get('step_errors', 0) % 10 == 0:
                        save_checkpoint(env.now, f"data/error_checkpoint_{int(env.now)}.json")
                    
                    # Track error count
                    step_stats['step_errors'] = step_stats.get('step_errors', 0) + 1
                    
                    # Skip this step and continue
                    continue
                else:
                    # If auto-recover is not enabled, re-raise the exception
                    raise
            
            # Update current simulation time based on SimPy's now - using the utility function
            current_sim_time = simpy_now_to_datetime(env.now)
            delivery_state.current_simulation_time = current_sim_time
            
            # OPTIMIZATION: Check if we need to adjust throttling based on rider count
            if (env.now - last_throttle_check_time) >= throttle_check_interval:
                last_throttle_check_time = env.now
                rider_count = len(delivery_state.riders)
                
                # Adjust UI update frequency based on rider count
                base_interval = min(600.0, max(60.0, 300.0 / delivery_state.speed))
                
                if rider_count > RIDER_COUNT_EXTREME:
                    # Extreme load - drastically reduce updates
                    ui_update_interval = base_interval * 4
                    logger.info(f"EXTREME LOAD DETECTED: {rider_count} riders. UI updates reduced to {ui_update_interval}s")
                elif rider_count > RIDER_COUNT_HIGH:
                    # High load - significantly reduce updates
                    ui_update_interval = base_interval * 3
                    logger.info(f"HIGH LOAD DETECTED: {rider_count} riders. UI updates reduced to {ui_update_interval}s")
                elif rider_count > RIDER_COUNT_MEDIUM:
                    # Medium load - moderately reduce updates
                    ui_update_interval = base_interval * 2
                    logger.info(f"MEDIUM LOAD DETECTED: {rider_count} riders. UI updates reduced to {ui_update_interval}s")
                else:
                    # Normal load - use base interval
                    ui_update_interval = base_interval
                
                # Also adjust order metrics update interval
                order_metrics_update_interval = min(180.0, max(60.0, 90.0 / delivery_state.speed))
                if rider_count > RIDER_COUNT_HIGH:
                    order_metrics_update_interval *= 2
            
            # Checkpoint saving
            if auto_recover and (env.now - last_checkpoint_time) >= checkpoint_interval:
                last_checkpoint_time = env.now
                save_checkpoint(env.now, checkpoint_path)
            
            # Check if all orders are completed, even if we haven't reached the end time yet
            if (env.now - last_orders_check_time) >= orders_check_interval:
                last_orders_check_time = env.now
                
                # Only check if we have orders to process
                if delivery_state.orders:
                    active_orders = sum(1 for o in delivery_state.orders.values() if o['status'] != 'completed')
                    total_orders_in_system = len(delivery_state.orders)
                    original_count = getattr(delivery_state, 'original_order_count', 0)
                    all_processed = getattr(delivery_state, 'all_orders_processed', False)
                    orders_processed_count = getattr(delivery_state, 'orders_processed_count', 0)
                    
                    # Only consider simulation complete when:
                    # 1. All orders have been read from file and added to system AND
                    # 2. All orders in the system are completed
                    if active_orders == 0 and total_orders_in_system > 0:
                        # First verify we've processed all orders from the file
                        if not all_processed:
                            logger.info(f"No active orders but not all orders processed from file yet. "
                                      f"Processed {orders_processed_count}/{original_count}. Continuing simulation.")
                            
                            # Check if we've likely reached the end of the order dataset
                            expected_completion_time = getattr(delivery_state, 'expected_order_processing_completion_time', 0)
                            if expected_completion_time > 0 and env.now > expected_completion_time:
                                # We're past the expected completion time, check if we've processed most orders
                                if orders_processed_count >= 0.9 * original_count:
                                    logger.info(f"Past expected completion time and processed {orders_processed_count}/{original_count} orders. "
                                             f"Treating as all orders processed.")
                                    delivery_state.all_orders_processed = True
                                elif env.now > expected_completion_time + 1800:  # 30 minutes past expected
                                    logger.info(f"30+ minutes past expected completion time. Forcing all_orders_processed=True")
                                    delivery_state.all_orders_processed = True
                            
                            # Continue simulation - don't complete yet
                            continue
                        
                        # Now check if all processed orders are also completed
                        unfinished_expected_orders = 0
                        processed_order_ids = getattr(delivery_state, 'processed_order_ids', set())
                        
                        for order_id in processed_order_ids:
                            order = delivery_state.get_order(order_id)
                            if order and order['status'] != 'completed':
                                unfinished_expected_orders += 1
                        
                        if unfinished_expected_orders > 0:
                            logger.info(f"{unfinished_expected_orders} processed orders still not completed. Continuing simulation.")
                            continue
                        
                        # If we got here, both conditions are met:
                        # 1. All expected orders from file were processed
                        # 2. All processed orders are completed
                        logger.info(f"All {total_orders_in_system} orders have been completed at simulation time {env.now}. Ending simulation.")
                        
                        # Keep simulation metrics available by setting simulation to paused
                        delivery_state.is_paused = True
                        
                        # Trigger excel export before ending simulation
                        # ... existing code ...
                        
                        # Notify frontend that simulation has paused (not stopped)
                        socketio.emit('simulation_paused')
                        break
                        
                    # High-speed memory management
                    if delivery_state.speed > 10.0 and auto_recover:
                        try:
                            # Perform memory cleanup at regular intervals during high-speed mode
                            import gc
                            gc.collect()
                            
                            # Log memory usage for monitoring (if psutil is available)
                            try:
                                import psutil
                                process = psutil.Process()
                                memory_info = process.memory_info()
                                logger.info(f"Memory usage: {memory_info.rss / 1024 / 1024:.1f} MB ({active_orders} active orders)")
                            except (ImportError, AttributeError):
                                pass  # psutil not available, skip memory logging
                        except Exception as e:
                            logger.error(f"Error during memory management: {e}")
            
            # Measure step completion time
            step_time = time.time() - step_start
            step_stats['total_real_time'] += step_time
            step_stats['min_step_time'] = min(step_stats['min_step_time'], step_time)
            step_stats['max_step_time'] = max(step_stats['max_step_time'], step_time)
            
            # Log periodic time updates and step performance
            if int(env.now) % 60 == 0 and env.now > 0:
                logger.info(f"Simulation time at env.now={env.now:.2f}: {current_sim_time.strftime('%Y-%m-%d %H:%M:%S')}")
                
                # IMPORTANT FIX: Periodic rider count check
                if (env.now - last_rider_check_time) >= rider_check_interval:
                    last_rider_check_time = env.now
                    rider_count = len(delivery_state.riders)
                    available_count = sum(1 for r in delivery_state.riders.values() if r['status'] == 'available')
                    logger.info(f"Rider count at time {env.now}: total={rider_count}, available={available_count}, "
                                f"speed={delivery_state.speed}x")
                
                # Log step performance stats every minute
                if step_stats['step_count'] > 0:
                    avg_step_time = step_stats['total_real_time'] / step_stats['step_count']
                    logger.info(f"Step performance: count={step_stats['step_count']}, "
                               f"avg={avg_step_time*1000:.2f}ms, "
                               f"min={step_stats['min_step_time']*1000:.2f}ms, "
                               f"max={step_stats['max_step_time']*1000:.2f}ms")
                    # Reset stats for next interval
                    step_stats = {
                        'step_count': 0,
                        'total_real_time': 0,
                        'min_step_time': float('inf'),
                        'max_step_time': 0,
                    }
            
            # Check if we've reached the end time
            if current_sim_time >= delivery_state.end_time:
                # Count active orders before deciding to end the simulation
                active_orders = sum(1 for o in delivery_state.orders.values() if o['status'] != 'completed')
                
                if active_orders > 0:
                    # Active orders remain - extend end time and continue
                    logger.info(f"Reached end time but {active_orders} orders still active. Extending end time by 30 minutes.")
                    delivery_state.end_time += timedelta(minutes=30)
                    
                    # Log the active orders for debugging
                    active_order_ids = [oid for oid, o in delivery_state.orders.items() if o['status'] != 'completed']
                    logger.info(f"Active orders at end time: {active_order_ids}")
                    
                    # Update totals for UI progress calculation
                    total_time_range = (delivery_state.end_time - sim_start_reference).total_seconds()
                    
                    # Calculate progress safely handling infinity speed
                    progress = 0
                    if delivery_state.speed == float('inf'):
                        # For infinity speed, calculate progress based only on time proportion
                        elapsed_sim_time = (current_sim_time - sim_start_reference).total_seconds()
                        total_sim_time = (delivery_state.end_time - sim_start_reference).total_seconds()
                        progress = min(100, int(100 * elapsed_sim_time / total_sim_time)) if total_sim_time > 0 else 0
                    else:
                        # Normal progress calculation for finite speeds
                        progress = min(100, int(100 * (env.now * delivery_state.speed / total_time_range)))
                    
                    # Notify frontend of extended end time
                    socketio.emit('simulation_time_update', {
                        'timestamp': current_sim_time.strftime('%Y-%m-%d %H:%M:%S'),
                        'end_time': delivery_state.end_time.strftime('%Y-%m-%d %H:%M:%S'),
                        'speed': delivery_state.speed,
                        'progress': progress,
                        'extended': True
                    })
                else:
                    # No active orders, safe to end the simulation
                    logger.info("Simulation reached end time with all orders completed")
                    delivery_state.is_running = False
                    
                    # Explicitly notify frontend that simulation has stopped
                    socketio.emit('simulation_stopped')
                    break
                
            # Update UI and metrics at controlled intervals
            if (env.now - last_ui_update_time) >= ui_update_interval:
                last_ui_update_time = env.now
                
                # Update the UI with current time and metrics
                # Handle infinity speed by setting progress to 0-100 based on current time
                progress = 0
                if delivery_state.speed == float('inf'):
                    # For infinity speed, calculate progress based only on time proportion
                    elapsed_sim_time = (current_sim_time - sim_start_reference).total_seconds()
                    total_sim_time = (delivery_state.end_time - sim_start_reference).total_seconds()
                    progress = min(100, int(100 * elapsed_sim_time / total_sim_time)) if total_sim_time > 0 else 0
                else:
                    # Normal progress calculation for finite speeds
                    progress = min(100, int(100 * (env.now * delivery_state.speed / total_time_range)))
                
                # OPTIMIZATION: Log rider count with each UI update to track load
                rider_count = len(delivery_state.riders)
                logger.info(f"UI update at {env.now}: {rider_count} riders, interval={ui_update_interval:.1f}s")
                
                socketio.emit('simulation_time_update', {
                    'timestamp': current_sim_time.strftime('%Y-%m-%d %H:%M:%S'),
                    'end_time': delivery_state.end_time.strftime('%Y-%m-%d %H:%M:%S'),
                    'speed': delivery_state.speed,
                    'progress': progress
                })
                
                # Optionally emit ML hotspot updates when simulation time changes significantly
                # This helps H3 cells update dynamically as simulation time progresses
                try:
                    from .hotspot import hotspot_manager
                    # Check if enough time has passed (5 minutes of simulation time for more responsive updates)
                    if not hasattr(hotspot_manager, 'last_hotspot_emission_time'):
                        # Initialize if attribute doesn't exist
                        hotspot_manager.last_hotspot_emission_time = None
                    
                    if hotspot_manager.last_hotspot_emission_time is None:
                        # First time - initialize and emit
                        hotspot_manager.last_hotspot_emission_time = current_sim_time
                        logger.info(f"Initial ML hotspots emission at simulation time: {current_sim_time.strftime('%H:%M:%S')}")
                        ml_hotspots = hotspot_manager.get_ml_enhanced_hotspots(look_ahead_minutes=30)
                        socketio.emit('ml_hotspots_update', {
                            'hotspots': ml_hotspots,
                            'ml_enabled': hotspot_manager.ml_enabled,
                            'simulation_time': current_sim_time.strftime('%Y-%m-%d %H:%M:%S'),
                            'success': True
                        })
                    else:
                        time_since_last_emission = (current_sim_time - hotspot_manager.last_hotspot_emission_time).total_seconds() / 60
                        if time_since_last_emission >= 5:  # 5 minutes of simulation time
                            logger.info(f"Emitting ML hotspots update: {time_since_last_emission:.1f} minutes of simulation time passed (current time: {current_sim_time.strftime('%H:%M:%S')})")
                            ml_hotspots = hotspot_manager.get_ml_enhanced_hotspots(look_ahead_minutes=30)
                            socketio.emit('ml_hotspots_update', {
                                'hotspots': ml_hotspots,
                                'ml_enabled': hotspot_manager.ml_enabled,
                                'simulation_time': current_sim_time.strftime('%Y-%m-%d %H:%M:%S'),
                                'success': True
                            })
                            hotspot_manager.last_hotspot_emission_time = current_sim_time
                except Exception as e:
                    # Don't break simulation if hotspot emission fails
                    logger.warning(f"Could not emit ML hotspots update: {e}")
                    import traceback
                    logger.debug(traceback.format_exc())
                
                # Update metrics
                update_metrics()
            
            # Update order metrics more frequently for real-time dashboard updates
            if (env.now - last_order_metrics_update_time) >= order_metrics_update_interval:
                last_order_metrics_update_time = env.now
                
                try:
                    # Import at function level to avoid circular imports
                    from .metrics.adapters import update_metrics_in_background
                    
                    # Update network metrics which includes order metrics
                    update_metrics_in_background()
                    
                    # For even more real-time updates, directly count active orders
                    active_orders = 0
                    with delivery_state._orders_lock:
                        active_orders = sum(1 for order in delivery_state.orders.values()
                                      if order.get('status') not in ['completed', 'cancelled', 'failed', 'rejected'])
                    
                    # Update the central metrics registry
                    from .metrics.registry import update_metric
                    update_metric('active_orders', active_orders)
                    
                    # Calculate order inflow rate based on a 15-minute rolling window
                    # instead of cumulative since the start of simulation
                    if env.now > 0:
                        current_time = env.now
                        # Define window size in seconds (15 minutes = 900 seconds)
                        window_size = 900  
                        
                        # Count orders created in the last window_size seconds
                        with delivery_state._orders_lock:
                            recent_orders = [
                                t for t in delivery_state.order_creation_times 
                                if current_time - t <= window_size
                            ]
                            
                            # Calculate orders per hour based on this window
                            order_count = len(recent_orders)
                            # Convert to hourly rate (3600 seconds in an hour)
                            order_inflow_rate = order_count * (3600 / window_size)
                            
                            update_metric('order_inflow_rate', order_inflow_rate)
                        
                        logger.debug(f"Updated order metrics: active_orders={active_orders}, order_inflow_rate={order_inflow_rate:.2f} (15-min window)")
                except Exception as e:
                    logger.error(f"Error updating order metrics: {e}")
            
            # Control simulation speed with deterministic pacing
            # Calculate real-world sleep time based on simulation speed
            # At higher speeds, ensure we still process a minimum number of events per second
            # to maintain consistency
            
            # Base delay is inversely proportional to speed
            base_delay = (1.0 / delivery_state.speed) * 0.01
            
            # For high speeds, use batch processing approach
            if delivery_state.speed > 10.0 and 'event_batch_size' in locals():
                # Process a batch of events before yielding control
                # This reduces overhead from context switching
                batch_count = getattr(step_stats, 'batch_count', 0) + 1
                if batch_count < event_batch_size:
                    step_stats['batch_count'] = batch_count
                    # Skip sleep for batch processing except last in batch
                    continue
                else:
                    # Reset batch counter after processing a full batch
                    step_stats['batch_count'] = 0
                    # Use a slightly longer sleep after batches to prevent resource exhaustion
                    real_delay = max(0.005, base_delay * 1.5)
            
            # Enforce minimum delay to prevent CPU overuse
            if delivery_state.speed == float('inf'):
                real_delay = 0  # No sleep for infinite speed
            else:
                real_delay = max(0.001, base_delay)
            
            socketio.sleep(real_delay)
        
        # Make sure to notify frontend when thread exits normally
        socketio.emit('simulation_stopped')
                
    except Exception as e:
        logger.error(f"Simulation thread error: {str(e)}")
        logger.error(f"Traceback: {traceback.format_exc()}")
        
        # IMPORTANT FIX: Properly set simulation state flags on crash
        delivery_state.is_running = False
        delivery_state.is_paused = True  # Set to paused so UI can still access metrics
        
        # IMPORTANT FIX: Additional diagnostics on crash
        logger.error(f"Simulation crashed with parameters: {getattr(delivery_state, 'simulation_params', {})}")
        logger.error(f"Current rider count: {len(delivery_state.riders)}")
        logger.error(f"Current order count: {len(delivery_state.orders)}")
        
        # IMPORTANT FIX: Notify UI about crash and paused state
        try:
            socketio.emit('simulation_error', {
                'error': f"An error occurred in the simulation: {str(e)}",
                'recovery': "The simulation has been paused. You can access metrics or try to resume."
            })
            socketio.emit('simulation_paused')  # This will update UI to paused state
        except Exception as notify_error:
            logger.error(f"Failed to notify frontend of crash: {str(notify_error)}")

def check_idle_riders_process(env):
    """Process to check for idle riders at regular intervals."""
    check_interval = 5  # Check every 5 simulation seconds
    
    while delivery_state.is_running:
        # Create and yield to the hotspot check process
        try:
            yield from hotspot_manager.check_idle_riders()
            logger.info(f"Checked for idle riders at simulation time {env.now}")
        except Exception as e:
            logger.error(f"Error checking idle riders: {str(e)}")
        
        # Use a consistent check interval
        yield env.timeout(check_interval)

def create_rider_safely(env, lat, lng, platform=None, is_qc_rider=False, locked_darkstore=None):
    """
    Safely create a new rider without yielding to SimPy environment.
    
    This function creates a rider deterministically without yielding to the
    SimPy environment, ensuring consistent behavior regardless of simulation speed.
    
    Args:
        env: SimPy environment
        lat: Latitude for rider creation
        lng: Longitude for rider creation
        platform: Optional platform name
        is_qc_rider: Whether this is a quick commerce rider
        locked_darkstore: Optional darkstore ID to lock the rider to
        
    Returns:
        The ID of the created rider or None if creation failed
    """
    try:
        # Create new rider using the rider_lifecycle module
        rider_id = create_new_rider(
            lat=lat,
            lng=lng,
            platform=platform,
            is_qc_rider=is_qc_rider,
            locked_darkstore=locked_darkstore
        )
        
        if rider_id:
            logger.info(f"Created new rider {rider_id} at ({lat}, {lng})")
            
            # Update the metrics
            update_metrics()
            
            return rider_id
        else:
            logger.error(f"Failed to create rider at ({lat}, {lng})")
            return None
            
    except Exception as e:
        logger.error(f"Error creating rider safely: {e}")
        logger.error(traceback.format_exc())
        return None

def periodic_metrics_update():
    """
    Periodic update of metrics data.
    This is run in a separate SimPy process to ensure metrics are regularly updated.
    """
    try:
        # Import here to avoid circular imports
        from .metrics.network import update_time_series
        from .metrics.core import update_all_metrics, export_metrics_for_frontend
        from .metrics.adapters import update_metrics_in_background
        from .socket_manager import socketio
        
        # Significantly increase intervals for better performance
        metrics_interval = 600  # Update every 10 minutes (600 seconds)
        metrics_update_count = 0
        
        # Very infrequent time series updates
        time_series_interval = 300  # Update time series every 5 minutes (300 seconds)
        last_time_series_update = 0
        
        # Run until the simulation is cancelled
        while True:
            # Longer sleep interval between checks
            yield delivery_state.env.timeout(5.0)  # Check every 5 seconds (was 2.0)
            
            # Update metrics at the specified interval
            metrics_update_count += 5  # Increment by 5 since we're waiting 5 seconds
            if metrics_update_count >= metrics_interval:
                metrics_update_count = 0
                
                # Call the metrics update function
                update_all_metrics()
                
                # Get the latest metrics for UI update
                metrics_json = export_metrics_for_frontend()
                
                # Emit to UI
                socketio.emit('metrics_update', metrics_json)
                logger.debug("Emitted metrics update")
            
            # Update time series less frequently
            if delivery_state.env.now - last_time_series_update >= time_series_interval:
                last_time_series_update = delivery_state.env.now
                
                # Update time series with the current time
                update_time_series(current_time=delivery_state.env.now)
                
                # Only update minimal metrics in background
                try:
                    # Just update basic order count
                    from .metrics.registry import update_metric
                    with delivery_state._orders_lock:
                        active_orders = sum(1 for order in delivery_state.orders.values()
                                      if order.get('status') not in ['completed', 'cancelled', 'failed', 'rejected'])
                    update_metric('active_orders', active_orders)
                except Exception as e:
                    pass
    
    except Exception as e:
        logger.error(f"Error in periodic metrics update: {e}")
        logger.error(traceback.format_exc())

def save_checkpoint(env_now, checkpoint_path):
    """Save simulation state checkpoint to file."""
    try:
        import json
        
        # Helper function to convert sets to lists recursively
        def convert_sets_to_lists(obj):
            if isinstance(obj, set):
                return list(obj)
            elif isinstance(obj, dict):
                return {k: convert_sets_to_lists(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [convert_sets_to_lists(item) for item in obj]
            else:
                return obj
        
        # Create data structure for checkpoint with sets converted to lists
        checkpoint_data = {
            'timestamp': datetime.now().isoformat(),
            'simulation_time': env_now,
            'speed': delivery_state.speed,
            'mode': delivery_state.simulation_mode,
            'metrics': convert_sets_to_lists(delivery_state.metrics),
            'total_orders': delivery_state.total_orders,
            'completed_orders': delivery_state.completed_orders
        }
        
        # Make sure directory exists
        import os
        os.makedirs(os.path.dirname(checkpoint_path), exist_ok=True)
        
        # Write checkpoint file
        with open(checkpoint_path, 'w') as f:
            json.dump(checkpoint_data, f)
            
        logger.info(f"Checkpoint saved at simulation time {env_now}")
        return True
    except Exception as e:
        logger.error(f"Error saving checkpoint: {e}")
        return False

def load_checkpoint(checkpoint_path):
    """Load simulation state from checkpoint file."""
    try:
        import json
        import os
        
        if not os.path.exists(checkpoint_path):
            logger.info("No checkpoint file found")
            return None
            
        with open(checkpoint_path, 'r') as f:
            checkpoint_data = json.load(f)
            
        logger.info(f"Loaded checkpoint from {checkpoint_data.get('timestamp')} at simulation time {checkpoint_data.get('simulation_time')}")
        return checkpoint_data
    except Exception as e:
        logger.error(f"Error loading checkpoint: {e}")
        return None

def check_rider_shifts(env):
    """SimPy process to periodically check for riders whose shifts have ended.
    
    This function runs as a background process and logs off riders whose shift time 
    has expired based on their specific rider type and shift pattern.
    
    Args:
        env: SimPy environment
        
    Yields:
        SimPy timeout events
    """
    logger.info("Starting rider shift check process")
    
    # Check every minute (60 seconds in simulation time)
    CHECK_INTERVAL = 60
    
    # Wait a bit before first check to let simulation initialize
    yield env.timeout(60)
    
    # Import the max daily distance constant for consistency
    from .rider.rider_lifecycle import MAX_DAILY_DISTANCE
    
    while delivery_state.is_running:
        try:
            # Get current simulation time
            from .utils import get_simpy_now_formatted, simpy_now_to_datetime
            current_time = simpy_now_to_datetime(env.now)
            current_time_str = current_time.strftime('%Y-%m-%d %H:%M:%S')
            
            # List of riders to log off
            riders_to_log_off = []
            
            # Check all riders
            with delivery_state._riders_lock:
                for rider_id, rider in delivery_state.riders.items():
                    # Skip riders who are already offline
                    if rider.get('status') == 'offline':
                        continue
                    
                    # Check if rider has exceeded daily distance limit
                    rider_stats = delivery_state.metrics['rider_stats'].get(rider_id, {})
                    total_distance = rider_stats.get('total_distance', 0)
                    if total_distance > MAX_DAILY_DISTANCE:
                        logger.info(f"Rider {rider_id} has traveled {total_distance:.2f}km, exceeding {MAX_DAILY_DISTANCE}km limit. Ending shift.")
                        riders_to_log_off.append(rider_id)
                        continue
                    
                    # Get shift end time
                    shift_end_time = rider.get('shift_end_time')
                    if not shift_end_time:
                        continue
                    
                    try:
                        end_time = datetime.strptime(shift_end_time, '%Y-%m-%d %H:%M:%S')
                        
                        # If shift has ended, add to the list of riders to log off
                        if current_time >= end_time:
                            riders_to_log_off.append(rider_id)
                            
                        # For riders in the middle of an order when their shift ends,
                        # give them a grace period to complete the current order
                        elif current_time >= end_time - timedelta(minutes=15) and rider.get('status') != 'available':
                            # Mark rider for upcoming shift end, but don't log off yet
                            if 'shift_ending_soon' not in rider:
                                rider['shift_ending_soon'] = True
                                logger.info(f"Rider {rider_id}'s shift ending in less than 15 minutes. No new orders will be assigned.")
                    except ValueError:
                        logger.warning(f"Invalid shift_end_time format for rider {rider_id}: {shift_end_time}")
            
            # Log off riders whose shifts have ended
            for rider_id in riders_to_log_off:
                rider = delivery_state.get_rider(rider_id)
                if rider and rider.get('status') != 'offline':
                    # Check if rider is in the middle of an order
                    if rider.get('status') != 'available' and rider.get('current_order'):
                        # If rider is delivering, let them complete their current order
                        if not rider.get('shift_extended_for_completion'):
                            # Extend shift by up to 30 minutes to complete current order
                            logger.info(f"Extending rider {rider_id}'s shift to complete current order {rider.get('current_order')}")
                            rider['shift_extended_for_completion'] = True
                            # Skip logging off this rider for now
                            continue
                    
                    # Log off the rider
                    rider_type = rider.get('type', 'unknown')
                    # Check if this was due to distance limit
                    rider_stats = delivery_state.metrics['rider_stats'].get(rider_id, {})
                    total_distance = rider_stats.get('total_distance', 0)
                    if total_distance > MAX_DAILY_DISTANCE:
                        logger.info(f"{rider_type.capitalize()} rider {rider_id}'s shift ended due to exceeding {MAX_DAILY_DISTANCE}km limit ({total_distance:.2f}km). Logging off.")
                    else:
                        logger.info(f"{rider_type.capitalize()} rider {rider_id}'s shift has ended. Logging off.")
                    log_off_rider(rider_id)
            
            if riders_to_log_off:
                # Update metrics after logging off riders
                update_metrics()
                logger.info(f"Logged off {len(riders_to_log_off)} riders whose shifts ended")
            
            # Wait for the next check interval
            yield env.timeout(CHECK_INTERVAL)
            
        except Exception as e:
            logger.error(f"Error checking rider shifts: {e}")
            logger.error(traceback.format_exc())
            # Wait a bit before trying again
            yield env.timeout(CHECK_INTERVAL)