# rider_order_handling.py

import logging
import random
import traceback
from datetime import datetime, timedelta
import time
from typing import Dict, List, Optional
from simpy.events import NORMAL, URGENT

# Internal imports
from .delivery_state import delivery_state
from .socket_manager import socketio
from .utils import (
    calculate_distance, 
    simpy_now_to_datetime, 
    get_simpy_now_formatted, 
    get_speed_multiplier, 
    BASE_SPEED,
    MAX_RIDER_SPEED
)
from .osrm import get_route
from .metrics import (
    track_empty_miles, 
    update_metrics, 
    update_metric
)
from .restaurant_clusters import restaurant_cluster_manager
from .darkstore import (
    DARK_STORES, 
    update_darkstore_rider_count,
    add_rider_to_queue
)
from .hotspot import hotspot_manager

# Import format_datetime from utils.py
from .utils import format_datetime

# Import only what's guaranteed to be available:
from .constants import (
    RIDER_STATES,
    PICKUP_TIME,
    DROPOFF_TIME,
    FOOD_PICKUP_MIN_WAIT,
    FOOD_PICKUP_MAX_WAIT,
    QC_PICKUP_WAIT,
    DROPOFF_MIN_WAIT,
    DROPOFF_MAX_WAIT,
    FOOD_RIDER_POST_DELIVERY_WAIT
)

logger = logging.getLogger(__name__)

def find_next_order_for_chaining(rider_id, rider):
    """
    Find a suitable next order for chaining based on proximity to rider's current location.
    
    Args:
        rider_id: ID of the rider
        rider: Rider data dictionary
        
    Returns:
        Order dictionary if a suitable order is found, None otherwise
    """
    try:
        # Check if rider's current position is available
        if 'current_lat' not in rider or 'current_lon' not in rider:
            return None
            
        rider_lat = rider['current_lat']
        rider_lon = rider['current_lon']
        
        # Get platform for platform-specific matching in fleet mode
        rider_platform = rider.get('platform', '')
        
        # Define search parameters
        MAX_SEARCH_DISTANCE = 3.0  # Maximum 3km search radius for order chaining
        FUTURE_TIME_WINDOW = 15 * 60  # Look for orders up to 15 minutes in the future (in simulation seconds)
        
        # Get current simulation time
        current_sim_time = delivery_state.env.now if delivery_state.env else 0
        
        # Time window to look for upcoming orders
        future_time_threshold = current_sim_time + FUTURE_TIME_WINDOW
        
        # Track closest appropriate order
        best_order = None
        best_distance = float('inf')
        
        with delivery_state._orders_lock:
            # Filter orders that are active and unassigned
            unassigned_orders = []
            for order_id, order in delivery_state.orders.items():
                # Only consider active, unassigned orders
                if order['status'] != 'active' or order.get('assigned_to'):
                    continue
                    
                # Check if this is an upcoming order in our time window
                order_timestamp_str = order.get('timestamp', order.get('creation_time'))
                if not order_timestamp_str:
                    continue
                
                try:
                    # Convert timestamp to simulation time
                    order_timestamp = datetime.strptime(order_timestamp_str, '%Y-%m-%d %H:%M:%S')
                    order_sim_time = (order_timestamp - delivery_state.simulation_start_reference).total_seconds()
                    
                    # Skip orders that are too far in the future
                    if order_sim_time > future_time_threshold:
                        continue
                    
                    # In fleet mode, match platform-specific orders only
                    if delivery_state.simulation_mode == "fleet" and rider_platform and rider_platform != order.get('platform', ''):
                        continue
                        
                    # Calculate distance to pickup location
                    distance = calculate_distance(
                        rider_lat, rider_lon,
                        order['pickup_lat'], order['pickup_lng']
                    )
                    
                    # Only consider orders within the maximum distance
                    if distance <= MAX_SEARCH_DISTANCE:
                        unassigned_orders.append((order_id, distance, order))
                        
                        # Update best order if this is closer
                        if distance < best_distance:
                            best_distance = distance
                            best_order = order
                
                except (ValueError, TypeError, KeyError) as e:
                    logger.debug(f"Error processing order {order_id} for chaining: {str(e)}")
                    continue
        
        if best_order:
            logger.info(f"Found order {best_order['id']} for chaining at distance {best_distance:.2f}km for rider {rider_id}")
            return best_order
            
        # If no order found in primary search, try using future orders if available
        # This implements predictive assignment by looking at orders that haven't entered the system yet
        try:
            # Check for future orders in the simulation
            # Assuming we have access to future orders data for prediction
            from .order import get_upcoming_orders
            
            upcoming_orders = get_upcoming_orders(
                current_sim_time, 
                future_time_threshold,
                max_count=5,  # Limit to top 5 upcoming orders
                near_lat=rider_lat,
                near_lon=rider_lon,
                max_distance=MAX_SEARCH_DISTANCE
            )
            
            if upcoming_orders:
                # Find the closest upcoming order
                closest_upcoming = min(upcoming_orders, key=lambda o: o.get('distance', float('inf')))
                logger.info(f"Found upcoming order {closest_upcoming['id']} for chaining at distance {closest_upcoming.get('distance', 'unknown')}km")
                return closest_upcoming
                
        except (ImportError, AttributeError) as e:
            # If get_upcoming_orders is not available, just continue without it
            logger.debug(f"Predictive assignment unavailable: {str(e)}")
        
        return None
    
    except Exception as e:
        logger.error(f"Error finding next order for chaining: {str(e)}")
        logger.error(traceback.format_exc())
        return None
    
def rider_process(env, rider_id, order):
    """Process for a rider handling an order."""
    try:
        # Import move_rider_to_location dynamically to avoid circular imports
        from rider.rider_movement import (
            move_rider_to_location,
            update_rider_stats,
            record_state_transition,
            calculate_rider_logged_time,
            calculate_order_earnings,
            update_rider_earnings,
            emit_rider_update
        )
        rider = delivery_state.riders[rider_id]
        
        # Check if order is an ID string or an object
        if isinstance(order, str):
            order_id = order
            order = delivery_state.orders.get(order_id)
            if not order:
                logger.error(f"Order {order_id} not found for rider {rider_id}")
                return
        else:
            order_id = order['id']
        
        original_darkstore = rider.get('locked_darkstore')  # Store the original darkstore ID
        
        # Reset any previous movement flags
        rider['moving_to_hotspot'] = False
        
        # If rider was locked to a darkstore and we're not in network mode, temporarily unlock them
        if rider.get('locked_darkstore') and delivery_state.simulation_mode != "network":
            store_id = rider['locked_darkstore']
            if store_id in DARK_STORES:
                DARK_STORES[store_id]['locked_riders'] = max(0, DARK_STORES[store_id].get('locked_riders', 1) - 1)
                update_darkstore_rider_count(store_id, DARK_STORES[store_id]['locked_riders'])
            rider['locked_darkstore'] = None

        # Calculate and log initial first mile distance
        initial_first_mile = calculate_distance(
            rider['current_lat'],
            rider['current_lon'],
            order['pickup_lat'],
            order['pickup_lng']
        )
        
        # FIXED: Added sanity check for first mile distance in network mode
        is_quick_commerce = order.get('platform', '').lower() in ['zepto', 'blinkit', 'instamart', 'swiggyinstamart']
        is_network_mode = delivery_state.simulation_mode == "network"
        
        if is_network_mode and not is_quick_commerce:
            if initial_first_mile > 5.0:
                # We should never have first mile > 5km in network mode for food orders
                logger.warning(f"SANITY CHECK FAILED: First mile distance {initial_first_mile:.2f}km exceeds 5km limit "
                            f"for food order {order_id} in network mode. Rider: {rider_id}")
                # Additional diagnostics
                logger.warning(f"Rider position: ({rider['current_lat']}, {rider['current_lon']}), "
                            f"Pickup position: ({order['pickup_lat']}, {order['pickup_lng']})")
            else:
                logger.info(f"SANITY CHECK PASSED: First mile distance {initial_first_mile:.2f}km is within 5km limit")
        
        logger.info(f"Starting first mile movement for order {order_id}. Distance: {initial_first_mile:.2f}km")
        
        # Update the distance_to_selected_rider metric
        from .metrics import update_metric
        update_metric('distance_to_nearest_rider', initial_first_mile)
        
        # Use SimPy time for assignment timestamp
        from .utils import get_simpy_now_formatted, simpy_now_to_datetime
        assignment_time = get_simpy_now_formatted()
        order['assigned_at'] = assignment_time
        
        # Store assignment timestamp for metrics
        assignment_timestamp = env.now
        update_rider_stats(rider_id, {'order_assignment_times': [assignment_timestamp]})
        
        # Update rider status to assigned and record state transition
        previous_state = rider.get('status', RIDER_STATES['AVAILABLE'])
        rider['status'] = 'moving_to_pickup'
        rider['phase'] = 'moving_to_pickup'
        rider['current_order'] = order_id
        record_state_transition(rider_id, previous_state, RIDER_STATES['ASSIGNED'])
        
        # Add moving to pickup timestamp
        order['moving_to_pickup_at'] = get_simpy_now_formatted()
        
        # Track the first mile distance for metrics
        order['first_mile_distance'] = initial_first_mile
        update_rider_stats(rider_id, {'first_mile_total': initial_first_mile, 'trips': 1})
        
        # Log the timestamp for debugging
        logger.info(f"Order {order_id} moving to pickup timestamp: {order['moving_to_pickup_at']}")
        
        socketio.emit('rider_update', {
            'rider_id': rider_id,
            'lat': rider['current_lat'],
            'lon': rider['current_lon'],
            'status': 'busy',
            'task': f'Moving to pickup for order {order_id}',
            'phase': 'moving_to_pickup',
            'current_order': order_id,
            'assigned_at': format_datetime(order.get('assigned_at')),
            'timestamp': order['moving_to_pickup_at'],
            'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
        })
        
        # Change state to enroute before moving to pickup
        record_state_transition(rider_id, RIDER_STATES['ASSIGNED'], RIDER_STATES['ENROUTE'])
        yield from move_rider_to_location(rider_id, order['pickup_lat'], order['pickup_lng'], order_id)
        
        # Set arrived at pickup timestamp
        order['arrived_at_pickup_at'] = get_simpy_now_formatted()
        # Add alias for network mode metrics
        order['pickup_arrived_at'] = order['arrived_at_pickup_at']
        
        # Log the timestamp for debugging
        logger.info(f"Order {order_id} arrived at pickup timestamp: {order['arrived_at_pickup_at']}")
        
        # Pickup
        rider['status'] = 'picking_up'
        rider['phase'] = 'picking_up'
        
        socketio.emit('rider_update', {
            'rider_id': rider_id,
            'lat': order['pickup_lat'],
            'lon': order['pickup_lng'],
            'status': 'busy',
            'task': f'Picking up order {order_id}',
            'phase': 'picking_up',
            'current_order': order_id,
            'assigned_at': format_datetime(order.get('assigned_at')),
            'timestamp': order['arrived_at_pickup_at'],
            'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
        })
        
        # Determine pickup wait time based on order type
        is_qc_order = order.get('platform', '').lower() in ['zepto', 'blinkit', 'instamart', 'quick_commerce']
        if is_qc_order:
            pickup_wait_time = QC_PICKUP_WAIT
            logger.info(f"QC Order {order_id} waiting {pickup_wait_time/60} minutes at pickup")
        else:
            # Food order - random wait time between min and max
            pickup_wait_time = random.uniform(FOOD_PICKUP_MIN_WAIT, FOOD_PICKUP_MAX_WAIT)
            logger.info(f"Food Order {order_id} waiting {pickup_wait_time/60:.1f} minutes at pickup")
        
        # Wait at pickup location
        yield env.timeout(pickup_wait_time)
        
        # Set pickup time using SimPy time
        order['pickup_time'] = get_simpy_now_formatted()
        order['picked_at'] = order['pickup_time']  # Add alias for frontend consistency
        # Add alias for network mode metrics
        order['pickup_completed_at'] = order['pickup_time']
        delivery_state.update_order(order_id, order)
        
        # Move to dropoff - transition to delivering state
        rider['status'] = 'moving_to_dropoff'
        rider['phase'] = 'moving_to_dropoff'
        record_state_transition(rider_id, RIDER_STATES['ENROUTE'], RIDER_STATES['DELIVERING'])
        
        # Calculate and track last mile distance
        last_mile_distance = calculate_distance(
            order['pickup_lat'],
            order['pickup_lng'],
            order['dropoff_lat'],
            order['dropoff_lng']
        )
        order['last_mile_distance'] = last_mile_distance
        update_rider_stats(rider_id, {'last_mile_total': last_mile_distance})
        
        # Move to dropoff
        yield from move_rider_to_location(rider_id, order['dropoff_lat'], order['dropoff_lng'], order_id)
        
        # Set arrived at dropoff timestamp
        order['arrived_at_dropoff_at'] = get_simpy_now_formatted()
        # Add alias for network mode metrics
        order['dropoff_arrived_at'] = order['arrived_at_dropoff_at']
        
        # Log the timestamp for debugging
        logger.info(f"Order {order_id} arrived at dropoff timestamp: {order['arrived_at_dropoff_at']}")
        
        # Check if rider has actually arrived at dropoff location
        current_distance = calculate_distance(
            rider['current_lat'],
            rider['current_lon'],
            order['dropoff_lat'],
            order['dropoff_lng']
        )
        
        if current_distance > 0.1:  # If rider is more than 100m away from dropoff
            logger.warning(f"Rider {rider_id} not at dropoff location for order {order_id}. Distance: {current_distance:.2f}km")
            # Move rider to exact dropoff location
            rider['current_lat'] = order['dropoff_lat']
            rider['current_lon'] = order['dropoff_lng']
            socketio.emit('rider_update', {
                'rider_id': rider_id,
                'lat': order['dropoff_lat'],
                'lon': order['dropoff_lng'],
                'status': 'busy',
                'task': f'Arrived at dropoff for order {order_id}',
                'phase': 'dropping_off',
                'current_order': order_id,
                'assigned_at': format_datetime(order.get('assigned_at')),
                'timestamp': order['arrived_at_dropoff_at'],
                'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
            })
        
        # Add dropoff time - wait at the dropoff location
        rider['status'] = 'dropping_off'
        rider['phase'] = 'dropping_off'
        
        # Send the dropping_off update if it wasn't sent in the distance check above
        if current_distance <= 0.1:
            socketio.emit('rider_update', {
                'rider_id': rider_id,
                'lat': rider['current_lat'],
                'lon': rider['current_lon'],
                'status': 'busy',
                'task': f'Dropping off order {order_id}',
                'phase': 'dropping_off',
                'current_order': order_id,
                'assigned_at': format_datetime(order.get('assigned_at')),
                'timestamp': order['arrived_at_dropoff_at'],
                'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
            })
        
        # Determine delivery wait time (2.5-3 minutes)
        delivery_wait_time = random.uniform(DROPOFF_MIN_WAIT, DROPOFF_MAX_WAIT)
        logger.info(f"Order {order_id} waiting {delivery_wait_time/60:.1f} minutes at dropoff before delivery")
        
        # Wait at dropoff location before marking delivered
        yield env.timeout(delivery_wait_time)
        
        # Set delivery timestamp
        order['delivery_time'] = get_simpy_now_formatted()
        order['delivered_at'] = order['delivery_time']  # Add alias for frontend consistency
        
        # Update delivery state
        delivery_state.update_order(order_id, order)
        
        # Emit update for delivery completed
        socketio.emit('rider_update', {
            'rider_id': rider_id,
            'lat': rider['current_lat'],
            'lon': rider['current_lon'],
            'status': 'busy',
            'task': f'Delivered order {order_id}, processing completion',
            'phase': 'completing',
            'current_order': order_id,
            'timestamp': order['delivery_time']
        })
        
        # IMPLEMENTATION: Order chaining/predictive assignment
        # Look for nearby upcoming orders before marking the current order as completed
        next_order = find_next_order_for_chaining(rider_id, rider)
        
        if next_order:
            # We found an order to chain - skip post-delivery wait
            logger.info(f"Chaining order {next_order['id']} for rider {rider_id} immediately after completing order {order_id}")
            
            # Complete the current order
            order['status'] = 'completed'
            order['completed_at'] = get_simpy_now_formatted()
            order['completion_time'] = order['completed_at']
            
            # Add flag to track if this order's completion has been counted
            if not order.get('completion_counted', False):
                # Increment the completed orders counter - SAFE HANDLING WITH METRICS
                with delivery_state._metrics_lock:
                    if 'completed_orders' not in delivery_state.metrics:
                        delivery_state.metrics['completed_orders'] = 1
                    else:
                        delivery_state.metrics['completed_orders'] += 1
                        
                    # Then try to update the attribute if it exists
                    try:
                        delivery_state.completed_orders += 1
                    except AttributeError:
                        # If the attribute doesn't exist, create it from the metrics value
                        delivery_state.completed_orders = delivery_state.metrics['completed_orders']
                
                # Mark this order as counted to prevent double counting
                order['completion_counted'] = True
            
            # Update the order in delivery state
            delivery_state.update_order(order_id, order)
            
            # Record state transition
            previous_state = rider.get('status', RIDER_STATES['DELIVERING'])
            rider['status'] = 'assigned'  # Directly assign rider to next order
            record_state_transition(rider_id, previous_state, RIDER_STATES['ASSIGNED'])
            
            # Calculate order earnings
            order_earnings = calculate_order_earnings(order)
            
            # Increment orders completed counter and update earnings
            if rider_id in delivery_state.metrics['rider_stats']:
                rider_stats = delivery_state.metrics['rider_stats'][rider_id]
                rider_stats['orders_completed'] += 1
                
                # Update rider earnings using the new safe function
                update_rider_earnings(rider_id, order_earnings)
                
                # Store the platform of this order for future reference
                order_platform = order.get('platform')
                if order_platform:
                    rider_stats['last_order_platform'] = order_platform
            
            # Emit order completion event
            socketio.emit('order_completed', {
                'order_id': order_id,
                'completion_time': order['completion_time'],
                'first_mile_distance': order.get('first_mile_distance', 0),
                'last_mile_distance': order.get('last_mile_distance', 0),
                'total_distance': order.get('total_distance', 0),
                'earnings': order_earnings,
                'platform': order.get('platform', 'unknown'),
                'timestamp': order.get('timestamp', order.get('creation_time')),
                'creation_time': order.get('creation_time'),
                'assigned_at': order.get('assigned_at'),
                'moving_to_pickup_at': order.get('moving_to_pickup_at'),
                'arrived_at_pickup_at': order.get('arrived_at_pickup_at'),
                'pickup_time': order.get('pickup_time'),
                'picked_at': order.get('picked_at'),
                'moving_to_dropoff_at': order.get('moving_to_dropoff_at'),
                'arrived_at_dropoff_at': order.get('arrived_at_dropoff_at'),
                'delivery_time': order.get('delivery_time'),
                'delivered_at': order.get('delivered_at')
            })
            
            # Start rider process for the next order immediately
            env.process(rider_process(env, rider_id, next_order['id']))
            
            # Update metrics
            update_metrics()
            
            # Exit this process (the new rider_process will handle the next order)
            return
        
        # Wait additional time to mark as completed (equal to delivery wait time)
        logger.info(f"Order {order_id} waiting {delivery_wait_time/60:.1f} minutes after delivery for completion")
        yield env.timeout(delivery_wait_time)
        
        # Complete delivery and return to available state
        previous_state = rider.get('status', RIDER_STATES['DELIVERING'])
        rider['status'] = 'available'  # Reset status to available before post-delivery logic
        rider['current_order'] = None
        rider['moving_to_hotspot'] = False
        order['status'] = 'completed'
        
        # Log platform for debugging
        order_platform = order.get('platform', 'Unknown')
        logger.debug(f"Completed order {order_id} with platform: {order_platform}")
        
        # Add flag to track if this order's completion has been counted
        if not order.get('completion_counted', False):
            # Increment the completed orders counter - SAFE HANDLING WITH METRICS
            with delivery_state._metrics_lock:
                # First increment the metric in the metrics dictionary
                if 'completed_orders' not in delivery_state.metrics:
                    delivery_state.metrics['completed_orders'] = 1
                else:
                    delivery_state.metrics['completed_orders'] += 1
                    
                # Then try to update the attribute if it exists
                try:
                    delivery_state.completed_orders += 1
                except AttributeError:
                    # If the attribute doesn't exist, create it from the metrics value
                    delivery_state.completed_orders = delivery_state.metrics['completed_orders']
            
            # Mark this order as counted to prevent double counting
            order['completion_counted'] = True
        
        # Update the order in delivery state 
        delivery_state.update_order(order_id, order)
        
        record_state_transition(rider_id, previous_state, RIDER_STATES['AVAILABLE'])
        
        # Set completion time using SimPy time
        current_time = get_simpy_now_formatted()
        order['completed_at'] = current_time  # Add alias for network mode metrics
        order['completion_time'] = current_time  # This marks final completion of the order
        
        # Record completion timestamp for metrics
        completion_timestamp = env.now
        update_rider_stats(rider_id, {'order_completion_times': [completion_timestamp]})
        
        # Record wait time until next action
        rider_stats = delivery_state.metrics['rider_stats'].get(rider_id, {})
        last_assignment = max(rider_stats.get('order_assignment_times', [0]))
        if last_assignment > 0:
            wait_time = completion_timestamp - last_assignment
            update_rider_stats(rider_id, {'wait_until_next_action': [wait_time]})
        
        # Validate timestamp sequence
        from .utils import validate_timestamp_sequence, ensure_required_timestamps
        
        # First ensure all required timestamps exist
        order = ensure_required_timestamps(order)
        
        # Then validate the sequence
        is_valid, error_message = validate_timestamp_sequence(order)
        if not is_valid:
            logger.warning(f"Order {order_id} has invalid timestamp sequence: {error_message}")
            # Try to fix the timestamps
            order = ensure_required_timestamps(order)
            # Check again
            is_valid, error_message = validate_timestamp_sequence(order)
            if not is_valid:
                logger.error(f"Failed to fix invalid timestamp sequence for order {order_id}: {error_message}")
        
        # Update order in delivery state
        delivery_state.update_order(order_id, order)
        
        # Calculate order earnings
        order_earnings = calculate_order_earnings(order)
        
        # Increment orders completed counter, track last order platform, and update earnings
        if rider_id in delivery_state.metrics['rider_stats']:
            rider_stats = delivery_state.metrics['rider_stats'][rider_id]
            rider_stats['orders_completed'] += 1
            
            # Update rider earnings using the new safe function
            update_rider_earnings(rider_id, order_earnings)
            
            # Store the platform of this order for future reference
            order_platform = order.get('platform')
            if order_platform:
                rider_stats['last_order_platform'] = order_platform
                # In network mode, this helps identify QC vs non-QC riders for future assignments
                if delivery_state.simulation_mode == "network":
                    logger.info(f"Rider {rider_id} last completed a {order_platform} order")
        
        # Emit order completion event
        socketio.emit('order_completed', {
            'order_id': order_id,
            'completion_time': order['completion_time'],  # Already formatted by get_simpy_now_formatted
            'first_mile_distance': order.get('first_mile_distance', 0),
            'last_mile_distance': order.get('last_mile_distance', 0),
            'total_distance': order.get('total_distance', 0),
            'earnings': order_earnings,  # Use the calculated earnings value
            'platform': order.get('platform', 'unknown'),
            # Include all timestamps to ensure frontend has complete data
            'timestamp': order.get('timestamp', order.get('creation_time')),
            'creation_time': order.get('creation_time'),
            'assigned_at': order.get('assigned_at'),
            'moving_to_pickup_at': order.get('moving_to_pickup_at'),
            'arrived_at_pickup_at': order.get('arrived_at_pickup_at'),
            'pickup_time': order.get('pickup_time'),
            'picked_at': order.get('picked_at'),
            'moving_to_dropoff_at': order.get('moving_to_dropoff_at'),
            'arrived_at_dropoff_at': order.get('arrived_at_dropoff_at'),
            'delivery_time': order.get('delivery_time'),
            'delivered_at': order.get('delivered_at')
        })
        
        # Update metrics
        update_metrics()
        
        # Post-delivery repositioning
        if delivery_state.simulation_mode == "network":
            # IMPLEMENTATION: Dynamic wait times based on predicted order density
            # Instead of using a fixed wait time, calculate wait time based on predicted order demand
            
            # Import get_upcoming_orders function for predictive assignment
            from .order import get_upcoming_orders
            
            # Use smaller time window for more precise prediction
            FUTURE_WINDOW = 15 * 60  # 15 minutes in seconds
            SEARCH_RADIUS = 3.0  # 3km radius for order search
            
            # Get upcoming orders near the current location
            upcoming_orders = get_upcoming_orders(
                current_sim_time=env.now,
                future_time_threshold=env.now + FUTURE_WINDOW,
                max_count=10,
                near_lat=rider['current_lat'],
                near_lon=rider['current_lon'],
                max_distance=SEARCH_RADIUS
            )
            
            # Calculate dynamic wait time based on predicted order density
            dynamic_wait_time = 5 * 60  # Default 5 minutes
            
            if upcoming_orders:
                # Calculate average time to first order
                if len(upcoming_orders) >= 1:
                    # Calculate wait time to the closest upcoming order
                    first_order = upcoming_orders[0]  # Already sorted by distance
                    
                    # Extract timestamp
                    order_timestamp = first_order.get('timestamp', first_order.get('creation_time'))
                    if order_timestamp:
                        try:
                            order_time = datetime.strptime(order_timestamp, '%Y-%m-%d %H:%M:%S')
                            order_sim_time = (order_time - delivery_state.simulation_start_reference).total_seconds()
                            
                            # Calculate wait time with minimum floor
                            wait_time_to_order = max(60, order_sim_time - env.now)  # At least 1 minute wait
                            
                            # Cap at 5 minutes maximum
                            dynamic_wait_time = min(wait_time_to_order, 5 * 60)
                            
                            logger.info(f"Dynamic wait time for rider {rider_id}: {dynamic_wait_time/60:.1f} minutes based on upcoming order timing")
                        except (ValueError, TypeError) as e:
                            # Fallback to default if parsing fails
                            dynamic_wait_time = 3 * 60  # 3 minutes default
                            logger.warning(f"Error calculating dynamic wait time: {e}, using default 3 minutes")
                    else:
                        # Shorter wait when orders exist but can't determine exact timing
                        dynamic_wait_time = 2 * 60  # 2 minutes
                else:
                    # No upcoming orders, use default wait time
                    dynamic_wait_time = 5 * 60  # 5 minutes
            else:
                # No upcoming orders found in this area
                # Use shorter wait time when no orders expected
                dynamic_wait_time = 3 * 60  # 3 minutes (reduced from 5 minutes)
            
            # Set rider status to waiting and update UI
            rider['status'] = 'waiting'
            rider['phase'] = 'post_delivery_wait'
            rider['wait_start_time'] = env.now  # Track when waiting started
            
            # Emit update for UI
            socketio.emit('rider_update', {
                'rider_id': rider_id,
                'lat': rider['current_lat'],
                'lon': rider['current_lon'],
                'status': 'waiting',
                'task': f'Waiting for orders after delivery for {dynamic_wait_time/60:.1f} minutes',
                'phase': 'post_delivery_wait',
                'timestamp': get_simpy_now_formatted(),
                'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
            })
            
            logger.info(f"Network mode: Rider {rider_id} waiting {dynamic_wait_time/60:.1f} minutes for food order after delivery")
            
            # Wait for the dynamically determined time - using SimPy timeout for simulation time
            yield env.timeout(dynamic_wait_time)
        elif delivery_state.simulation_mode == "fleet" and original_darkstore:
            # In fleet mode, QC riders return to their original darkstore
            if original_darkstore in DARK_STORES:
                logger.info(f"Fleet mode: Moving QC rider {rider_id} back to darkstore {original_darkstore}")
                
                store = DARK_STORES[original_darkstore]
                rider['status'] = 'returning'
                rider['movement_type'] = 'returning_to_darkstore'
                
                yield from move_rider_to_location(
                    rider_id,
                    store['lat'],
                    store['lng']
                )
                
                # Lock rider to darkstore
                rider['locked_darkstore'] = original_darkstore
                rider['status'] = 'waiting'
                
                if 'locked_riders' not in store:
                    store['locked_riders'] = 0
                store['locked_riders'] += 1
                
                update_darkstore_rider_count(original_darkstore, store['locked_riders'])
                
                logger.info(f"Rider {rider_id} has returned to darkstore {original_darkstore}")
                
                # Emit update
                socketio.emit('rider_update', {
                    'rider_id': rider_id,
                    'lat': rider['current_lat'],
                    'lon': rider['current_lon'],
                    'status': 'waiting',
                    'task': f'Waiting at darkstore {original_darkstore}',
                    'phase': 'waiting_at_darkstore',
                    'locked_darkstore': original_darkstore,
                    'timestamp': get_simpy_now_formatted(),
                    'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
                })
        # Add a new branch for food riders in fleet mode
        elif delivery_state.simulation_mode == "fleet" and not original_darkstore:
            # Check if this is a food platform rider (not QC)
            qc_platforms = ['zepto', 'blinkit', 'instamart', 'quick_commerce']
            rider_platform = rider.get('platform', '').lower()
            is_food_rider = rider_platform not in qc_platforms
            
            if is_food_rider:
                # Food rider in fleet mode - implement post-delivery wait
                logger.info(f"Fleet mode: Food rider {rider_id} waiting {FOOD_RIDER_POST_DELIVERY_WAIT/60} minutes after delivery")
                
                rider['status'] = 'waiting'
                rider['phase'] = 'post_delivery_wait'
                
                # Emit update for UI
                socketio.emit('rider_update', {
                    'rider_id': rider_id,
                    'lat': rider['current_lat'],
                    'lon': rider['current_lon'],
                    'status': 'waiting',
                    'task': f'Waiting after delivery for {FOOD_RIDER_POST_DELIVERY_WAIT/60} minutes',
                    'phase': 'post_delivery_wait',
                    'timestamp': get_simpy_now_formatted(),
                    'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
                })
                
                # Wait for specified time
                yield env.timeout(FOOD_RIDER_POST_DELIVERY_WAIT)
                
                # After waiting, reposition to restaurant cluster
                rider['status'] = 'repositioning'
                rider['phase'] = 'repositioning'
                rider['movement_type'] = 'repositioning_to_restaurant_cluster'
                
                # Find best restaurant hotspot
                target_lat, target_lng = restaurant_cluster_manager.get_restaurant_hotspot(
                    rider['current_lat'], 
                    rider['current_lon'],
                    k_ring=5  # Search in a 5-cell radius
                )
                
                # Emit update before starting movement
                socketio.emit('rider_update', {
                    'rider_id': rider_id,
                    'lat': rider['current_lat'],
                    'lon': rider['current_lon'],
                    'status': 'repositioning',
                    'task': 'Moving to restaurant cluster',
                    'phase': 'repositioning',
                    'timestamp': get_simpy_now_formatted(),
                    'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
                })
                
                # Move to target location
                try:
                    result = yield from move_rider_to_location(
                        rider_id,
                        target_lat,
                        target_lng
                    )
                    
                    # Handle return value - move_rider_to_location may return None or (time, distance)
                    if result:
                        movement_time, distance = result
                        # Track this as empty miles for metrics
                        from .metrics import track_empty_miles
                        track_empty_miles(rider_id, distance, movement_type='repositioning_to_restaurant_cluster')
                        
                        logger.info(f"Food rider {rider_id} repositioned to restaurant cluster, traveled {distance:.2f}km in {movement_time:.2f}s")
                    else:
                        logger.info(f"Food rider {rider_id} repositioned to restaurant cluster (no distance data available)")
                except Exception as e:
                    logger.error(f"Error during food rider repositioning: {e}")
                
                # Update rider state after repositioning
                rider['status'] = 'available'
                rider['phase'] = 'available'
                rider['movement_type'] = None

        # Final status update to ensure UI is consistent
        if rider['status'] not in ['waiting']:
            # Only set to available if not already in a waiting state
            rider['status'] = 'available'
            
            # Send final status update
            socketio.emit('rider_update', {
                'rider_id': rider_id,
                'lat': rider['current_lat'],
                'lon': rider['current_lon'],
                'status': rider['status'],
                'task': 'Available for orders',
                'phase': 'available',
                'timestamp': get_simpy_now_formatted(),
                'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
            })
        
        # Update metrics
        update_metrics()
        
    except Exception as e:
        logger.error(f"Error in rider_process: {str(e)}")
        logger.error(traceback.format_exc())
        
        # Reset rider to available state if there was an error
        try:
            with delivery_state._riders_lock:
                if rider_id in delivery_state.riders:
                    rider = delivery_state.riders[rider_id]
                    rider['status'] = 'available'
                    rider['current_order'] = None
                    rider['moving_to_hotspot'] = False
                    
                    socketio.emit('rider_update', {
                        'rider_id': rider_id,
                        'lat': rider['current_lat'],
                        'lon': rider['current_lon'],
                        'status': 'available',
                        'task': 'Error recovery - available for orders',
                        'phase': 'available',
                        'timestamp': get_simpy_now_formatted(),
                        'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
                    })
        except Exception as recovery_error:
            logger.error(f"Error recovering rider after failure: {recovery_error}")