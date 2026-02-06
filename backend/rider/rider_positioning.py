import logging
import traceback
from datetime import datetime
import h3
import numpy as np

from ..delivery_state import delivery_state
from ..socket_manager import socketio
from ..utils import calculate_distance, get_simpy_now_formatted
from ..darkstore import DARK_STORES, update_darkstore_rider_count
from .constants import RIDER_STATES
from .utils import sim_random
from .rider_movement import move_rider_to_location, record_state_transition

logger = logging.getLogger(__name__)

# =====================================================
# RIDER POSITIONING CONFIGURATION PARAMETERS
# =====================================================
# These parameters control how riders are positioned in network mode
# You can modify these values to adjust the positioning behavior

# Repositioning distance parameters
NEARBY_RADIUS = 2.5  # Radius to check for immediate nearby orders (km)
SEARCH_RADIUS = 7.0  # Maximum radius to search for future orders (km)
MAX_REPOSITION_DISTANCE = 3.0  # Maximum distance to reposition a rider (km)

# Clustering parameters
HOT_HUB_RADIUS = 1.0  # Radius for clustering orders into hubs (km)
MIN_EXPECTED_ORDERS = 8  # Minimum expected orders to justify movement
STRONG_HOTSPOT_THRESHOLD = 15.0  # Score threshold for a hotspot strong enough to override darkstore preference

# Economic parameters
EMPTY_MILE_COST = 15.0  # Cost per empty mile in earnings units
MIN_VALUE_RATIO = 1.8  # Minimum value-to-cost ratio to justify movement
RECENTLY_ACTIVE_THRESHOLD = 5 * 60  # Threshold for considering a rider recently active (seconds)
RECENTLY_ACTIVE_VALUE_MULTIPLIER = 1.3  # Higher threshold for recently active riders

# Time window parameters
FUTURE_WINDOW = 40 * 60  # Window for future order prediction (seconds)
IMMEDIATE_WINDOW = 15 * 60  # Window for immediate order check (seconds)

# Post-delivery wait parameters
BASE_WAIT_TIME = 3 * 60  # Default wait time after delivery (3 minutes)
MIN_WAIT_TIME = 30  # Minimum wait time (30 seconds)
MAX_WAIT_TIME = 5 * 60  # Maximum wait time (5 minutes)
POST_DELIVERY_SEARCH_RADIUS = 4.0  # Radius to search for upcoming orders after delivery

# Darkstore bias parameters
# These directly control the weightage given to darkstores
DARKSTORE_BASE_SCORE_MULTIPLIER = 40.0  # Base multiplier for darkstore scores (increased from 25.0)
DARKSTORE_BIAS_WEIGHTS = {
    'global_demand': 0.5,  # Weight for global QC:food order ratio
    'upcoming_orders': 0.5  # Weight for upcoming QC:food order ratio
}
DARKSTORE_MAX_BIAS_BOOST = 5.0  # Maximum boost factor applied to darkstore scores (increased from 4.0)
DARKSTORE_DISTANCE_DISCOUNT = 0.5  # Distance discount factor for darkstores (smaller means distance matters less)
DESIRED_RIDERS_PER_DARKSTORE = {
    'low_volume': 2,   # Minimum riders for low-volume darkstores (increased from 1)
    'medium_volume': 3, # Desired riders for medium-volume darkstores
    'high_volume': 5   # Maximum riders for high-volume darkstores
}

def handle_post_delivery_network_mode(env, rider_id):
    """
    Handle post-delivery behavior for network mode.
    
    This function implements the network mode post-delivery logic:
    1. Calculate dynamic wait time based on predicted order density
    2. Wait for the calculated time
    3. Call enhanced_proactive_positioning if rider is still available
    
    Args:
        env: SimPy environment
        rider_id: ID of the rider
        
    Yields:
        SimPy timeout events during waiting period
    """
    try:
        from ..delivery_state import delivery_state
        from ..socket_manager import socketio
        from ..utils import calculate_distance, get_simpy_now_formatted
        from ..order import get_upcoming_orders
        from ..hotspot import hotspot_manager
        from .utils import sim_random
        
        # Get rider data
        rider = delivery_state.get_rider(rider_id)
        if not rider:
            logger.error(f"Cannot handle post-delivery for rider {rider_id}: rider not found")
            return
        
        logger.info(f"Handling network mode post-delivery for rider {rider_id}")
        
        # Get upcoming orders near the current location
        upcoming_orders = get_upcoming_orders(
            current_sim_time=env.now,
            future_time_threshold=env.now + FUTURE_WINDOW,
            max_count=15,  # Look at more orders for better prediction
            near_lat=rider['current_lat'],
            near_lon=rider['current_lon'],
            max_distance=POST_DELIVERY_SEARCH_RADIUS
        )
        
        # Get local hotspot score from hotspot manager to assess area activity
        hex_id = h3.latlng_to_cell(rider['current_lat'], rider['current_lon'], 8)
        predicted_hotspots = hotspot_manager.predict_hotspots()
        area_hotspot_score = predicted_hotspots.get(hex_id, 0)
        
        # Normalize the hotspot score to a 0-1 range for calculations
        if area_hotspot_score > 0:
            # Cap at a reasonable maximum value to normalize
            area_hotspot_score = min(area_hotspot_score / 10.0, 1.0)
        
        # Calculate dynamic wait time based on predicted order density
        dynamic_wait_time = BASE_WAIT_TIME  # Default wait time
        
        if upcoming_orders:
            # Calculate times to upcoming orders, weighted by distance
            weighted_wait_times = []
            closest_order_distance = float('inf')
            
            for upcoming_order in upcoming_orders:
                order_timestamp = upcoming_order.get('timestamp', upcoming_order.get('creation_time'))
                if order_timestamp:
                    try:
                        order_time = datetime.strptime(order_timestamp, '%Y-%m-%d %H:%M:%S')
                        order_sim_time = (order_time - delivery_state.simulation_start_reference).total_seconds()
                        
                        # Calculate wait time with minimum floor
                        wait_time_to_order = max(0, order_sim_time - env.now)
                        
                        # Only include orders that will appear within our future window
                        if wait_time_to_order <= FUTURE_WINDOW:
                            # Calculate distance to order pickup
                            distance = calculate_distance(
                                rider['current_lat'], rider['current_lon'],
                                upcoming_order['pickup_lat'], upcoming_order['pickup_lng']
                            )
                            
                            # Track closest order for special case handling
                            closest_order_distance = min(closest_order_distance, distance)
                            
                            # Weight the wait time by distance - closer orders get higher priority
                            if distance <= POST_DELIVERY_SEARCH_RADIUS:
                                # Create a proximity score - closer orders have higher scores
                                proximity_score = 1.0 - (distance / POST_DELIVERY_SEARCH_RADIUS)
                                
                                # Orders very close (< 500m) get highest priority
                                if distance < 0.5:
                                    proximity_score = 1.0
                                
                                # Add tuple of (wait_time, distance, proximity_score)
                                weighted_wait_times.append((wait_time_to_order, distance, proximity_score))
                    except (ValueError, TypeError) as e:
                        logger.debug(f"Error calculating wait time for upcoming order: {e}")
            
            # If we have weighted wait times, use them for calculation
            if weighted_wait_times:
                # Sort by wait time first (ascending)
                weighted_wait_times.sort(key=lambda x: x[0])
                
                # Take the top 5 earliest orders
                considered_orders = weighted_wait_times[:5]
                
                # Calculate a weighted average wait time, giving more weight to closer orders
                if considered_orders:
                    total_weighted_time = 0
                    total_weight = 0
                    
                    for wait_time, distance, proximity_score in considered_orders:
                        # Weight is primarily based on proximity, with a bias for earlier orders
                        weight = proximity_score * (1 + (1.0 / max(1, wait_time/60)))  # Add time bias
                        total_weighted_time += wait_time * weight
                        total_weight += weight
                    
                    if total_weight > 0:
                        avg_wait_time = total_weighted_time / total_weight
                        
                        # Add a small random factor for variety
                        random_factor = sim_random.get_float(0.85, 1.15)  # +/- 15% variability
                        
                        # Calculate final wait time
                        dynamic_wait_time = max(MIN_WAIT_TIME, min(avg_wait_time * random_factor, MAX_WAIT_TIME))
                        
                        # If there's a very close order (<500m), reduce wait time further
                        if closest_order_distance < 0.5:
                            dynamic_wait_time = max(MIN_WAIT_TIME, dynamic_wait_time * 0.7)  # 30% reduction
                        
                        logger.info(f"Dynamic wait time for rider {rider_id}: {dynamic_wait_time/60:.1f} minutes based on proximity-weighted calculations")
                    else:
                        # Fallback to simple area-based adjustment
                        dynamic_wait_time = BASE_WAIT_TIME * (1.0 - (area_hotspot_score * 0.5))
                        logger.info(f"Using area-adjusted default wait time: {dynamic_wait_time/60:.1f} minutes (hotspot score: {area_hotspot_score:.2f})")
                else:
                    # Fallback to simple area-based adjustment
                    dynamic_wait_time = BASE_WAIT_TIME * (1.0 - (area_hotspot_score * 0.5))
                    logger.info(f"Using area-adjusted default wait time: {dynamic_wait_time/60:.1f} minutes (hotspot score: {area_hotspot_score:.2f})")
            else:
                # No valid weighted wait times, adjust based on hotspot score
                area_factor = max(0.5, 1.0 - (area_hotspot_score * 0.5))
                dynamic_wait_time = BASE_WAIT_TIME * area_factor
                logger.info(f"Using area-adjusted wait time: {dynamic_wait_time/60:.1f} minutes (area factor: {area_factor:.2f})")
        else:
            # No upcoming orders found in this area
            # Use shorter wait time when no orders expected, but consider the hotspot score
            # If area has high hotspot score, wait a bit longer despite no current orders
            area_factor = max(0.4, 0.8 + (area_hotspot_score * 0.4))
            dynamic_wait_time = BASE_WAIT_TIME * area_factor
            logger.info(f"No upcoming orders. Wait time: {dynamic_wait_time/60:.1f} minutes (area factor: {area_factor:.2f})")
        
        # Ensure wait time is within allowed range
        dynamic_wait_time = max(MIN_WAIT_TIME, min(dynamic_wait_time, MAX_WAIT_TIME))
        
        # Set rider status to waiting and update UI
        rider['status'] = 'waiting'
        rider['phase'] = 'post_delivery_wait'
        rider['wait_start_time'] = env.now  # Track when waiting started
        rider['wait_end_time'] = env.now + dynamic_wait_time  # Track when waiting will end
        
        # Record wait time for metrics analysis
        if rider_id in delivery_state.metrics['rider_stats']:
            if 'dynamic_wait_times' not in delivery_state.metrics['rider_stats'][rider_id]:
                delivery_state.metrics['rider_stats'][rider_id]['dynamic_wait_times'] = []
            delivery_state.metrics['rider_stats'][rider_id]['dynamic_wait_times'].append({
                'time': env.now,
                'duration': dynamic_wait_time,
                'location': (rider['current_lat'], rider['current_lon']),
                'upcoming_order_count': len(upcoming_orders) if upcoming_orders else 0,
                'hotspot_score': area_hotspot_score
            })
        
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
        
        # After waiting, check for proactive positioning if no order was assigned during wait
        rider = delivery_state.get_rider(rider_id)  # Refresh rider data
        if rider and (rider['status'] == 'waiting' or rider['status'] == 'available'):
            # Start proactive positioning process - this doesn't wait for completion
            env.process(enhanced_proactive_positioning(env, rider_id))
            
    except Exception as e:
        logger.error(f"Error in handle_post_delivery_network_mode: {str(e)}")
        logger.error(traceback.format_exc())
        
        # Reset rider to available state if there was an error
        try:
            rider = delivery_state.get_rider(rider_id)
            if rider:
                rider['status'] = 'available'
                rider['phase'] = 'available'
                
                # Update UI
                socketio.emit('rider_update', {
                    'rider_id': rider_id,
                    'lat': rider['current_lat'],
                    'lon': rider['current_lon'],
                    'status': 'available',
                    'task': 'Available for orders',
                    'phase': 'available',
                    'timestamp': get_simpy_now_formatted(),
                    'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
                })
        except Exception as reset_error:
            logger.error(f"Error resetting rider state after post-delivery handling error: {reset_error}")

def calculate_darkstore_bias(rider_id, qc_order_count, food_order_count, nearby_future_orders):
    """
    Calculate a bias factor for darkstores based on order mix.
    
    Args:
        rider_id: The rider to calculate bias for
        qc_order_count: Count of QC orders in system
        food_order_count: Count of food orders in system
        nearby_future_orders: List of upcoming orders
        
    Returns:
        float: A bias factor for darkstore scores
    """
    # Check overall system demand for QC vs food
    global_qc_ratio = qc_order_count / max(1, qc_order_count + food_order_count)
    
    # Look at future order mix in the current window
    upcoming_qc_count = sum(1 for o in nearby_future_orders if o['is_qc'])
    upcoming_food_count = len(nearby_future_orders) - upcoming_qc_count
    upcoming_qc_ratio = upcoming_qc_count / max(1, len(nearby_future_orders))
    
    # Combine these factors with configurable weights
    combined_qc_bias = (
        global_qc_ratio * DARKSTORE_BIAS_WEIGHTS['global_demand'] + 
        upcoming_qc_ratio * DARKSTORE_BIAS_WEIGHTS['upcoming_orders']
    )
    
    # Scale the bias to a useful range, cap at max boost
    bias_factor = min(1.0 + combined_qc_bias, DARKSTORE_MAX_BIAS_BOOST)
    
    logger.info(f"Rider {rider_id} QC bias calculation: {combined_qc_bias:.2f} " 
               f"(global: {global_qc_ratio:.2f}, "
               f"upcoming: {upcoming_qc_ratio:.2f}) → bias factor: {bias_factor:.2f}")
    
    return bias_factor

def score_darkstore(store_id, store, rider, current_lat, current_lon):
    """
    Calculate a score for a darkstore based on multiple factors.
    
    Args:
        store_id: ID of the darkstore
        store: Darkstore data
        rider: Rider data
        current_lat: Rider's current latitude
        current_lon: Rider's current longitude
        
    Returns:
        dict: Score data for the darkstore
    """
    dist = calculate_distance(
        current_lat, current_lon,
        store['lat'], store['lng']
    )
    
    # Skip if too far
    if dist > MAX_REPOSITION_DISTANCE * 1.5:  # Increased search radius for darkstores by 50%
        return None
        
    # Get current rider count at this darkstore
    current_riders = store.get('current_riders', 0)
    
    # Distance factor: 1.0 when very close, decreasing as distance increases
    # Apply DARKSTORE_DISTANCE_DISCOUNT to make distance less penalizing
    distance_factor = 1.0 - (dist / MAX_REPOSITION_DISTANCE * DARKSTORE_DISTANCE_DISCOUNT)
    distance_factor = max(0.3, distance_factor)  # Ensure minimum distance factor of 0.3
    
    # Determine desired riders based on store volume
    volume_rank = store.get('order_volume_rank', 1)
    if volume_rank <= 1:
        desired_riders = DESIRED_RIDERS_PER_DARKSTORE['low_volume']
    elif volume_rank >= 3:
        desired_riders = DESIRED_RIDERS_PER_DARKSTORE['high_volume']
    else:
        desired_riders = DESIRED_RIDERS_PER_DARKSTORE['medium_volume']
    
    # Rider count factor: decreases as darkstore gets more riders
    rider_count_factor = 1.0 if current_riders < desired_riders else (0.7 ** (current_riders - desired_riders + 1))
    
    # Order volume factor: based on historical orders from this darkstore
    order_volume = store.get('order_volume', 10)  # Default to medium if not set
    order_volume_factor = min(2.5, max(0.8, order_volume / 10))  # Normalize to 0.8-2.5 range (more favorable)
    
    # Calculate total score
    darkstore_score = (
        distance_factor * 
        rider_count_factor * 
        order_volume_factor * 
        DARKSTORE_BASE_SCORE_MULTIPLIER
    )
    
    # Calculate value ratio for this darkstore
    expected_value = order_volume * 20  # Higher earnings estimate (increased from 15)
    movement_cost = dist * EMPTY_MILE_COST * DARKSTORE_DISTANCE_DISCOUNT  # Apply discount to movement cost too
    value_ratio = expected_value / max(1.0, movement_cost)
    
    # Only consider if value proposition is good enough
    min_value_threshold = MIN_VALUE_RATIO * 0.7  # Lower threshold for darkstores (more favorable)
    if value_ratio < min_value_threshold:
        return None
        
    return {
        'store_id': store_id,
        'position': (store['lat'], store['lng']),
        'distance': dist,
        'platform': store.get('platform', 'unknown'),
        'current_riders': current_riders,
        'desired_riders': desired_riders,
        'score': darkstore_score,
        'value_ratio': value_ratio,
        'is_darkstore': True,
        'score_components': {
            'distance_factor': distance_factor,
            'rider_count_factor': rider_count_factor,
            'order_volume_factor': order_volume_factor
        }
    }

def enhanced_proactive_positioning(env, rider_id):
    """SimPy process to position a rider proactively based on future order data.
    
    This function analyzes future orders and darkstores to intelligently position
    riders in optimal locations, with configurable bias toward darkstores.
    
    Args:
        env: SimPy environment
        rider_id: ID of the rider to position
        
    Yields:
        SimPy timeout events during movement
    """
    try:
        # EARLY RETURN: Only run this function in network mode
        if delivery_state.simulation_mode != "network":
            logger.debug(f"Skipping proactive positioning for rider {rider_id} - not in network mode")
            return
            
        rider = delivery_state.get_rider(rider_id)
        if not rider:
            logger.error(f"Cannot proactively position rider {rider_id}: rider not found")
            return
            
        # Only position riders that are available or waiting
        if rider['status'] not in ['available', 'waiting']:
            logger.debug(f"Rider {rider_id} is not available for proactive positioning (status: {rider['status']})")
            return
        
        # Get rider's current empty mile percentage
        empty_mile_pct = rider.get('empty_mile_percentage', 0)
        
        # Skip riders with high empty mile percentage to avoid making it worse
        if empty_mile_pct > 35:  # Threshold for skipping proactive positioning
            logger.info(f"Skipping proactive positioning for rider {rider_id} due to high empty mile percentage: {empty_mile_pct:.1f}%")
            return
            
        # Mark rider as being repositioned to prevent overlapping processes
        rider['in_repositioning'] = True
        rider['movement_type'] = 'proactive_positioning'
        
        # Update UI to show rider is being positioned
        socketio.emit('rider_update', {
            'rider_id': rider_id,
            'lat': rider['current_lat'],
            'lon': rider['current_lon'],
            'status': 'repositioning',
            'phase': 'repositioning',
            'task': 'Proactively moving to high-demand area',
            'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
        })
        
        # Record state transition
        previous_state = rider['status']
        rider['status'] = 'repositioning'
        record_state_transition(rider_id, RIDER_STATES.get(previous_state, RIDER_STATES['AVAILABLE']), RIDER_STATES['REPOSITIONING'])
        
        # IMPLEMENTATION: Balance between darkstores and general hotspots based on
        # order patterns and rider empty mile percentage
        
        # Set parameters based on rider's current empty mile percentage
        # Riders with higher empty miles should move less and prioritize closer locations
        MAX_DISTANCE = 5.0  # Base maximum distance to search
        HOTSPOT_WEIGHT = 0.6  # Base weight for hotspots vs darkstores (0.5 = equal weight)
        
        # Adjust parameters based on empty mile percentage
        if empty_mile_pct > 25:
            MAX_DISTANCE = 3.5  # Reduce max distance for high empty mile riders
            HOTSPOT_WEIGHT = 0.5  # Balance between hotspots and darkstores
        elif empty_mile_pct < 15:
            MAX_DISTANCE = 6.0  # Allow longer distance for riders with low empty miles
            HOTSPOT_WEIGHT = 0.7  # Favor hotspots more
        
        # Analyze current order patterns to determine optimal positioning
        from ..hotspot import hotspot_manager
        from ..darkstore import DARK_STORES
        
        # Get hotspots from the hotspot manager - using predict_hotspots() instead of get_hotspots()
        hotspots = hotspot_manager.predict_hotspots()
        
        # Get nearby darkstores
        nearest_darkstore = None
        min_distance = float('inf')
        
        # Find the nearest darkstore within the maximum distance
        for store_id, darkstore in DARK_STORES.items():
            distance = calculate_distance(
                rider['current_lat'], rider['current_lon'],
                darkstore['lat'], darkstore['lng']
            )
            
            if distance < min_distance and distance <= MAX_DISTANCE:
                min_distance = distance
                nearest_darkstore = darkstore
                nearest_darkstore['id'] = store_id
                nearest_darkstore['distance'] = distance
        
        # Get best hotspot within max distance
        best_hotspot = None
        max_score = 0
        
        # Find the hotspot with the highest score within the maximum distance
        for hotspot_id, hotspot_value in hotspots.items():
            try:
                # Convert H3 hex to lat/lng
                hotspot_lat, hotspot_lng = h3.cell_to_latlng(hotspot_id)
                
                distance = calculate_distance(
                    rider['current_lat'], rider['current_lon'],
                    hotspot_lat, hotspot_lng
                )
                
                if distance <= MAX_DISTANCE:
                    # Calculate score: hotspot weight inversely proportional to distance
                    # Higher weight for closer hotspots to minimize empty miles
                    distance_factor = 1.0 - (distance / MAX_DISTANCE) if MAX_DISTANCE > 0 else 0
                    # Square the distance factor to favor closer hotspots even more
                    distance_factor = distance_factor ** 2
                    
                    # Use the hotspot value directly as order density
                    order_density = hotspot_value
                    score = order_density * distance_factor
                    
                    if score > max_score:
                        max_score = score
                        best_hotspot = {
                            'id': hotspot_id,
                            'lat': hotspot_lat,
                            'lng': hotspot_lng,
                            'distance': distance,
                            'score': score,
                            'order_density': order_density
                        }
            except Exception as e:
                logger.warning(f"Error processing hotspot {hotspot_id}: {e}")
                continue
        
        # Determine whether to move to a darkstore or a hotspot
        target_lat = None
        target_lon = None
        target_type = None
        target_id = None
        target_distance = 0
        target_score = 0
        
        if nearest_darkstore and best_hotspot:
            # We have both a darkstore and a hotspot in range
            # Calculate weighted scores
            darkstore_score = (1.0 - HOTSPOT_WEIGHT) * (1.0 - (nearest_darkstore['distance'] / MAX_DISTANCE) ** 2)
            hotspot_score = HOTSPOT_WEIGHT * (best_hotspot['score'] / max(max_score, 0.1))
            
            # Add bonus for very close darkstores (< 1km)
            if nearest_darkstore['distance'] < 1.0:
                darkstore_score *= 1.3
            
            # Choose the best option
            if darkstore_score >= hotspot_score:
                target_lat = nearest_darkstore['lat']
                target_lon = nearest_darkstore['lng']
                target_type = 'darkstore'
                target_id = nearest_darkstore['id']
                target_distance = nearest_darkstore['distance']
                target_score = darkstore_score
            else:
                target_lat = best_hotspot['lat']
                target_lon = best_hotspot['lng']
                target_type = 'hotspot'
                target_id = best_hotspot['id']
                target_distance = best_hotspot['distance']
                target_score = hotspot_score
        elif nearest_darkstore:
            # Only darkstore available
            target_lat = nearest_darkstore['lat']
            target_lon = nearest_darkstore['lng']
            target_type = 'darkstore'
            target_id = nearest_darkstore['id']
            target_distance = nearest_darkstore['distance']
            target_score = 1.0 - (nearest_darkstore['distance'] / MAX_DISTANCE)
        elif best_hotspot:
            # Only hotspot available
            target_lat = best_hotspot['lat']
            target_lon = best_hotspot['lng']
            target_type = 'hotspot'
            target_id = best_hotspot['id']
            target_distance = best_hotspot['distance']
            target_score = best_hotspot['score'] / max(max_score, 0.1)
        else:
            # No suitable targets found
            logger.info(f"No suitable target found for rider {rider_id}")
            rider['in_repositioning'] = False
            rider['movement_type'] = None
            rider['status'] = 'available'
            record_state_transition(rider_id, RIDER_STATES['REPOSITIONING'], RIDER_STATES['AVAILABLE'])
            
            # Update UI
            socketio.emit('rider_update', {
                'rider_id': rider_id,
                'lat': rider['current_lat'],
                'lon': rider['current_lon'],
                'status': 'available',
                'phase': 'available',
                'task': 'Waiting for orders',
                'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
            })
            return
        
        # Don't move if the distance is too small to avoid unnecessary empty miles
        # Increased thresholds to reduce repositioning
        MIN_MOVE_DISTANCE = 1.5  # Minimum 1.5km to be worth moving (increased from 1.0km)
        
        # Adjust minimum move distance based on empty mile percentage
        if empty_mile_pct > 25:
            MIN_MOVE_DISTANCE = 2.0  # Higher minimum for riders with more empty miles (increased from 1.5km)
        
        if target_distance < MIN_MOVE_DISTANCE:
            logger.info(f"Target {target_type} {target_id} is too close ({target_distance:.2f}km) to justify movement for rider {rider_id}")
            rider['in_repositioning'] = False
            rider['movement_type'] = None
            rider['status'] = 'available'
            record_state_transition(rider_id, RIDER_STATES['REPOSITIONING'], RIDER_STATES['AVAILABLE'])
            
            # Update UI
            socketio.emit('rider_update', {
                'rider_id': rider_id,
                'lat': rider['current_lat'],
                'lon': rider['current_lon'],
                'status': 'available',
                'phase': 'available',
                'task': 'Waiting for orders',
                'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
            })
            return
        
        # Calculate cost-benefit
        # Benefit is the target score, cost is the distance (empty miles)
        cost_benefit_ratio = target_score / target_distance if target_distance > 0 else 0
        
        # Set minimum cost-benefit ratio based on empty mile percentage
        # Increased thresholds to reduce unnecessary repositioning
        MIN_COST_BENEFIT_RATIO = 0.3  # Base minimum ratio (increased from 0.2)
        
        if empty_mile_pct > 25:
            MIN_COST_BENEFIT_RATIO = 0.4  # Higher ratio required for high empty mile riders (increased from 0.3)
        
        if cost_benefit_ratio < MIN_COST_BENEFIT_RATIO:
            logger.info(f"Cost-benefit ratio ({cost_benefit_ratio:.2f}) too low for rider {rider_id} to move to {target_type} {target_id}")
            rider['in_repositioning'] = False
            rider['movement_type'] = None
            rider['status'] = 'available'
            record_state_transition(rider_id, RIDER_STATES['REPOSITIONING'], RIDER_STATES['AVAILABLE'])
            
            # Update UI
            socketio.emit('rider_update', {
                'rider_id': rider_id,
                'lat': rider['current_lat'],
                'lon': rider['current_lon'],
                'status': 'available',
                'phase': 'available',
                'task': 'Waiting for orders',
                'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
            })
            return
            
        # Log the decision
        logger.info(f"Moving rider {rider_id} to {target_type} {target_id} at distance {target_distance:.2f}km with score {target_score:.2f}")
        
        # Move rider to the target location
        yield from move_rider_to_location(rider_id, target_lat, target_lon)
        
        # Update darkstore rider count if moving to a darkstore
        if target_type == 'darkstore':
            store_id = target_id
            if store_id:
                # Update the darkstore's rider count
                update_darkstore_rider_count(store_id, 1) # Increment by 1
                
                # Store darkstore positioning information for metrics
                if rider_id in delivery_state.metrics['rider_stats']:
                    if 'darkstore_positions' not in delivery_state.metrics['rider_stats'][rider_id]:
                        delivery_state.metrics['rider_stats'][rider_id]['darkstore_positions'] = []
                        
                    delivery_state.metrics['rider_stats'][rider_id]['darkstore_positions'].append({
                        'time': env.now,
                        'darkstore_id': store_id,
                        'platform': nearest_darkstore.get('platform', 'unknown'),
                        'position': (target_lat, target_lon),
                        'distance': target_distance,
                        'score': target_score
                    })
        else:
            # Store hotspot information for metrics
            if rider_id in delivery_state.metrics['rider_stats']:
                if 'hot_hub_positions' not in delivery_state.metrics['rider_stats'][rider_id]:
                    delivery_state.metrics['rider_stats'][rider_id]['hot_hub_positions'] = []
                    
                delivery_state.metrics['rider_stats'][rider_id]['hot_hub_positions'].append({
                    'time': env.now,
                    'position': (target_lat, target_lon),
                    'hub_id': target_id,
                    'score': target_score,
                    'distance': target_distance
                })
        
        # Reset rider state after movement
        rider['in_repositioning'] = False
        rider['movement_type'] = None
        rider['status'] = 'available'
        record_state_transition(rider_id, RIDER_STATES['REPOSITIONING'], RIDER_STATES['AVAILABLE'])
        
        # Update UI
        socketio.emit('rider_update', {
            'rider_id': rider_id,
            'lat': rider['current_lat'],
            'lon': rider['current_lon'],
            'status': 'available',
            'phase': 'available',
            'task': 'Waiting for orders after proactive positioning',
            'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
        })
    
    except Exception as e:
        logger.error(f"Error in enhanced_proactive_positioning for rider {rider_id}: {e}")
        logger.error(traceback.format_exc())
        
        # Ensure rider state is reset in case of error
        try:
            rider = delivery_state.get_rider(rider_id)
            if rider:
                rider['in_repositioning'] = False
                rider['movement_type'] = None
                rider['status'] = 'available'
                record_state_transition(rider_id, RIDER_STATES['REPOSITIONING'], RIDER_STATES['AVAILABLE'])
        except Exception:
            pass

# Helper function to update parameters at runtime
def update_positioning_parameters(params_dict):
    """
    Update positioning parameters at runtime.
    
    Args:
        params_dict: Dictionary of parameters to update
        
    Returns:
        Dict: Updated parameters
    """
    global NEARBY_RADIUS, SEARCH_RADIUS, MAX_REPOSITION_DISTANCE
    global HOT_HUB_RADIUS, MIN_EXPECTED_ORDERS
    global EMPTY_MILE_COST, MIN_VALUE_RATIO
    global FUTURE_WINDOW, IMMEDIATE_WINDOW
    global DARKSTORE_BASE_SCORE_MULTIPLIER
    global DARKSTORE_BIAS_WEIGHTS, DARKSTORE_MAX_BIAS_BOOST
    global DESIRED_RIDERS_PER_DARKSTORE
    global RECENTLY_ACTIVE_THRESHOLD, RECENTLY_ACTIVE_VALUE_MULTIPLIER
    
    updated = {}
    
    # Distance parameters
    if 'nearby_radius' in params_dict:
        NEARBY_RADIUS = float(params_dict['nearby_radius'])
        updated['nearby_radius'] = NEARBY_RADIUS
        
    if 'search_radius' in params_dict:
        SEARCH_RADIUS = float(params_dict['search_radius'])
        updated['search_radius'] = SEARCH_RADIUS
        
    if 'max_reposition_distance' in params_dict:
        MAX_REPOSITION_DISTANCE = float(params_dict['max_reposition_distance'])
        updated['max_reposition_distance'] = MAX_REPOSITION_DISTANCE
    
    # Clustering parameters    
    if 'hot_hub_radius' in params_dict:
        HOT_HUB_RADIUS = float(params_dict['hot_hub_radius'])
        updated['hot_hub_radius'] = HOT_HUB_RADIUS
        
    if 'min_expected_orders' in params_dict:
        MIN_EXPECTED_ORDERS = int(params_dict['min_expected_orders'])
        updated['min_expected_orders'] = MIN_EXPECTED_ORDERS
    
    # Economic parameters
    if 'empty_mile_cost' in params_dict:
        EMPTY_MILE_COST = float(params_dict['empty_mile_cost'])
        updated['empty_mile_cost'] = EMPTY_MILE_COST
        
    if 'min_value_ratio' in params_dict:
        MIN_VALUE_RATIO = float(params_dict['min_value_ratio'])
        updated['min_value_ratio'] = MIN_VALUE_RATIO
        
    if 'recently_active_threshold' in params_dict:
        RECENTLY_ACTIVE_THRESHOLD = float(params_dict['recently_active_threshold'])
        updated['recently_active_threshold'] = RECENTLY_ACTIVE_THRESHOLD
        
    if 'recently_active_value_multiplier' in params_dict:
        RECENTLY_ACTIVE_VALUE_MULTIPLIER = float(params_dict['recently_active_value_multiplier'])
        updated['recently_active_value_multiplier'] = RECENTLY_ACTIVE_VALUE_MULTIPLIER
    
    # Time window parameters
    if 'future_window' in params_dict:
        FUTURE_WINDOW = float(params_dict['future_window'])
        updated['future_window'] = FUTURE_WINDOW
        
    if 'immediate_window' in params_dict:
        IMMEDIATE_WINDOW = float(params_dict['immediate_window'])
        updated['immediate_window'] = IMMEDIATE_WINDOW
    
    # Darkstore bias parameters
    if 'darkstore_base_score_multiplier' in params_dict:
        DARKSTORE_BASE_SCORE_MULTIPLIER = float(params_dict['darkstore_base_score_multiplier'])
        updated['darkstore_base_score_multiplier'] = DARKSTORE_BASE_SCORE_MULTIPLIER
        
    if 'darkstore_bias_weights' in params_dict:
        bias_weights = params_dict['darkstore_bias_weights']
        if isinstance(bias_weights, dict):
            for key, value in bias_weights.items():
                if key in DARKSTORE_BIAS_WEIGHTS:
                    DARKSTORE_BIAS_WEIGHTS[key] = float(value)
        updated['darkstore_bias_weights'] = DARKSTORE_BIAS_WEIGHTS.copy()
        
    if 'darkstore_max_bias_boost' in params_dict:
        DARKSTORE_MAX_BIAS_BOOST = float(params_dict['darkstore_max_bias_boost'])
        updated['darkstore_max_bias_boost'] = DARKSTORE_MAX_BIAS_BOOST
        
    if 'desired_riders_per_darkstore' in params_dict:
        riders_per_store = params_dict['desired_riders_per_darkstore']
        if isinstance(riders_per_store, dict):
            for key, value in riders_per_store.items():
                if key in DESIRED_RIDERS_PER_DARKSTORE:
                    DESIRED_RIDERS_PER_DARKSTORE[key] = int(value)
        updated['desired_riders_per_darkstore'] = DESIRED_RIDERS_PER_DARKSTORE.copy()
    
    # Log the updated parameters
    logger.info(f"Updated positioning parameters: {updated}")
    
    return updated

# Get current parameter values
def get_positioning_parameters():
    """
    Get the current positioning parameters.
    
    Returns:
        Dict: Current parameter values
    """
    return {
        # Distance parameters
        'nearby_radius': NEARBY_RADIUS,
        'search_radius': SEARCH_RADIUS,
        'max_reposition_distance': MAX_REPOSITION_DISTANCE,
        
        # Clustering parameters
        'hot_hub_radius': HOT_HUB_RADIUS,
        'min_expected_orders': MIN_EXPECTED_ORDERS,
        
        # Economic parameters
        'empty_mile_cost': EMPTY_MILE_COST,
        'min_value_ratio': MIN_VALUE_RATIO,
        'recently_active_threshold': RECENTLY_ACTIVE_THRESHOLD,
        'recently_active_value_multiplier': RECENTLY_ACTIVE_VALUE_MULTIPLIER,
        
        # Time window parameters
        'future_window': FUTURE_WINDOW,
        'immediate_window': IMMEDIATE_WINDOW,
        
        # Darkstore bias parameters
        'darkstore_base_score_multiplier': DARKSTORE_BASE_SCORE_MULTIPLIER,
        'darkstore_bias_weights': DARKSTORE_BIAS_WEIGHTS.copy(),
        'darkstore_max_bias_boost': DARKSTORE_MAX_BIAS_BOOST,
        'desired_riders_per_darkstore': DESIRED_RIDERS_PER_DARKSTORE.copy()
    }

# Strategic repositioning process for Network Mode Optimization
def strategic_repositioning(env):
    """SimPy process to periodically reposition riders strategically.
    
    This process runs in the background and periodically checks for available
    riders that could be better positioned based on predicted demand.
    
    Args:
        env: SimPy environment
        
    Yields:
        SimPy timeout events
    """
    logger.info("Starting strategic repositioning process")
    
    # Parameters - raw values in seconds of simulation time
    # IMPLEMENTATION: More frequent repositioning checks with smarter decisions
    BASE_REPOSITION_CHECK_INTERVAL = 720  # Check every 12 minutes (720 seconds) instead of 15 minutes
    
    # IMPORTANT FIX: Add a deterministic approach to rider repositioning
    # to ensure consistent behavior regardless of simulation speed
    from .utils import sim_random
    
    # Calculate first execution time to be exact and consistent
    # This ensures the function always runs at the same SimPy time points
    # regardless of simulation speed
    next_execution_time = ((int(env.now / BASE_REPOSITION_CHECK_INTERVAL) + 1) 
                          * BASE_REPOSITION_CHECK_INTERVAL)
    
    # Wait until first aligned interval
    initial_wait = next_execution_time - env.now
    if initial_wait > 0:
        logger.info(f"Waiting {initial_wait:.2f} seconds until first strategic repositioning check")
        yield env.timeout(initial_wait)
    
    # Log the first execution time for debugging
    from .utils import simpy_now_to_datetime
    logger.info(f"First strategic repositioning at SimPy time {env.now:.2f} " +
                f"({simpy_now_to_datetime(env.now)})")
    
    # Main loop for rider repositioning
    reposition_count = 0
    while delivery_state.is_running:
        try:
            # Log current state of random generator for debugging
            sim_random.log_state(env.now)
            
            # IMPORTANT FIX: Ensure deterministic rider selection for repositioning
            # Get all riders that could be repositioned
            potential_riders = []
            with delivery_state._riders_lock:
                for rider_id, rider in delivery_state.riders.items():
                    # Only reposition riders that have been idle for a significant period
                    # This avoids unnecessary movements for riders that are actively working
                    idle_threshold_mins = 12  # Only reposition if idle for 12+ minutes (reduced from 15)
                    
                    # Check if rider has been idle for a significant time
                    is_long_idle = False
                    
                    # Calculate idle time since last order or movement
                    current_time = env.now
                    last_action_time = rider.get('last_order_completion_time', 0)
                    if rider.get('last_movement_time', 0) > last_action_time:
                        last_action_time = rider.get('last_movement_time', 0)
                    
                    idle_time_mins = (current_time - last_action_time) / 60
                    is_long_idle = idle_time_mins >= idle_threshold_mins
                    
                    # Get rider's empty mile percentage
                    empty_mile_pct = rider.get('empty_mile_percentage', 0)
                    
                    # Skip riders with high empty mile percentage to avoid making it worse
                    if empty_mile_pct > 40:
                        continue
                    
                    if (rider['status'] == 'available' and 
                        not rider.get('in_repositioning', False) and
                        not rider.get('moving_to_hotspot', False) and
                        is_long_idle):
                        # Add to potential riders list with their idle time
                        potential_riders.append((rider_id, idle_time_mins, empty_mile_pct))
            
            # Sort riders by idle time (longest idle first) and then by empty mile percentage (lowest first)
            # This prioritizes riders who have been waiting longer and have lower empty mile percentage
            potential_riders.sort(key=lambda x: (-x[1], x[2]))
            
            # Convert back to just rider IDs but maintain the sorted order
            potential_rider_ids = [r[0] for r in potential_riders]
            
            # Log potential riders for repositioning
            logger.info(f"Found {len(potential_rider_ids)} potential riders idle for {idle_threshold_mins}+ minutes for repositioning at time {env.now}")
            
            if potential_rider_ids:
                # Get the optimal distribution of riders
                from .rider_distribution import calculate_optimal_distribution
                from ..hotspot import hotspot_manager
                
                # Get predicted hotspots deterministically
                predicted_hotspots = hotspot_manager.predict_hotspots()
                
                # Calculate optimal distribution
                optimal_positions = calculate_optimal_distribution(
                    predicted_hotspots, 
                    potential_rider_ids
                )
                
                # Count of riders successfully repositioned in this cycle
                riders_repositioned = 0
                
                # Process each rider with deterministic ordering
                for rider_id in potential_rider_ids:
                    # Check if this rider should be repositioned
                    if rider_id not in optimal_positions:
                        continue
                        
                    # Get the rider - thread safe
                    rider = delivery_state.get_rider(rider_id)
                    if not rider or rider['status'] != 'available':
                        continue
                    
                    # Get the target position
                    target_lat, target_lng = optimal_positions[rider_id]
                    
                    # Calculate distance to target
                    distance = calculate_distance(
                        rider['current_lat'],
                        rider['current_lon'],
                        target_lat,
                        target_lng
                    )
                    
                    # Get rider's current empty mile percentage
                    empty_mile_pct = rider.get('empty_mile_percentage', 0)
                    
                    # IMPLEMENTATION: Use adaptive distance threshold based on empty mile percentage
                    # Riders with higher empty mile percentage should move less
                    # Increased thresholds to reduce unnecessary repositioning and empty miles
                    min_distance_threshold = 2.5  # Base minimum distance threshold (increased from 1.8km)
                    
                    # Adjust minimum threshold based on empty mile percentage
                    if empty_mile_pct > 30:
                        min_distance_threshold = 3.0  # Higher threshold for riders with more empty miles (increased from 2.2km)
                    elif empty_mile_pct < 20:
                        min_distance_threshold = 2.0  # Lower threshold for riders with fewer empty miles (increased from 1.5km)
                    
                    # Only reposition if the distance is significant enough to be worth it
                    if distance < min_distance_threshold:
                        logger.info(f"Skipping repositioning for rider {rider_id} - distance {distance:.2f}km is too small compared to threshold {min_distance_threshold:.2f}km")
                        continue
                    
                    # Calculate expected benefit from repositioning
                    # This is a heuristic that weighs the benefit of being in a better position
                    # against the cost of traveling there (empty miles)
                    # The goal is to ensure the trip is worth the empty miles
                    benefit_score = 0
                    
                    # Get the nearest hotspot to the target position and its demand
                    highest_demand_nearby = 0
                    for hex_id, demand in predicted_hotspots.items():
                        hotspot_lat, hotspot_lng = h3.cell_to_latlng(hex_id)
                        hotspot_distance = calculate_distance(target_lat, target_lng, hotspot_lat, hotspot_lng)
                        if hotspot_distance < 1.0:  # Within 1km of target
                            highest_demand_nearby = max(highest_demand_nearby, demand)
                    
                    # Calculate benefit score: demand / distance
                    # Higher demand and lower distance = better score
                    if distance > 0:
                        benefit_score = highest_demand_nearby / distance
                    
                    # Set minimum benefit threshold based on rider's empty mile percentage
                    # Increased thresholds to reduce unnecessary repositioning
                    min_benefit_threshold = 0.4  # Base threshold (increased from 0.3)
                    if empty_mile_pct > 30:
                        min_benefit_threshold = 0.6  # Higher threshold for riders with more empty miles (increased from 0.5)
                    
                    # Skip if benefit isn't worth the empty miles
                    if benefit_score < min_benefit_threshold:
                        logger.info(f"Skipping repositioning for rider {rider_id} - benefit score {benefit_score:.2f} below threshold {min_benefit_threshold:.2f}")
                        continue
                    
                    # IMPORTANT FIX: Use deterministic value to limit repositioning
                    # Make a deterministic choice about whether to reposition
                    # This ensures that the same number of riders will be created
                    # regardless of simulation speed
                    should_reposition = sim_random.get_binary_choice(0.9)  # 90% chance (decreased from 95%)
                    
                    if not should_reposition:
                        logger.info(f"Deterministically chose not to reposition rider {rider_id}")
                        continue
                    
                    # Mark the rider as in repositioning
                    rider['in_repositioning'] = True
                    rider['movement_type'] = 'strategic_repositioning'
                    
                    # Start the repositioning process
                    logger.info(f"Strategically repositioning rider {rider_id} at time {env.now}")
                    
                    # Create and start the repositioning process
                    from .rider_movement import reposition_rider
                    env.process(reposition_rider(env, rider_id, target_lat, target_lng))
                    
                    # Count this repositioning
                    riders_repositioned += 1
                    reposition_count += 1
                    
                    # IMPORTANT: Limit the number of riders repositioned in each cycle
                    # Lower limit to prevent too many empty miles
                    if riders_repositioned >= 4:  # Max 4 riders per cycle (decreased from 5)
                        break
                
                logger.info(f"Repositioned {riders_repositioned} riders in this cycle, "
                          f"total {reposition_count} so far")
            
            # Always wait the full interval between checks
            next_execution_time += BASE_REPOSITION_CHECK_INTERVAL
            wait_time = next_execution_time - env.now
            
            if wait_time > 0:
                yield env.timeout(wait_time)
            else:
                # If we've fallen behind, reset to the next interval
                next_execution_time = ((int(env.now / BASE_REPOSITION_CHECK_INTERVAL) + 1) 
                                    * BASE_REPOSITION_CHECK_INTERVAL)
                wait_time = next_execution_time - env.now
                yield env.timeout(max(0, wait_time))
                
        except Exception as e:
            logger.error(f"Error in strategic repositioning: {str(e)}")
            logger.error(traceback.format_exc())
            
            # Wait before trying again
            yield env.timeout(BASE_REPOSITION_CHECK_INTERVAL) 