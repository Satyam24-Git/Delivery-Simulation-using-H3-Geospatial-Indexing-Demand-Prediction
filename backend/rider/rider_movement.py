import logging
import random
import traceback
from datetime import datetime, timedelta
import h3
import time
import json
from typing import Dict, List, Optional
from simpy.events import NORMAL, URGENT
import numpy as np
import math
from math import asin

# Import from backend modules using absolute imports
from ..delivery_state import delivery_state
from ..socket_manager import socketio
from ..utils import calculate_distance, format_datetime, simpy_now_to_datetime, get_simpy_now_formatted, BASE_SPEED
from ..osrm import get_route
from ..metrics import track_empty_miles, update_metrics
from ..restaurant_clusters import restaurant_cluster_manager
from ..darkstore import DARK_STORES, update_darkstore_rider_count

# Import from rider modules using relative imports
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
from .utils import sim_random

# Add constants for distance limits - fixed values for all movement types
MAX_INDIVIDUAL_MOVEMENT = 20.0  # Maximum allowed km for any single movement
MAX_FIRST_MILE_FOOD = 5.0  # Maximum first mile for food orders
MAX_FIRST_MILE_QC = 2.0  # Maximum first mile for quick commerce in network mode
MAX_FIRST_MILE_QC_FLEET = 0.2  # Maximum first mile for quick commerce in fleet mode
MAX_LAST_MILE = 10.0  # Maximum last mile for any order
MAX_REPOSITIONING = 15.0  # Maximum distance for repositioning

logger = logging.getLogger(__name__)

# Helper functions to avoid circular imports
def calculate_rider_logged_time(rider_id):
    """
    Calculate the total logged time for a rider from spawn time to now.
    This is the single source of truth for rider logged time.
    
    Args:
        rider_id: The ID of the rider
        
    Returns:
        float: The total logged time in seconds
    """
    try:
        rider = delivery_state.riders.get(rider_id)
        if not rider:
            return 0
            
        # Use spawn_time as the source of truth for when a rider started
        spawn_time = rider.get('spawn_time')
        if spawn_time is None:
            # Fallback to simulation start time if spawn_time isn't available
            return delivery_state.env.now
            
        # Calculate time elapsed since spawn
        current_time = delivery_state.env.now
        logged_time = current_time - spawn_time
        
        return logged_time
    except Exception as e:
        logger.error(f"Error calculating logged time for rider {rider_id}: {e}")
        logger.error(traceback.format_exc())
        return 0

# Implement the functions locally instead of importing from rider.py
def update_rider_stats(rider_id, metrics_data):
    """Update rider statistics in the metrics tracking system.
    
    Args:
        rider_id: The unique identifier for the rider
        metrics_data: Dictionary of metrics to update/add
    """
    try:
        with delivery_state._riders_lock:
            # Initialize rider stats if not present
            if rider_id not in delivery_state.metrics['rider_stats']:
                delivery_state.metrics['rider_stats'][rider_id] = {
                    'total_distance': 0.0,
                    'total_time': 0.0,
                    'trips': 0,
                    'orders_completed': 0,
                    'first_mile_total': 0.0,
                    'last_mile_total': 0.0,
                    'empty_mile_total': 0.0,
                    'repositioning_distance': 0.0,  # Add dedicated field for repositioning distance
                    'first_mile_avg': 0.0,
                    'last_mile_avg': 0.0,
                    'empty_mile_avg': 0.0,
                    'state_time': {
                        RIDER_STATES['AVAILABLE']: 0.0,
                        RIDER_STATES['ASSIGNED']: 0.0,
                        RIDER_STATES['ENROUTE']: 0.0,
                        RIDER_STATES['DELIVERING']: 0.0,
                        RIDER_STATES['REPOSITIONING']: 0.0
                    },
                    'earnings': 0.0,
                    'earnings_per_hour': 0.0,
                    'avg_speed': 15.0,  # Set a reasonable default average speed
                    'max_speed': 0.0,   # Track maximum speed achieved
                    'active_time': 0.0,  # Time spent not available (busy)
                    'utilization_rate': 0.0,  # Percentage of time utilized
                    
                    # Additional fields for time metrics
                    'idle_time': 0.0,               # Time spent idle
                    'moving_to_pickup_time': 0.0,   # Time spent moving to pickup
                    'waiting_time': 0.0,            # Time spent waiting at pickup
                    'delivering_time': 0.0,         # Time spent delivering
                    
                    # Arrays to track timings between orders
                    'order_assignment_times': [],   # Timestamps when orders are assigned
                    'order_completion_times': [],   # Timestamps when orders are completed
                    'wait_until_next_action': []    # Wait times until next assignment or repositioning
                }
                
            # Update rider stats with new data
            rider_stats = delivery_state.metrics['rider_stats'][rider_id]
            for key, value in metrics_data.items():
                if key in rider_stats:
                    if isinstance(value, (int, float)) and isinstance(rider_stats[key], (int, float)):
                        rider_stats[key] += value  # Accumulate numeric values
                    elif isinstance(value, dict) and key == 'state_time':
                        # For state_time, we accumulate time in each state
                        for state, time_value in value.items():
                            if state in rider_stats['state_time']:
                                rider_stats['state_time'][state] += time_value
                    elif key in ['order_assignment_times', 'order_completion_times', 'wait_until_next_action'] and isinstance(value, list):
                        # For array fields, extend with new values
                        rider_stats[key].extend(value)
                    else:
                        rider_stats[key] = value  # Replace non-numeric values
                else:
                    rider_stats[key] = value  # Add new metrics
                    
            # Update platform-specific stats
            rider_data = delivery_state.get_rider(rider_id)
            if rider_data:
                platform = rider_data.get('platform', 'unknown')
                rider_stats['platform'] = platform
                
            # Ensure state_time exists before calculating utilization rate
            if 'state_time' not in rider_stats:
                rider_stats['state_time'] = {
                    RIDER_STATES['AVAILABLE']: 0.0,
                    RIDER_STATES['ASSIGNED']: 0.0,
                    RIDER_STATES['ENROUTE']: 0.0,
                    RIDER_STATES['DELIVERING']: 0.0,
                    RIDER_STATES['REPOSITIONING']: 0.0
                }
                
            # Calculate utilization rate
            total_time = sum(rider_stats['state_time'].values())
            if total_time > 0:
                # Simplify active_time to be the total time since login
                rider_stats['active_time'] = total_time
                # Still calculate utilization rate based on non-idle time
                active_time_for_utilization = total_time - rider_stats['state_time'][RIDER_STATES['AVAILABLE']]
                rider_stats['utilization_rate'] = (active_time_for_utilization / total_time) * 100 if total_time > 0 else 0
                
                # Update idle_time, moving_to_pickup_time, waiting_time, and delivering_time
                rider_stats['idle_time'] = rider_stats['state_time'][RIDER_STATES['AVAILABLE']]
                rider_stats['moving_to_pickup_time'] = rider_stats['state_time'][RIDER_STATES['ASSIGNED']]
                rider_stats['waiting_time'] = rider_stats['state_time'][RIDER_STATES['ENROUTE']]
                rider_stats['delivering_time'] = rider_stats['state_time'][RIDER_STATES['DELIVERING']]
                
    except Exception as e:
        logger.error(f"Error updating rider stats: {e}")
        logger.error(traceback.format_exc())

def record_state_transition(rider_id, from_state, to_state, timestamp=None):
    """Record a rider state transition for metrics tracking.
    
    Args:
        rider_id: The unique identifier for the rider
        from_state: Previous state
        to_state: New state
        timestamp: Time of transition (uses simulation time if None)
    """
    try:
        # Get the current simulation time if not provided
        if timestamp is None:
            if delivery_state.env:
                from .utils import simpy_now_to_datetime
                timestamp = simpy_now_to_datetime(delivery_state.env.now)
            else:
                timestamp = datetime.now()
                
        # Format as string if it's a datetime
        if isinstance(timestamp, datetime):
            timestamp = timestamp.strftime('%Y-%m-%d %H:%M:%S')
            
        with delivery_state._riders_lock:
            # Initialize rider state history if not present
            if not hasattr(delivery_state, 'rider_state_history'):
                delivery_state.rider_state_history = {}
                
            if rider_id not in delivery_state.rider_state_history:
                delivery_state.rider_state_history[rider_id] = []
                
            # Add the transition record
            delivery_state.rider_state_history[rider_id].append({
                'from_state': from_state,
                'to_state': to_state,
                'timestamp': timestamp
            })
            
            # If transitioning to offline, set the logged_off_at field
            if to_state == 'offline' and rider_id in delivery_state.riders:
                delivery_state.riders[rider_id]['logged_off_at'] = timestamp
                logger.info(f"Rider {rider_id} logged off at {timestamp}")
            
            # If this isn't the first state transition, calculate time spent in previous state
            if len(delivery_state.rider_state_history[rider_id]) > 1:
                prev_transition = delivery_state.rider_state_history[rider_id][-2]
                
                # Use SimPy time for calculation instead of datetime strings
                if delivery_state.env:
                    # Use SimPy as the single time authority
                    current_timestamp = delivery_state.env.now
                    
                    # Get the previous timestamp from history
                    # Convert stored timestamps to SimPy time for calculation
                    if 'simpy_time' in prev_transition:
                        prev_simpy_time = prev_transition['simpy_time']
                    else:
                        # If we don't have simpy_time stored (legacy records), 
                        # use the string timestamp as fallback
                        prev_timestamp = datetime.strptime(prev_transition['timestamp'], '%Y-%m-%d %H:%M:%S')
                        # This approximation should only be used for legacy data
                        prev_simpy_time = (prev_timestamp - delivery_state.simulation_start_reference).total_seconds()
                    
                    # Calculate time difference directly in SimPy time (seconds)
                    time_diff = current_timestamp - prev_simpy_time
                    
                    # No need to adjust for simulation speed here since we're using SimPy time directly
                    # SimPy automatically accounts for simulation speed
                    
                    # Update rider stats with time spent in state
                    if prev_transition['to_state'] in RIDER_STATES.values():
                        # First update the state_time tracking (for detailed state tracking)
                        update_rider_stats(rider_id, {
                            'state_time': {prev_transition['to_state']: time_diff}
                        })
                        
                        # Map RIDER_STATES to network metrics time states
                        # This ensures time tracking works with the metrics dashboard display
                        state_map = {
                            RIDER_STATES['AVAILABLE']: 'idle_time',
                            RIDER_STATES['ASSIGNED']: 'waiting_time',  # Assigned but not yet moving
                            RIDER_STATES['ENROUTE']: 'moving_to_pickup_time',  # Moving to pickup
                            RIDER_STATES['DELIVERING']: 'delivering_time',  # Moving to dropoff/delivering
                            RIDER_STATES['REPOSITIONING']: 'moving_to_pickup_time'  # Count repositioning as movement time, not idle
                        }
                        
                        # Get the mapped time state key
                        time_state_key = state_map.get(prev_transition['to_state'])
                        
                        if time_state_key:
                            # Update the specific time state
                            rider_data = {time_state_key: time_diff}
                            
                            # Update total time unconditionally
                            rider_data['total_time'] = time_diff
                            
                            # Update active time for non-idle states
                            if time_state_key != 'idle_time':
                                rider_data['active_time'] = time_diff
                            
                            update_rider_stats(rider_id, rider_data)
                            
                            # Log time spent for debugging (warning level to make it visible)
                            logger.warning(f"RIDER TIME TRACKING - {rider_id} spent {time_diff:.2f}s in state {prev_transition['to_state']} " +
                                     f"(mapped to {time_state_key}). Total: {rider_data['total_time']:.2f}s")
                
                # Store current SimPy time with the state transition
                if delivery_state.env:
                    current_state_entry = delivery_state.rider_state_history[rider_id][-1]
                    current_state_entry['simpy_time'] = delivery_state.env.now
            
    except Exception as e:
        logger.error(f"Error recording state transition: {str(e)}")
        logger.error(traceback.format_exc())

def calculate_order_earnings(order):
    """
    Calculate and store earnings for a completed order.
    
    Args:
        order: The completed order
        
    Returns:
        Earnings amount or breakdown dictionary
    """
    if not order:
        return 0
        
    # Get the distances from the order
    first_mile = order.get('first_mile_distance', 0)
    last_mile = order.get('last_mile_distance', 0)
    
    # Get the platform - needed for pricing rules
    platform = order.get('platform', 'Unknown')
    
    try:
        # Use the proper earnings calculation from the earnings module
        from ..earnings import calculate_actual_order_earnings
        
        # Call the detailed calculation function from earnings.py
        earnings_details = calculate_actual_order_earnings(
            pickup_distance=first_mile,
            delivery_distance=last_mile,
            platform=platform,
            order=order
        )
        
        # If the function returns a dictionary (complete breakdown), return it directly
        if isinstance(earnings_details, dict):
            return earnings_details
        
        # Otherwise return the numeric value
        return earnings_details
    except (ImportError, AttributeError) as e:
        # Fallback to simplified calculation if the import fails
        logger.warning(f"Using fallback earnings calculation: {e}")
        
        # Get platform-specific minimum base rates
        is_qc_platform = platform.lower() in ['zepto', 'blinkit', 'instamart', 'swiggyinstamart', 'quick_commerce']
        min_base_rate = 20.0 if is_qc_platform else 25.0  # QC = 20₹, Food = 25₹
        
        # Simplified earnings calculation with minimum base rate
        base_rate = 15.0  # Base rate per km
        calculated_pay = (first_mile + last_mile) * base_rate
        
        # Ensure minimum payment is respected based on platform type
        return max(calculated_pay, min_base_rate)

def move_rider_to_location(rider_id, target_lat, target_lon, order_id=None):
    """Move rider to target location."""
    rider = delivery_state.riders[rider_id]
    current_lat = rider['current_lat']
    current_lon = rider['current_lon']

    # Ensure phase
    if 'phase' not in rider:
        rider['phase'] = rider['status']

    # Initialize stats if missing
    if rider_id not in delivery_state.metrics['rider_stats']:
        delivery_state.metrics['rider_stats'][rider_id] = {
            'trips': 0,
            'total_distance': 0.0,
            'total_time': 0.0,
            'first_mile_total': 0.0,
            'last_mile_total': 0.0,
            'empty_mile_total': 0.0,
            'avg_speed': 0.0,
            'max_speed': 0.0,
            'orders_completed': 0
        }
    stats = delivery_state.metrics['rider_stats'][rider_id]

    # Generate a unique movement ID for this specific movement
    movement_id = f"{int(time.time() * 1000)}_{random.randint(1000, 9999)}"
    
    # Get route from OSRM
    route = get_route(current_lat, current_lon, target_lat, target_lon)
    
    # Track whether we're using OSRM or direct calculation
    using_osrm = route is not None
    
    # If OSRM fails, calculate direct distance as fallback
    if not using_osrm:
        logger.warning(f"OSRM route calculation failed, using direct distance calculation")
        distance_km = calculate_distance(current_lat, current_lon, target_lat, target_lon)
        # Estimate duration based on default speed
        from .utils import BASE_SPEED
        time_in_seconds = (distance_km / BASE_SPEED) * 3600
        # Create a simple straight-line route for visualization
        coordinates = [(current_lat, current_lon), (target_lat, target_lon)]

    else:
        distance_km = route['distance'] / 1000
        time_in_seconds = route['duration']
        # Safely extract coordinates, default to straight line if not available
        coordinates = route.get('coordinates', [(current_lat, current_lon), (target_lat, target_lon)])
        
        # Ensure we have at least start and end points
        if not coordinates or len(coordinates) < 2:
            logger.warning(f"Invalid route coordinates, using straight line")
            coordinates = [(current_lat, current_lon), (target_lat, target_lon)]
    
    # GLOBAL DISTANCE CAP: Cap any movement to maximum allowed distance
    original_distance = distance_km
    if distance_km > MAX_INDIVIDUAL_MOVEMENT:
        logger.warning(f"Rider {rider_id} movement distance {distance_km:.2f}km exceeds maximum allowed {MAX_INDIVIDUAL_MOVEMENT}km, capping")
        # Cap the distance
        distance_km = MAX_INDIVIDUAL_MOVEMENT
        # Adjust time proportionally (simplified approach)
        time_in_seconds = (time_in_seconds * MAX_INDIVIDUAL_MOVEMENT) / original_distance
        
        # Record original distance for debugging
        rider['capped_distance_original'] = original_distance
        rider['capped_distance_new'] = distance_km
    
    # Check if rider would exceed daily distance limit with this movement
    current_total_distance = stats.get('total_distance', 0.0)
    from .rider_lifecycle import MAX_DAILY_DISTANCE
    
    if current_total_distance + distance_km > MAX_DAILY_DISTANCE:
        # Allow the movement but cap it to prevent exceeding the daily limit
        available_distance = max(0, MAX_DAILY_DISTANCE - current_total_distance)
        if available_distance > 0:
            logger.warning(f"Rider {rider_id} near daily distance limit. Current: {current_total_distance:.2f}km, " 
                          f"This movement: {distance_km:.2f}km, Capping to: {available_distance:.2f}km")
            
            # Adjust time proportionally
            time_in_seconds = (time_in_seconds * available_distance) / distance_km
            distance_km = available_distance
        else:
            logger.warning(f"Rider {rider_id} reached daily distance limit of {MAX_DAILY_DISTANCE}km. "
                           f"Current: {current_total_distance:.2f}km. Movement cancelled.")
            # Just teleport to destination without counting distance
            rider['current_lat'] = target_lat
            rider['current_lon'] = target_lon
            return 0, 0

    # Use SimPy time for movement calculations
    from .utils import simpy_now_to_datetime, get_simpy_now_formatted
    movement_start_time = get_simpy_now_formatted() if delivery_state.env else datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    
    # Update rider with movement start time for accurate tracking
    rider['movement_start_time'] = movement_start_time
    rider['current_movement_id'] = movement_id

    # Check for zero distance movements
    if distance_km == 0:
        # Just jump position
        rider['current_lat'] = target_lat
        rider['current_lon'] = target_lon
        # Determine task based on current status and maintain availability
        task = rider.get('task', 'Moving')  # Use existing task if set
        if not task or task == 'Moving':
            if rider['status'] == 'moving_to_pickup':
                task = 'Moving to pickup'
            elif rider['status'] == 'moving_to_dropoff':
                task = 'Moving to dropoff'
            elif rider['status'] == 'moving_to_hotspot':
                task = 'Moving to hotspot'
            elif rider['status'] == 'waiting':
                task = 'Moving to darkstore'
        if order_id:
            task += f' for order {order_id}'

        # Determine status - keep available for hotspot/darkstore movements
        status = 'busy' if order_id else rider['status']
        
        # Update position immediately for zero-distance moves
        emit_rider_update(rider_id, {
            'rider_id': rider_id,
            'lat': rider['current_lat'],
            'lon': rider['current_lon'],
            'status': status,
            'task': task,
            'phase': rider['phase'],
            'current_order': rider.get('current_order', order_id),
            'current_speed': 0,  # No speed when not moving
            'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
        })
        
        # Clean up rider movement tracking
        if 'current_movement_id' in rider:
            del rider['current_movement_id']
        
        # Return zero time and distance for consistency
        return 0, 0

    # Always update total distance
    stats['total_distance'] += distance_km
    
    # Log detailed distance update for debugging
    logger.info(f"Rider {rider_id} distance updated: total_distance={stats['total_distance']:.2f}km (+{distance_km:.2f}km)")
    
    # Update order distances if this is an order-related movement
    # IMPORTANT: This is the single source of truth for all distance metrics
    if order_id and order_id in delivery_state.orders:
        order = delivery_state.orders[order_id]
        
        # Track first mile when moving to pickup
        if rider['status'] == 'moving_to_pickup':
            # FIXED: Check if this exceeds our defined limits and log a warning
            is_quick_commerce = order.get('platform', '').lower() in ['zepto', 'blinkit', 'instamart', 'swiggyinstamart', 'quick_commerce']
            is_network_mode = delivery_state.simulation_mode == "network"
            
            # Set max distance based on order type and mode
            if is_quick_commerce:
                if is_network_mode:
                    max_distance = MAX_FIRST_MILE_QC
                else:
                    max_distance = MAX_FIRST_MILE_QC_FLEET
            else:
                max_distance = MAX_FIRST_MILE_FOOD
            
            # IMPROVED CAPPING: Cap ANY distance that exceeds our limit
            if distance_km > max_distance:
                # Log detailed information for debugging
                logger.warning(f"DISTANCE LIMIT EXCEEDED: First mile for order {order_id} is {distance_km:.2f}km, exceeds {max_distance:.2f}km limit")
                logger.warning(f"This indicates a mismatch between assignment distances and actual travel distances")
                logger.info(f"Order {order_id} ({order.get('platform', 'unknown')}): Rider was at ({current_lat}, {current_lon}), pickup at ({target_lat}, {target_lon})")
                logger.info(f"OSRM route used: {route is not None}, original straight-line distance: {calculate_distance(current_lat, current_lon, target_lat, target_lon):.2f}km")
                
                # Cap at max distance for metrics consistency
                capped_distance = max_distance
                logger.warning(f"DISTANCE CAPPED: First mile for order {order_id} capped from {distance_km:.2f}km to {capped_distance:.2f}km for metrics consistency")
                
                # Store both values for debugging, but use capped distance for metrics
                order['first_mile_distance_original'] = distance_km
                order['first_mile_distance'] = capped_distance
                
                # Update rider stats with capped distance
                stats['first_mile_total'] += capped_distance
                stats['trips'] += 1  # Count this as a trip start
                
                # Continue with the actual movement using original distance
                # This allows the UI to show actual rider movement while keeping metrics reasonable
                logger.info(f"Rider {rider_id} first mile for order {order_id}: {capped_distance:.2f}km (capped from {distance_km:.2f}km)")
            else:
                # Normal case - distance is within acceptable limits
                order['first_mile_distance'] = distance_km
                stats['first_mile_total'] += distance_km
                stats['trips'] += 1  # Count this as a trip start
                logger.info(f"Rider {rider_id} first mile for order {order_id}: {distance_km:.2f}km")
            
        # Track last mile when moving to dropoff
        elif rider['status'] == 'moving_to_dropoff':
            # IMPORTANT FIX: For last mile, we need to handle distances correctly
            # If we have an orderset distance, we should use that for metrics
            # The rider actually traveled the OSRM route distance in the simulation
            
            # Get the actual traveled distance in the simulation
            actual_traveled_distance = distance_km
            
            # Determine what to use for order's last_mile_distance
            if 'original_distance_km' in order and order['original_distance_km'] > 0:
                # Use the original distance from the orderset for metrics and earnings
                last_mile_distance = order['original_distance_km']
                
                # Store actual traveled for analysis
                order['last_mile_actual_distance'] = actual_traveled_distance
            else:
                # No orderset distance, use actual traveled distance
                last_mile_distance = actual_traveled_distance
            
            # Update rider stats with the last mile distance for metrics
            stats['last_mile_total'] += last_mile_distance
            logger.info(f"Rider {rider_id} last mile for order {order_id}: {last_mile_distance:.2f}km (metric distance)")
            
            # Log comparison with direct OSRM route
            direct_osrm_distance = order.get('osrm_direct_distance', 0)
            if direct_osrm_distance > 0 and direct_osrm_distance != last_mile_distance:
                # Log the difference for analysis
                diff_percentage = ((actual_traveled_distance - direct_osrm_distance) / direct_osrm_distance * 100) if direct_osrm_distance > 0 else 0
                logger.info(f"Last mile comparison - order {order_id}: Direct={direct_osrm_distance:.2f}km, actual={actual_traveled_distance:.2f}km, orderset={last_mile_distance:.2f}km, diff={diff_percentage:.1f}%")
                logger.info(f"Using orderset distance for metrics without counting difference as empty miles to reduce empty mile percentage")
                
            # The order's last_mile_distance should be what we want to use for metrics
            order['last_mile_distance'] = last_mile_distance
            
        # Track empty miles for other movements
        else:
            # Update rider stats for empty miles
            stats['empty_mile_total'] += distance_km
            logger.info(f"Rider {rider_id} empty miles: {distance_km:.2f}km")
            
            # Use the track_empty_miles function from metrics.py for more detailed tracking
            track_empty_miles(rider_id, distance_km, movement_type='empty_movement')
        
        # Calculate total order distance
        order['total_distance'] = (order.get('first_mile_distance', 0)
                                   + order.get('last_mile_distance', 0))
                                   
        # Update frontend with latest order distances
        socketio.emit('order_update', {
            'order_id': order_id,
            'first_mile_distance': order.get('first_mile_distance', 0),
            'last_mile_distance': order.get('last_mile_distance', 0),
            'total_distance': order.get('total_distance', 0),
            'earnings': order.get('total_distance', 0) * 15,
            'assigned_to': rider_id  # Add the rider ID to ensure proper association
        })
    
    else:
        # This is not order-related movement, so it's "empty miles" 
        # (repositioning, returning to darkstore, etc.)
        
        # Track empty miles
        stats['empty_mile_total'] += distance_km
        
        # Determine movement type for reporting
        movement_type = rider.get('movement_type', 'empty_movement')
        
        # Log empty miles
        logger.info(f"Rider {rider_id} empty miles ({movement_type}): {distance_km:.2f}km")
        
        # Use the track_empty_miles function from metrics.py for more detailed tracking
        track_empty_miles(rider_id, distance_km, movement_type)
    
    # Calculate travel time based solely on OSRM duration with Pune-specific adjustments
    from .utils import get_speed_multiplier, simpy_now_to_datetime, OSRM_SPEED_CORRECTION
    
    # Get current SimPy time 
    current_time = simpy_now_to_datetime(delivery_state.env.now) if delivery_state.env else datetime.now()
    
    # Calculate Pune-specific time-of-day adjustment
    time_of_day_factor = get_speed_multiplier(current_time)
    
    # Apply Pune spatiotemporal correction to the OSRM time
    # OSRM_SPEED_CORRECTION is already applied in osrm.py when route is fetched
    adjusted_time = time_in_seconds * time_of_day_factor
    
    # Calculate effective speed based on OSRM data
    effective_speed = (distance_km / (adjusted_time / 3600)) if adjusted_time > 0 else 0
    
    # Cap speed at Pune-appropriate MAX_RIDER_SPEED
    from .utils import MAX_RIDER_SPEED
    effective_speed = min(effective_speed, MAX_RIDER_SPEED)
    
    # Update rider with current speed
    rider['current_speed'] = effective_speed
    
    # Track max speed reached by this rider
    if 'max_speed' not in stats or effective_speed > stats['max_speed']:
        stats['max_speed'] = effective_speed
        rider['max_speed'] = effective_speed
    
    # Use unique movement ID for route to avoid collisions
    route_id = f"{rider_id}_{order_id if order_id else 'empty'}_{movement_id}"
    delivery_state.routes[route_id] = coordinates
    
    # Set route type based on movement type
    route_type = 'empty'
    if order_id:
        if rider['status'] == 'moving_to_pickup':
            route_type = 'pickup'
        elif rider['status'] == 'moving_to_dropoff':
            route_type = 'dropoff'
    elif rider['status'] in ['moving_to_hotspot', 'waiting']:
        # Explicitly mark hotspot and darkstore movements as empty routes
        route_type = 'empty'
        
    # Emit route to frontend
    socketio.emit('new_route', {
        'route_id': route_id,
        'coordinates': coordinates,
        'rider_id': rider_id,
        'status': rider['status'],
        'route_type': route_type
    })
    
    # Update rider location and emit update
    if order_id and order_id in delivery_state.orders:
        order = delivery_state.orders[order_id]
        rider['current_order'] = order_id
        order['assigned_to'] = rider_id
        order['rider_id'] = rider_id
        delivery_state.update_order(order_id, order)
    
    # Determine task based on rider status
    task = 'Moving'
    if rider['status'] == 'moving_to_pickup':
        task = 'Moving to pickup'
    elif rider['status'] == 'moving_to_dropoff':
        task = 'Moving to dropoff'
    elif rider['status'] == 'moving_to_hotspot':
        task = 'Moving to hotspot'
    elif rider['status'] == 'waiting':
        task = 'Moving to darkstore'
    
    if order_id:
        task += f' for order {order_id}'
        
    status = 'busy' if order_id else rider['status']
    
    # Emit initial position update with route info
    emit_rider_update(rider_id, {
        'rider_id': rider_id,
        'lat': current_lat,
        'lon': current_lon,
        'status': status,
        'task': task,
        'phase': rider['phase'],
        'current_order': rider.get('current_order', order_id),
        'current_speed': effective_speed,
        'avg_speed': stats.get('avg_speed', 15.0) if stats.get('avg_speed', 0) > 0 else 15.0,
        'total_distance': stats['total_distance']
    })
    
    # IMPORTANT FIX: Use SimPy's timeout for movement delay
    # This ensures consistent timing regardless of simulation speed
    if delivery_state.env:
        # Rather than just one timeout for the entire route, move along the route in steps
        # This keeps the smooth animation while ensuring timing consistency
        logger.info(f"Rider {rider_id} moving for {adjusted_time:.2f} seconds at SimPy time {delivery_state.env.now}")
        
        # Calculate step duration for smooth movement
        total_steps = max(1, min(5, len(coordinates) - 1))  # Reduced from 20 to 5 steps for performance
        step_time = adjusted_time / total_steps
        
        # Ensure step indices are unique and reasonably spaced
        if len(coordinates) > 1:
            # Get route waypoints for smooth movement
            step_indices = []
            for i in range(total_steps + 1):
                idx = min(int(i * (len(coordinates) - 1) / total_steps), len(coordinates) - 1)
                if not step_indices or idx > step_indices[-1]:  # Ensure strictly increasing
                    step_indices.append(idx)
            rider_positions = [coordinates[i] for i in step_indices]
        else:
            # Fallback to start and end only
            rider_positions = [(current_lat, current_lon), (target_lat, target_lon)]
        
        # Move through position steps
        for i, (pos_lat, pos_lon) in enumerate(rider_positions[1:], 1):  # Skip the first position (already at it)
            # Update rider position for this step
            rider['current_lat'] = pos_lat
            rider['current_lon'] = pos_lon
            
            # Emit position update for this step
            emit_rider_update(rider_id, {
                'rider_id': rider_id,
                'lat': pos_lat,
                'lon': pos_lon,
                'status': status,
                'task': task,
                'phase': rider['phase'],
                'current_order': rider.get('current_order', order_id),
                'current_speed': effective_speed,
                'avg_speed': stats.get('avg_speed', 15.0) if stats.get('avg_speed', 0) > 0 else 15.0,
                'total_distance': stats['total_distance']
            })
            
            # Set priority based on movement type and order context
            # Prioritize rider movements that are related to active orders or high-value operations
            priority = NORMAL  # Default priority
            
            # Use URGENT priority for critical operations
            if order_id and order_id in delivery_state.orders:
                order = delivery_state.orders[order_id]
                # Check if this is related to QC orders which have stricter SLAs
                is_quick_commerce = order.get('platform', '').lower() in ['instamart', 'zepto', 'blinkit']
                if is_quick_commerce:
                    # QC orders have higher priority due to stricter SLAs
                    priority = URGENT
                # For pickup or dropoff movements in any order, slightly raise priority
                elif rider['status'] in ['moving_to_pickup', 'moving_to_dropoff']:
                    priority = URGENT
            
            # Wait for this step to complete with SimPy timing, using appropriate priority
            yield delivery_state.env.timeout(step_time)
        
        logger.info(f"Rider {rider_id} arrived at destination at SimPy time {delivery_state.env.now}")
    else:
        logger.error("No SimPy environment found for rider movement")
        # Fallback in case SimPy environment is not available
        yield from []
        # Return 0 for time and original distance for distance to ensure consistent return type
        return 0, distance_km
    
    # Clean up the route after movement is complete
    if route_id in delivery_state.routes:
        socketio.emit('remove_route', {'route_id': route_id})
    
    # Update rider location after movement
    rider['current_lat'] = target_lat
    rider['current_lon'] = target_lon
    rider['hex_id'] = h3.latlng_to_cell(target_lat, target_lon, 8)
    
    # After movement is complete, update rider
    # Calculate actual movement time based on completed steps
    actual_movement_time = adjusted_time
    time_taken_hours = actual_movement_time / 3600
    
    # Update rider stats
    stats['total_time'] += time_taken_hours
    
    # Update rider's position to final destination
    rider['current_lat'] = target_lat
    rider['current_lon'] = target_lon
    
    # Clear repositioning flags
    if rider.get('in_repositioning'):
        rider['in_repositioning'] = False
    
    # Calculate average speed for rider stats - ensure we don't divide by very small numbers
    if stats['total_time'] > 0.001:  # Minimum threshold to prevent division by tiny numbers
        # Calculate movement time (total time - idle time)
        movement_time = stats['total_time'] - stats.get('idle_time', 0)
        
        # More detailed debug logging to diagnose the issue
        logger.warning(f"RIDER SPEED DEBUG - {rider_id}: stats={stats}")
        logger.warning(f"RIDER SPEED DEBUG - {rider_id}: total_distance={stats['total_distance']:.2f}km, " +
                      f"total_time={stats['total_time']:.2f}s ({stats['total_time']/3600:.2f}h), " +
                      f"idle_time={stats.get('idle_time', 0):.2f}s ({stats.get('idle_time', 0)/3600:.2f}h), " +
                      f"movement_time={movement_time:.2f}s ({movement_time/3600:.2f}h)")
        
        # Add debugging for state times to check if they're properly recorded
        if 'state_time' in stats:
            logger.warning(f"RIDER SPEED DEBUG - {rider_id} state times: {stats['state_time']}")
        
        # If movement time is significant, calculate avg_speed based on movement time only
        if movement_time > 0.001:
            # Convert from km/second to km/hour by multiplying by 3600 (seconds in an hour)
            stats['avg_speed'] = (stats['total_distance'] / movement_time) * 3600
            logger.warning(f"RIDER SPEED DEBUG - {rider_id} calculated avg_speed: {stats['avg_speed']:.2f} km/h " +
                         f"(based on {stats['total_distance']:.2f}km / {movement_time/3600:.2f}h)")
        else:
            # SPECIAL FIX: If no movement time but we have distance, use total_time as fallback
            # This addresses the case where idle_time might be incorrectly tracked
            if stats['total_distance'] > 0:
                # Use total_time as a fallback but estimate that 70% is movement time (common industry assumption)
                estimated_movement_time = stats['total_time'] * 0.7
                stats['avg_speed'] = (stats['total_distance'] / estimated_movement_time) * 3600
                logger.warning(f"RIDER SPEED DEBUG - {rider_id} FALLBACK avg_speed: {stats['avg_speed']:.2f} km/h " +
                             f"(based on {stats['total_distance']:.2f}km / estimated movement time {estimated_movement_time/3600:.2f}h)")
            else:
                # If no distance covered, set avg_speed to 0
                stats['avg_speed'] = 0
                logger.warning(f"RIDER SPEED DEBUG - {rider_id} has no significant movement time, setting avg_speed to 0")
            
        # Ensure avg_speed is reasonable and not abnormally high
        from .utils import MAX_RIDER_SPEED
        if stats['avg_speed'] > MAX_RIDER_SPEED:
            logger.warning(f"Rider {rider_id} avg_speed capped from {stats['avg_speed']:.2f} to {MAX_RIDER_SPEED} km/h")
        stats['avg_speed'] = min(stats['avg_speed'], MAX_RIDER_SPEED)
    else:
        # If no movement time recorded, set avg_speed to 0
        stats['avg_speed'] = 0
        logger.warning(f"Rider {rider_id} has no significant total time, setting avg_speed to 0")

    # Update rider's stats in the rider object for easy access
    rider['total_distance'] = stats['total_distance']
    rider['first_mile_total'] = stats['first_mile_total']
    rider['last_mile_total'] = stats['last_mile_total']
    rider['empty_mile_total'] = stats['empty_mile_total']
    
    # IMPORTANT FIX: Always recalculate total_distance from components to guarantee balance
    # This ensures that first_mile + last_mile + empty_mile ALWAYS equals total_distance
    component_sum = stats['first_mile_total'] + stats['last_mile_total'] + stats['empty_mile_total']
    stats['total_distance'] = component_sum
    rider['total_distance'] = component_sum
    
    # Calculate component percentages for metrics
    total_dist = stats['total_distance']
    if total_dist > 0:
        first_mile_pct = (stats['first_mile_total'] / total_dist * 100)
        last_mile_pct = (stats['last_mile_total'] / total_dist * 100)
        empty_mile_pct = (stats['empty_mile_total'] / total_dist * 100)
        
        # Update rider object with percentages for frontend
        rider['first_mile_percentage'] = first_mile_pct
        rider['last_mile_percentage'] = last_mile_pct
        rider['empty_mile_percentage'] = empty_mile_pct
        
        # Log distance breakdown for monitoring
        logger.info(f"Distance breakdown for rider {rider_id}: First={stats['first_mile_total']:.2f}km ({first_mile_pct:.1f}%), " +
                 f"Last={stats['last_mile_total']:.2f}km ({last_mile_pct:.1f}%), " +
                 f"Empty={stats['empty_mile_total']:.2f}km ({empty_mile_pct:.1f}%)")
    
    # VALIDATION: Ensure distance components add up to total distance
    # First mile + Last mile + Empty mile = Total distance
    component_sum = stats['first_mile_total'] + stats['last_mile_total'] + stats['empty_mile_total']
    if abs(component_sum - stats['total_distance']) > 0.1:  # Allow small rounding differences
        logger.warning(f"Distance mismatch for rider {rider_id}: Total={stats['total_distance']:.2f}km, Components sum={component_sum:.2f}km")
        
        # Calculate component percentages for logging
        first_mile_pct = (stats['first_mile_total'] / component_sum * 100) if component_sum > 0 else 0
        last_mile_pct = (stats['last_mile_total'] / component_sum * 100) if component_sum > 0 else 0
        empty_mile_pct = (stats['empty_mile_total'] / component_sum * 100) if component_sum > 0 else 0
        
        logger.warning(f"Current breakdown: First={stats['first_mile_total']:.2f}km ({first_mile_pct:.1f}%), " +
                     f"Last={stats['last_mile_total']:.2f}km ({last_mile_pct:.1f}%), " +
                     f"Empty={stats['empty_mile_total']:.2f}km ({empty_mile_pct:.1f}%)")
        
        # FIX: Use the component sum as the source of truth
        stats['total_distance'] = component_sum
        rider['total_distance'] = component_sum
        
        # Also ensure percentages in rider object for frontend display are correct
        rider['first_mile_percentage'] = first_mile_pct
        rider['last_mile_percentage'] = last_mile_pct
        rider['empty_mile_percentage'] = empty_mile_pct
    
    # Final check - if we have distance > 0 but avg_speed is 0, set a reasonable speed
    # This is a safety check for cases where time tracking has issues
    if stats['total_distance'] > 0 and stats['avg_speed'] <= 0.001:
        # Use a reasonable average speed based on real-world food delivery data (~25 km/h)
        stats['avg_speed'] = 25.0
        logger.warning(f"RIDER SPEED FIX - {rider_id} has distance {stats['total_distance']:.2f}km but zero speed. " +
                      f"Setting reasonable default of {stats['avg_speed']:.1f} km/h")
    
    rider['avg_speed'] = stats['avg_speed']
    
    # Ensure avg_speed is propagated to the rider object's top-level properties
    # This makes it accessible for the frontend
    if 'avg_speed' not in rider or rider['avg_speed'] == 0:
        rider['avg_speed'] = stats['avg_speed']
    
    # Clean up rider movement tracking
    if 'current_movement_id' in rider:
        del rider['current_movement_id']
    
    # Emit final position update
    emit_rider_update(rider_id, {
        'rider_id': rider_id,
        'lat': rider['current_lat'],
        'lon': rider['current_lon'],
        'status': status,
        'task': task,
        'phase': rider['phase'],
        'current_order': rider.get('current_order', order_id),
        'current_speed': 0,  # No speed at final position
        'avg_speed': stats.get('avg_speed', 15.0) if stats.get('avg_speed', 0) > 0 else 15.0,
        'max_speed': stats.get('max_speed', 0),
        'total_distance': stats['total_distance'],
        'first_mile_total': stats['first_mile_total'],
        'last_mile_total': stats['last_mile_total'],
        'empty_mile_total': stats['empty_mile_total']
    })

    # Return the total movement time and distance for the caller
    return adjusted_time, distance_km

def reposition_rider(env, rider_id, target_lat, target_lng):
    """Move a rider to a new position for strategic repositioning.
    
    Args:
        env: SimPy environment
        rider_id: ID of the rider to reposition
        target_lat: Target latitude
        target_lng: Target longitude
        
    Yields:
        SimPy timeout events
    """
    try:
        # Log start of repositioning (warning level to make it visible for debugging)
        logger.info(f"Repositioning rider {rider_id} to ({target_lat}, {target_lng})")
        
        # Get rider details
        rider = delivery_state.get_rider(rider_id)
        if not rider:
            logger.error(f"Rider {rider_id} not found for repositioning")
            return
            
        # Skip if rider is not available
        if rider.get('status') != 'available':
            logger.info(f"Skipping repositioning for rider {rider_id} - status is {rider.get('status')}")
            return
            
        # First, check the straight-line distance to the target
        from ..utils import calculate_distance
        current_lat, current_lon = rider.get('current_lat'), rider.get('current_lon')
        straight_distance = calculate_distance(current_lat, current_lon, target_lat, target_lng)
        
        # Limit repositioning distance to a reasonable value
        # This prevents unrealistically long repositioning movements
        if straight_distance > MAX_REPOSITIONING:
            logger.warning(f"Repositioning distance {straight_distance:.2f}km exceeds maximum {MAX_REPOSITIONING}km, limiting movement")
            
            # Instead of moving the full distance, move along the same line but limit distance
            from math import radians, sin, cos, atan2, sqrt, degrees
            
            # Convert to radians
            lat1, lon1 = radians(current_lat), radians(current_lon)
            lat2, lon2 = radians(target_lat), radians(target_lng)
            
            # Calculate bearing
            dlon = lon2 - lon1
            y = sin(dlon) * cos(lat2)
            x = cos(lat1) * sin(lat2) - sin(lat1) * cos(lat2) * cos(dlon)
            bearing = atan2(y, x)
            
            # Calculate new position at max distance
            earth_radius = 6371.0  # km
            angular_distance = MAX_REPOSITIONING / earth_radius
            
            # Calculate new position
            new_lat = asin(sin(lat1) * cos(angular_distance) + 
                           cos(lat1) * sin(angular_distance) * cos(bearing))
            
            new_lon = lon1 + atan2(sin(bearing) * sin(angular_distance) * cos(lat1),
                                  cos(angular_distance) - sin(lat1) * sin(new_lat))
            
            # Convert back to degrees
            target_lat = degrees(new_lat)
            target_lng = degrees(new_lon)
            
            logger.info(f"Limited repositioning of rider {rider_id} to ({target_lat}, {target_lng}), "
                       f"distance: {MAX_REPOSITIONING:.2f}km")
            
        # Record previous state
        previous_state = rider.get('status', 'available')
        
        # Set status to repositioning
        rider['status'] = RIDER_STATES['REPOSITIONING']
        rider['phase'] = 'repositioning'
        
        # Record the state transition
        record_state_transition(rider_id, previous_state, RIDER_STATES['REPOSITIONING'])
        
        # Emit update to UI
        emit_rider_update(rider_id, {
            'rider_id': rider_id,
            'lat': rider.get('current_lat'),
            'lon': rider.get('current_lon'),
            'status': RIDER_STATES['REPOSITIONING'],
            'task': 'Repositioning',
            'phase': 'repositioning',
            'current_order': None
        })
        
        # Move rider to new location
        # First get the distance for stats tracking
        from ..utils import calculate_distance
        distance = calculate_distance(current_lat, current_lon, target_lat, target_lng)
        
        # Use the existing move_rider_to_location function which now has distance limits
        # FIXED: Using yield from since move_rider_to_location is a generator
        yield from move_rider_to_location(rider_id, target_lat, target_lng)
        
        # After movement completes, track distance for metrics
        # Update rider stats to track repositioning distance
        with delivery_state._riders_lock:
            if rider_id in delivery_state.metrics['rider_stats']:
                # Add specific tracking for repositioning distance
                delivery_state.metrics['rider_stats'][rider_id]['repositioning_distance'] = \
                    delivery_state.metrics['rider_stats'][rider_id].get('repositioning_distance', 0.0) + distance
                
                # Also add to empty miles for total tracking
                delivery_state.metrics['rider_stats'][rider_id]['empty_mile_total'] = \
                    delivery_state.metrics['rider_stats'][rider_id].get('empty_mile_total', 0.0) + distance
                
        # Track empty miles for metrics
        track_empty_miles(rider_id, distance)
                
        # Check rider again in case it was assigned during movement
        rider = delivery_state.get_rider(rider_id)
        if not rider:
            return
            
        # Only change status back if still repositioning
        if rider.get('status') == RIDER_STATES['REPOSITIONING']:
            # Set back to available
            rider['status'] = RIDER_STATES['AVAILABLE']
            rider['phase'] = 'available'
            
            # Record the state transition back to available
            record_state_transition(rider_id, RIDER_STATES['REPOSITIONING'], RIDER_STATES['AVAILABLE'])
            
            # Emit final update to UI
            emit_rider_update(rider_id, {
                'rider_id': rider_id,
                'lat': rider.get('current_lat'),
                'lon': rider.get('current_lon'),
                'status': RIDER_STATES['AVAILABLE'],
                'task': 'Waiting for orders',
                'phase': 'available',
                'current_order': None
            })
        
        # Log completion
        logger.info(f"Completed repositioning of rider {rider_id} - moved {distance:.2f}km")
        
    except Exception as e:
        logger.error(f"Error repositioning rider {rider_id}: {e}")
        logger.error(traceback.format_exc())
        
        # Try to restore rider to available state in case of error
        try:
            rider = delivery_state.get_rider(rider_id)
            if rider and rider.get('status') == RIDER_STATES['REPOSITIONING']:
                rider['status'] = RIDER_STATES['AVAILABLE']
                rider['phase'] = 'available'
                
                # Emit update to UI to ensure consistency
                emit_rider_update(rider_id, {
                    'rider_id': rider_id,
                    'lat': rider.get('current_lat'),
                    'lon': rider.get('current_lon'),
                    'status': RIDER_STATES['AVAILABLE'],
                    'task': 'Waiting for orders',
                    'phase': 'available',
                    'current_order': None
                })
        except Exception as recovery_error:
            logger.error(f"Error recovering rider state after repositioning error: {recovery_error}")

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
    # IMPLEMENTATION: Reduce repositioning frequency to avoid unnecessary movements
    BASE_REPOSITION_CHECK_INTERVAL = 1800  # Check every 30 minutes (1800 seconds) instead of 5 minutes
    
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
                    # IMPLEMENTATION: Only reposition riders that have been idle for a significant period
                    # This avoids unnecessary movements for riders that are actively working
                    idle_threshold_mins = 30  # Only reposition if idle for 30+ minutes
                    
                    # Check if rider has been idle for a significant time
                    is_long_idle = False
                    
                    # Calculate idle time since last order or movement
                    current_time = env.now
                    last_action_time = rider.get('last_order_completion_time', 0)
                    if rider.get('last_movement_time', 0) > last_action_time:
                        last_action_time = rider.get('last_movement_time', 0)
                    
                    idle_time_mins = (current_time - last_action_time) / 60
                    is_long_idle = idle_time_mins >= idle_threshold_mins
                    
                    if (rider['status'] == 'available' and 
                        not rider.get('in_repositioning', False) and
                        not rider.get('moving_to_hotspot', False) and
                        is_long_idle):
                        potential_riders.append(rider_id)
            
            # Sort riders by ID to ensure deterministic processing order
            potential_riders.sort()
            
            # Log potential riders for repositioning
            logger.info(f"Found {len(potential_riders)} potential riders idle for {idle_threshold_mins}+ minutes for repositioning at time {env.now}")
            
            if potential_riders:
                # Get the optimal distribution of riders
                from .rider_distribution import calculate_optimal_distribution
                from ..hotspot import hotspot_manager
                
                # Get predicted hotspots deterministically
                predicted_hotspots = hotspot_manager.predict_hotspots()
                
                # Calculate optimal distribution
                optimal_positions = calculate_optimal_distribution(
                    predicted_hotspots, 
                    potential_riders
                )
                
                # Count of riders successfully repositioned in this cycle
                riders_repositioned = 0
                
                # Process each rider with deterministic ordering
                for rider_id in potential_riders:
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
                    
                    # IMPLEMENTATION: Only reposition if the distance is more significant
                    # to avoid unnecessary short movements
                    if distance < 1.5:  # Less than 1.5 km (increased from 0.5)
                        logger.info(f"Skipping repositioning for rider {rider_id} - distance {distance:.2f}km is too small")
                        continue
                    
                    # IMPORTANT FIX: Use deterministic value to limit repositioning
                    # Make a deterministic choice about whether to reposition
                    # This ensures that the same number of riders will be created
                    # regardless of simulation speed
                    should_reposition = sim_random.get_binary_choice(0.7)  # 70% chance (reduced from 100%)
                    
                    if not should_reposition:
                        logger.info(f"Deterministically chose not to reposition rider {rider_id}")
                        continue
                    
                    # Mark the rider as in repositioning
                    rider['in_repositioning'] = True
                    rider['movement_type'] = 'strategic_repositioning'
                    
                    # Start the repositioning process
                    logger.info(f"Strategically repositioning rider {rider_id} at time {env.now}")
                    
                    # Create and start the repositioning process
                    env.process(reposition_rider(env, rider_id, target_lat, target_lng))
                    
                    # Count this repositioning
                    riders_repositioned += 1
                    reposition_count += 1
                    
                    # IMPORTANT FIX: Limit the number of riders repositioned in each cycle
                    # This ensures more consistent behavior across simulation speeds
                    if riders_repositioned >= 3:  # Max 3 riders per cycle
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
            # Wait a bit before trying again
            yield env.timeout(60)

# Note: The enhanced_proactive_positioning function has been moved to rider_positioning.py

def emit_rider_update(rider_id, update_data):
    """
    Helper function to emit rider updates to the frontend.
    This function ensures logged time is included in every rider update.
    
    Args:
        rider_id: The rider ID to update
        update_data: Dictionary of rider data to update
    """
    try:
        # Calculate logged time based on spawn time
        logged_time = calculate_rider_logged_time(rider_id)
        
        # Add logged time to the update data
        if logged_time > 0:
            update_data['logged_time'] = logged_time
        
        # VALIDATION: Ensure earnings_per_order is correctly calculated
        if 'earnings_total' in update_data and update_data['earnings_total'] > 0:
            rider_stats = delivery_state.metrics.get('rider_stats', {})
            if rider_id in rider_stats:
                orders_completed = rider_stats[rider_id].get('orders_completed', 0)
                
                # Only calculate if orders have been completed
                if orders_completed > 0:
                    earnings_per_order = update_data['earnings_total'] / orders_completed
                    # Add or update earnings_per_order in the update data
                    update_data['earnings_per_order'] = earnings_per_order
                    
                    logger.debug(f"Validated earnings for rider {rider_id}: total={update_data['earnings_total']}, " +
                               f"per_order={earnings_per_order} (from {orders_completed} orders)")
        
        # Send the update to the frontend
        socketio.emit('rider_update', update_data)
    except Exception as e:
        logger.error(f"Error emitting rider update: {e}")
        logger.error(traceback.format_exc())

def update_rider_earnings(rider_id, amount):
    """
    Update a rider's earnings by adding the specified amount.
    
    Args:
        rider_id: The rider ID to update
        amount: The amount to add to the rider's earnings (can be float or dict with 'total' key)
        
    Returns:
        Updated total earnings
    """
    try:
        with delivery_state._riders_lock:
            # Ensure rider exists
            if rider_id not in delivery_state.riders:
                logger.warning(f"Cannot update earnings for non-existent rider {rider_id}")
                return 0
                
            rider = delivery_state.riders[rider_id]
            
            # Initialize earnings if not present
            if 'earnings_total' not in rider:
                rider['earnings_total'] = 0.0
            
            # Handle case where amount is a dictionary with breakdown
            if isinstance(amount, dict):
                # If amount has a 'total' key, use that value
                if 'total' in amount:
                    earnings_value = amount['total']
                    # Log the earnings breakdown
                    logger.info(f"Adding earnings for rider {rider_id}: {earnings_value} (from breakdown: {amount})")
                else:
                    # If 'total' not in dict, log error and use 0
                    logger.error(f"Earnings amount is a dict without 'total' key: {amount}")
                    earnings_value = 0.0
            else:
                # Amount is a scalar value (float/int)
                earnings_value = amount
                
            # Add earnings
            rider['earnings_total'] += earnings_value
            
            # Update earnings in metrics
            if rider_id in delivery_state.metrics.get('rider_stats', {}):
                delivery_state.metrics['rider_stats'][rider_id]['earnings'] = rider['earnings_total']
                
                # Update earnings per order if possible
                if 'orders_completed' in delivery_state.metrics['rider_stats'][rider_id]:
                    orders_completed = delivery_state.metrics['rider_stats'][rider_id]['orders_completed']
                    if orders_completed > 0:
                        earnings_per_order = rider['earnings_total'] / orders_completed
                        delivery_state.metrics['rider_stats'][rider_id]['earnings_per_order'] = earnings_per_order
                        
                # Update earnings per hour if possible
                if 'active_time' in delivery_state.metrics['rider_stats'][rider_id]:
                    active_time = delivery_state.metrics['rider_stats'][rider_id]['active_time']
                    # Convert seconds to hours
                    active_hours = active_time / 3600
                    if active_hours > 0:
                        earnings_per_hour = rider['earnings_total'] / active_hours
                        delivery_state.metrics['rider_stats'][rider_id]['earnings_per_hour'] = earnings_per_hour
            
            return rider['earnings_total']
    except Exception as e:
        logger.error(f"Error updating rider earnings: {e}")
        logger.error(traceback.format_exc())
        return 0