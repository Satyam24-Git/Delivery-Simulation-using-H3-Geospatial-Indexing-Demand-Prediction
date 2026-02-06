# order.py

import logging
import json
from datetime import datetime, timedelta
from .socket_manager import socketio
from .delivery_state import delivery_state
from .rider.rider_lifecycle import create_new_rider
from .rider.rider_order_handling import rider_process
from .osrm import calculate_distance, get_route, find_nearest_rider as find_nearest_rider_base
from .osrm import gravity_based_assignment
from .darkstore import DARK_STORES
from .utils import update_metrics, simpy_now_to_datetime, get_simpy_now_formatted
from .hotspot import hotspot_manager
from .darkstore_queue import queue_manager
import sys
import traceback

logger = logging.getLogger(__name__)

def load_orders(filepath):
    """Load orders from JSON file."""
    try:
        with open(filepath, 'r') as f:
            orders = json.load(f)
        return orders
    except Exception as e:
        logger.error(f"Error loading orders: {e}")
        return []

def find_nearest_rider(order):
    """Find the nearest available rider for an order."""
    # Enhanced debugging: Detect environment for tracking differences
    is_headless = 'run_headless_simulation' in sys.argv[0] if len(sys.argv) > 0 else False
    env_type = "HEADLESS" if is_headless else "FRONTEND"
    
    # Check if it's a QC order
    qc_platforms = ['zepto', 'blinkit', 'instamart', 'swiggyinstamart']
    platform = order.get('platform', '').lower()
    # Normalize platform if it's swiggyinstamart
    if platform == 'swiggyinstamart':
        platform = 'instamart'
        # Update the order's platform for consistency
        order['platform'] = 'instamart'
    
    is_qc_order = platform in qc_platforms
    
    # Use gravity-based assignment in network mode
    is_network_mode = delivery_state.simulation_mode == "network"
    
    # Capture state for debugging
    available_riders = [
        {
            'id': rid, 
            'platform': r.get('platform'),
            'status': r.get('status'),
            'lat': r.get('current_lat'),
            'lng': r.get('current_lon')
        }
        for rid, r in delivery_state.riders.items() 
        if r['status'] == 'available'
    ]
    
    # Log decision context
    context = {
        'env_type': env_type,
        'order_id': order.get('id', 'unknown'),
        'order_platform': order.get('platform', 'unknown'),
        'is_qc_order': is_qc_order,
        'simulation_mode': delivery_state.simulation_mode,
        'total_riders': len(delivery_state.riders),
        'available_riders_count': len(available_riders),
        'sim_time': delivery_state.env.now if delivery_state.env else 0,
    }
    
    # Only log full rider details if there are fewer than 10 to avoid huge logs
    if len(available_riders) < 10:
        context['available_riders'] = available_riders
    
    logger.debug(f"RIDER_SELECTION_START: {json.dumps(context)}")
    
    if is_network_mode:
        # Use gravity-based assignment for all orders in network mode
        rider_id, distance = gravity_based_assignment(
            order['pickup_lat'], order['pickup_lng'],
            order['dropoff_lat'], order['dropoff_lng'],
            order['id'], order.get('platform', 'unknown'),
            platform_limited=False  # Platform restrictions not used in network mode
        )
        
        # Log the assignment result
        if rider_id:
            logger.info(f"Gravity-based assignment selected rider {rider_id} at distance {distance:.2f}km for order {order['id']}")
        else:
            logger.warning(f"Gravity-based assignment found no suitable rider for order {order['id']}")
            
        return rider_id
    
    # For fleet mode, continue using the existing logic
    if is_qc_order:
        # For QC orders, first determine the darkstore
        store_id = order.get('darkstore_id')
        if not store_id:
            # Find the darkstore based on pickup location
            for ds_id, store in DARK_STORES.items():
                distance = calculate_distance(
                    order['pickup_lat'], order['pickup_lng'],
                    store['lat'], store['lng']
                )
                if distance <= 0.1:  # Within 100m
                    store_id = ds_id
                    break
        
        if store_id and store_id in DARK_STORES:
            store = DARK_STORES[store_id]
            # In fleet mode, use the existing logic but ensure max_distance is small
            nearest_rider, _ = find_nearest_rider_base(
                store['lat'],
                store['lng'],
                max_distance=0.2,  # 200m maximum for fleet mode QC
                order_platform=order.get('platform', 'unknown'),
                platform_limited=True
            )
            
            # Log result
            logger.debug(f"RIDER_SELECTION_RESULT: QC order {order.get('id', 'unknown')} - " + 
                        f"found rider: {nearest_rider is not None}, rider_id: {nearest_rider}")
            
            return nearest_rider
        else:
            logger.error(f"No darkstore found for QC order {order['id']}")
            
            # Log failed result
            logger.debug(f"RIDER_SELECTION_RESULT: QC order {order.get('id', 'unknown')} - " + 
                        f"no darkstore found, cannot find rider")
            
            return None
    else:
        # For non-QC orders in fleet mode, use the existing logic
        nearest_rider, _ = find_nearest_rider_base(
            order['pickup_lat'],
            order['pickup_lng'],
            max_distance=5.0,  # Using tighter distance constraint
            order_platform=order.get('platform', 'unknown'),
            platform_limited=True  # Restrict platforms in fleet mode
        )
        
        # Log result
        logger.debug(f"RIDER_SELECTION_RESULT: Food order {order.get('id', 'unknown')} - " + 
                    f"found rider: {nearest_rider is not None}, rider_id: {nearest_rider}")
        
        return nearest_rider

def process_orders(orders):
    """Process orders for the current simulation mode."""
    env = delivery_state.env
    
    # Sort orders chronologically first to ensure proper sequencing
    orders.sort(key=lambda x: datetime.strptime(x['timestamp'], '%Y-%m-%d %H:%M:%S'))
    
    # Track simulation start time to map env.now to real timestamps
    sim_start_time = delivery_state.current_simulation_time
    
    for i, order in enumerate(orders):
        if not delivery_state.is_running:
            return

        # Calculate when this order should appear in simulation
        order_time = datetime.strptime(order['timestamp'], '%Y-%m-%d %H:%M:%S')
        
        # Calculate how much simulation time to wait until this order appears
        # For the first order, wait from simulation start time
        # For subsequent orders, wait from the previous order time
        seconds_to_wait = 0
        if i == 0:
            seconds_to_wait = max(0, (order_time - sim_start_time).total_seconds() / delivery_state.speed)
        else:
            prev_order_time = datetime.strptime(orders[i-1]['timestamp'], '%Y-%m-%d %H:%M:%S')
            seconds_to_wait = max(0, (order_time - prev_order_time).total_seconds() / delivery_state.speed)
        
        # Wait until it's time for this order to be created in the simulation
        if seconds_to_wait > 0:
            yield env.timeout(seconds_to_wait)
        
        # Now we're at the correct simulation time for this order to be created
        current_sim_time = sim_start_time + timedelta(seconds=env.now * delivery_state.speed)
        
        # Initialize order with the current simulation time as the timestamp
        order_id = f"O{i+1}"
        order['id'] = order_id
        order['status'] = 'active'
        order['assigned_to'] = None
        
        # Use the proper SimPy time utility functions as per time model documentation
        # Get the current SimPy time as formatted string
        simpy_now_formatted = get_simpy_now_formatted()
        
        # Make sure all timestamps are properly in sync with simulation time
        order['timestamp'] = simpy_now_formatted
        # Also set created_at to ensure consistency and compatibility with metrics
        order['created_at'] = simpy_now_formatted
        
        # Track order for hotspot analysis
        hotspot_manager.track_order(order)

        # Convert any datetime objects to strings
        for tkey in ['completion_time', 'assigned_at']:
            if tkey in order and isinstance(order[tkey], datetime):
                order[tkey] = order[tkey].strftime('%Y-%m-%d %H:%M:%S')

        # Store order in the system state
        delivery_state.orders[order_id] = order
        
        # Update metrics - SAFE HANDLING WITH METRICS
        with delivery_state._metrics_lock:
            # Update the metric in the metrics dictionary
            if 'total_orders' not in delivery_state.metrics:
                delivery_state.metrics['total_orders'] = 1
            else:
                delivery_state.metrics['total_orders'] += 1
                
            # Get the total_orders value from delivery_state attribute which was incremented in add_order
            try:
                # Just ensure the attribute exists - no need to increment it
                total_orders = delivery_state.total_orders
            except AttributeError:
                # If the attribute doesn't exist, create it from the metrics value
                delivery_state.total_orders = delivery_state.metrics['total_orders']

        # Update simulation time after order creation
        delivery_state.current_simulation_time = current_sim_time
        
        # Emit new_order event
        socketio.emit('new_order', {
            'order_id': order_id,
            'order': order
        })

        # IMMEDIATE ASSIGNMENT: Find and assign rider immediately without artificial delay
        nearest_rider = find_nearest_rider(order)

        if nearest_rider:
            # Use the current simulation time for assignment - no artificial delay
            # But get the ACTUAL current simulation time at this moment
            assign_sim_time = sim_start_time + timedelta(seconds=env.now * delivery_state.speed)
            
            # Assign the rider
            rider = delivery_state.riders[nearest_rider]
            rider['status'] = 'busy'
            rider['current_order'] = order['id']
            order['assigned_to'] = nearest_rider
            
            # Set assignment time - capturing the actual moment of assignment
            order['assigned_at'] = assign_sim_time.strftime('%Y-%m-%d %H:%M:%S')
            logger.info(f"Order {order_id} created at {order['timestamp']}, assigned at {order['assigned_at']}")
            
            # Remove rider from any darkstore queue they might be in
            for store_id, store in DARK_STORES.items():
                if store_id in queue_manager.queues:
                    queue = queue_manager.queues[store_id]
                    queue.remove_rider(nearest_rider)

            # Update simulation current time
            delivery_state.current_simulation_time = assign_sim_time
            
            socketio.emit('rider_update', {
                'rider_id': nearest_rider,
                'lat': rider['current_lat'],
                'lon': rider['current_lon'],
                'status': 'busy',
                'task': f'Assigned to order {order_id}',
                'phase': 'assigned',
                'current_order': order['id'],
                'assigned_at': order['assigned_at']
            })

            # Start SimPy process for rider handling this order - no delay
            env.process(rider_process(env, nearest_rider, order))
            update_metrics()
        else:
            logger.error(f"Could not assign order {order_id} to any rider")

    logger.info(f"Completed processing all orders in {delivery_state.simulation_mode} mode")
    
    # Wait for completion with optimized checking
    check_interval = max(0.1, 1.0 / delivery_state.speed)
    while delivery_state.is_running:
        active_riders = any(r['status'] == 'busy' for r in delivery_state.riders.values())
        all_completed = all(o['status'] == 'completed' for o in delivery_state.orders.values())
        if not active_riders and all_completed:
            logger.info(f"All orders completed in {delivery_state.simulation_mode} mode")
            break
        yield env.timeout(check_interval)

# Replace the existing get_upcoming_orders function with this enhanced version
def get_upcoming_orders(current_sim_time=None, future_time_threshold=None, max_count=10, near_lat=None, near_lon=None, max_distance=5.0):
    """
    Get orders that will appear in the next time period, optionally filtered by location.
    
    Args:
        current_sim_time: Current simulation time in seconds (optional, defaults to env.now)
        future_time_threshold: Future simulation time threshold in seconds (optional)
        max_count: Maximum number of orders to return
        near_lat: Latitude to search near (optional)
        near_lon: Longitude to search near (optional)
        max_distance: Maximum distance in km from the specified location (default 5km)
        
    Returns:
        List of upcoming orders, sorted by timestamp and optionally distance
    """
    try:
        # Only works if we have orders loaded
        if not delivery_state.orders:
            return []
            
        # Use provided simulation time or get it from the environment
        if current_sim_time is None:
            if delivery_state.env is None:
                logger.warning("SimPy environment not initialized, cannot get upcoming orders")
                return []
            current_sim_time = delivery_state.env.now
            
        # Calculate future time threshold if not provided
        if future_time_threshold is None:
            # Default look ahead 15 minutes (900 seconds)
            future_time_threshold = current_sim_time + 900
            
        # Convert sim time to datetime for comparison with order timestamps
        current_datetime = simpy_now_to_datetime(current_sim_time)
        future_datetime = simpy_now_to_datetime(future_time_threshold)
        
        if not current_datetime or not future_datetime:
            logger.error("Failed to convert simulation time to datetime")
            return []
            
        # Log time window for debugging
        logger.debug(f"Looking for upcoming orders between {current_datetime} and {future_datetime}")
        
        # Find orders that will appear in the next period
        upcoming_orders = []
        
        with delivery_state._orders_lock:
            for order_id, order in delivery_state.orders.items():
                # Skip orders that have already been assigned or completed
                if order.get('status') != 'active' or order.get('assigned_to'):
                    continue
                    
                # Parse order timestamp
                try:
                    timestamp = order.get('timestamp', order.get('creation_time'))
                    if not timestamp:
                        continue
                        
                    order_time = datetime.strptime(timestamp, '%Y-%m-%d %H:%M:%S')
                    
                    # Calculate order's simulation time for comparison
                    order_sim_time = (order_time - delivery_state.simulation_start_reference).total_seconds()
                    
                    # Check if order falls within our look-ahead window
                    if current_sim_time <= order_sim_time <= future_time_threshold:
                        # If location filtering is requested
                        if near_lat is not None and near_lon is not None:
                            # Check if order pickup is within the maximum distance
                            distance = calculate_distance(
                                near_lat, near_lon,
                                order['pickup_lat'], order['pickup_lng']
                            )
                            
                            if distance <= max_distance:
                                # Add distance to the order for sorting
                                order_copy = order.copy()
                                order_copy['distance'] = distance
                                upcoming_orders.append(order_copy)
                        else:
                            # No location filtering, add all orders in time window
                            upcoming_orders.append(order.copy())
                    
                except (ValueError, TypeError, KeyError) as e:
                    # Skip orders with invalid data
                    logger.debug(f"Invalid data in order {order_id} during upcoming orders search: {e}")
                    continue
        
        # If location filtering was applied, sort by distance and then time
        if near_lat is not None and near_lon is not None and upcoming_orders:
            # Sort by distance (closest first)
            upcoming_orders.sort(key=lambda x: x.get('distance', float('inf')))
        else:
            # Sort by timestamp (earliest first) to ensure deterministic order
            upcoming_orders.sort(key=lambda x: datetime.strptime(x.get('timestamp', x.get('creation_time', '2099-01-01 00:00:00')), '%Y-%m-%d %H:%M:%S'))
        
        # Limit to requested max count
        upcoming_orders = upcoming_orders[:max_count]
        
        logger.info(f"Found {len(upcoming_orders)} upcoming orders within time window" + 
                   (f" and {max_distance}km of location ({near_lat}, {near_lon})" if near_lat is not None else ""))
        
        return upcoming_orders
        
    except Exception as e:
        logger.error(f"Error getting upcoming orders: {e}")
        logger.error(traceback.format_exc())
        return []