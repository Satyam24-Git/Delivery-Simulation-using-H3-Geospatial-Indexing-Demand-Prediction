# rider.py

import logging
from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Dict, List, Optional
import json
import traceback
import simpy
import random
import h3
import time
import uuid
from flask_socketio import SocketIO
from simpy.events import NORMAL, URGENT

# Import from backend modules using absolute imports
from ..delivery_state import delivery_state
from ..socket_manager import socketio
from ..utils import calculate_distance, simpy_now_to_datetime, get_simpy_now_formatted
from ..darkstore import update_darkstore_rider_count, DARK_STORES
from ..darkstore_queue import queue_manager
from ..metrics import update_metrics, track_empty_miles
from ..osrm import get_route, calculate_distance
from ..utils import (
    get_speed_multiplier, BASE_SPEED,
    RIDER_SPEED_VARIATION, RIDER_SPEED_UPDATE_INTERVAL, OSRM_SPEED_CORRECTION
)
from ..hotspot import hotspot_manager, MAX_HOTSPOT_DISTANCE
from ..restaurant_clusters import restaurant_cluster_manager
from ..metrics.network import update_time_series

# Import from rider modules using relative imports
from .constants import (
    RIDER_STATES, PICKUP_TIME, DROPOFF_TIME, FOOD_PICKUP_MIN_WAIT,
    FOOD_PICKUP_MAX_WAIT, QC_PICKUP_WAIT, DROPOFF_MIN_WAIT,
    DROPOFF_MAX_WAIT, FOOD_RIDER_POST_DELIVERY_WAIT
)
from .rider_lifecycle import (
    create_new_rider,
    remove_rider,
    log_off_rider,
    check_rider_shifts,
    initialize_rider_lifecycle_processes
)
from .rider_distribution import (
    calculate_optimal_distribution, current_rider_positions,
    calculate_reposition_value
)
# Updated import from rider_movement
# from .rider_movement import (
#     move_rider_to_location,
#     reposition_rider,
#     strategic_repositioning,
#     rider_process,
#     emit_rider_update
# )

logger = logging.getLogger(__name__)

# No need to redefine these constants, they're now imported from constants.py
# Constants
PICKUP_TIME = 60  # seconds
DROPOFF_TIME = 60  # seconds
FOOD_PICKUP_MIN_WAIT = 3 * 60  # 3 minutes in seconds
FOOD_PICKUP_MAX_WAIT = 15 * 60  # 15 minutes in seconds (changed from 5 minutes)
QC_PICKUP_WAIT = 2 * 60  # 2 minutes in seconds (changed from 1 minute)
DROPOFF_MIN_WAIT = 2.5 * 60  # 2.5 minutes in seconds
DROPOFF_MAX_WAIT = 3 * 60  # 3 minutes in seconds
FOOD_RIDER_POST_DELIVERY_WAIT = 5 * 60  # 5 minutes post-delivery wait for food riders

def format_datetime(dt):
    """Convert datetime object or timestamp string to ISO format string.
    
    Args:
        dt: Either a datetime object or a string in the format '%Y-%m-%d %H:%M:%S'
        
    Returns:
        ISO formatted string or None if dt is None
    """
    if dt is None:
        return None
    
    from datetime import datetime
    
    # If dt is already a string, check if it's already formatted
    if isinstance(dt, str):
        try:
            # Try parsing it to see if it's a valid datetime string
            parsed_dt = datetime.strptime(dt, '%Y-%m-%d %H:%M:%S')
            # Return the original string if it's already in the expected format
            return dt
        except ValueError:
            # Return None if it's not in the expected format
            return None
    
    # If dt is a datetime object, convert to ISO format
    return dt.isoformat() if dt else None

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
                from ..utils import simpy_now_to_datetime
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


def cleanup_simulation_state():
    """Clean up all simulation state before starting a new mode."""
    try:
        # First, notify frontend to remove all riders and routes
        with delivery_state._riders_lock:
            for rider_id in list(delivery_state.riders.keys()):
                try:
                    socketio.emit('remove_rider', {'rider_id': rider_id})
                except Exception as e:
                    logger.error(f"Error removing rider {rider_id}: {e}")

        for route_id in list(delivery_state.routes.keys()):
            try:
                socketio.emit('remove_route', {'route_id': route_id})
            except Exception as e:
                logger.error(f"Error removing route {route_id}: {e}")
        
        # Use the thread-safe reset method to clear all state
        delivery_state.reset_state()
        
        # Ensure earnings fields are properly initialized for all riders
        for rider_id in delivery_state.metrics.get('rider_stats', {}):
            initialize_rider_earnings(rider_id)
        
        # Also clear darkstore queues and hotspots
        try:
            from ..darkstore import DARK_STORES, initialize_darkstores
            from ..darkstore_queue import queue_manager
            
            # Reset darkstores
            for store_id in DARK_STORES:
                DARK_STORES[store_id]['riders'] = []
            
            # Reset queues
            queue_manager.reset_queues()
        
            # Reset hotspots
            from ..hotspot import hotspot_manager
            hotspot_manager.future_hotspots.clear()
            hotspot_manager.rider_idle_times.clear()
            hotspot_manager.cached_hotspots = None
            hotspot_manager.last_hotspot_calc = None
            
        except Exception as e:
            logger.error(f"Error resetting auxiliary state: {e}")
            
        logger.info("Simulation state cleaned up successfully")
        
    except Exception as e:
        logger.error(f"Error cleaning up simulation state: {e}")
        logger.error(traceback.format_exc())

def log_off_rider(rider_id):
    """Log off a rider, changing their status to 'offline' and recording the state transition.
    
    This is used to track riders that have logged off in the metrics system.
    
    Args:
        rider_id: The ID of the rider to log off
    
    Returns:
        True if successful, False otherwise
    """
    try:
        with delivery_state._riders_lock:
            # Check if rider exists
            if rider_id not in delivery_state.riders:
                logger.warning(f"Cannot log off rider {rider_id} - rider not found")
                return False
                
            rider = delivery_state.riders[rider_id]
            previous_state = rider.get('status', 'available')
            
            # Get rider type for metrics tracking
            rider_type = rider.get('rider_type', rider.get('type', 'full_time'))
            platform = rider.get('platform', 'Others')
            
            # Get current SimPy time
            from ..utils import simpy_now_to_datetime
            timestamp = None
            if delivery_state.env:
                timestamp = simpy_now_to_datetime(delivery_state.env.now)
                logoff_time_str = timestamp.strftime('%Y-%m-%d %H:%M:%S')
            else:
                # Fallback if no SimPy env
                logoff_time_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                
            # Update rider status
            rider['status'] = 'offline'
            rider['phase'] = 'offline'
            rider['logoff_time'] = logoff_time_str
            
            # Record state transition
            record_state_transition(rider_id, previous_state, 'offline')
            
            # Track rider log-off in metrics system
            from ..metrics import track_rider_log_off
            track_rider_log_off(rider_id, rider_type, timestamp)
            
            # Update rider stats with logoff time and ensure platform is stored
            if rider_id in delivery_state.metrics.get('rider_stats', {}):
                delivery_state.metrics['rider_stats'][rider_id]['logoff_time'] = logoff_time_str
                delivery_state.metrics['rider_stats'][rider_id]['platform'] = platform
                
                # Make sure earnings values are properly stored in metrics
                if 'earnings_total' in rider:
                    delivery_state.metrics['rider_stats'][rider_id]['earnings'] = rider['earnings_total']
                    
                # Make sure orders_completed is properly stored in metrics
                if 'orders_completed' in rider:
                    delivery_state.metrics['rider_stats'][rider_id]['orders_completed'] = rider['orders_completed']
                
                # Calculate final active time if not already present
                if 'login_time' in delivery_state.metrics['rider_stats'][rider_id]:
                    login_time = datetime.strptime(
                        delivery_state.metrics['rider_stats'][rider_id]['login_time'], 
                        '%Y-%m-%d %H:%M:%S'
                    )
                    if timestamp:
                        total_seconds = (timestamp - login_time).total_seconds()
                        delivery_state.metrics['rider_stats'][rider_id]['total_time'] = total_seconds
            
            # Emit rider update
            socketio.emit('rider_update', {
                'rider_id': rider_id,
                'lat': rider.get('current_lat', 0),
                'lon': rider.get('current_lon', 0),
                'status': 'offline',
                'task': 'Logged off',
                'phase': 'offline',
                'logoff_time': logoff_time_str,
                'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0
            })
            
            logger.info(f"Rider {rider_id} logged off successfully")
            return True
            
    except Exception as e:
        logger.error(f"Error logging off rider {rider_id}: {e}")
        logger.error(traceback.format_exc())
        return False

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
    
    while delivery_state.is_running:
        try:
            # Get current simulation time
            from ..utils import get_simpy_now_formatted, simpy_now_to_datetime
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
                    
                    # Check if rider has exceeded 200km total distance
                    rider_stats = delivery_state.metrics['rider_stats'].get(rider_id, {})
                    total_distance = rider_stats.get('total_distance', 0)
                    if total_distance > 200:
                        logger.info(f"Rider {rider_id} has traveled {total_distance:.2f}km, exceeding 200km limit. Ending shift.")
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
                    if total_distance > 200:
                        logger.info(f"{rider_type.capitalize()} rider {rider_id}'s shift ended due to exceeding 200km limit ({total_distance:.2f}km). Logging off.")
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

import json
import logging
import random
import time
import threading
import uuid
from threading import Thread
from datetime import datetime
import math
import traceback
import socketio as socketio_client

# Import platform-specific payment rates configuration
try:
    from ..config_rates import get_payment_rate, is_peak_hour, get_peak_hour_bonus, calculate_long_distance_bonus
    HAS_CONFIG_RATES = True
except ImportError:
    HAS_CONFIG_RATES = False

from flask_socketio import SocketIO

from ..utils import simpy_now_to_datetime, get_simpy_now_formatted

# Import the earnings module at the top of the file
from ..earnings import (
    estimate_order_earnings,
    calculate_actual_order_earnings,
    update_rider_earnings,
    get_rider_earnings,
    initialize_rider_earnings,
    # Add the functions previously imported from config_rates
    get_payment_rate,
    is_peak_hour,
    get_peak_hour_bonus,
    calculate_long_distance_bonus
)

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
    
    # Calculate time taken to complete the order
    total_distance = first_mile + last_mile
    time_taken = 0
    
    try:
        if 'moving_to_pickup_at' in order and 'delivered_at' in order:
            pickup_time = order.get('moving_to_pickup_at')
            delivery_time = order.get('delivered_at')
            
            # Convert string timestamps to float if needed
            if isinstance(pickup_time, str) or isinstance(delivery_time, str):
                # If it's a timestamp string, we can't reliably convert it to SimPy time
                # Use an estimated time based on distance instead
                time_taken = total_distance * 3 * 60  # Estimate 3 minutes per km, convert to seconds
            else:
                # If both are numeric, we can calculate the time difference
                time_taken = delivery_time - pickup_time
                
            # Convert from seconds to minutes for earnings calculation
            time_taken = time_taken / 60.0
    except (TypeError, ValueError) as e:
        logger.warning(f"Error calculating time for order earnings: {e}")
        # Fallback to time estimate based on distance
        time_taken = total_distance * 3  # Estimate 3 minutes per km
    
    # If timestamps are missing, use estimated time
    if time_taken == 0:
        time_taken = total_distance * 3  # Estimate 3 minutes per km
    
    # Use the earnings module to calculate actual earnings with breakdown
    return calculate_actual_order_earnings(
        first_mile, 
        last_mile, 
        platform,
        # Remove time_taken parameter as it's not used in earnings.py
        order=order
    )

def send_rider_update(rider_id, **extra_fields):
    """
    Send a rider update to the frontend with all necessary fields including earnings.
    
    Args:
        rider_id: ID of the rider
        **extra_fields: Additional fields to include in the update
    """
    try:
        rider = delivery_state.riders.get(rider_id)
        if not rider:
            logger.warning(f"Cannot send update for non-existent rider {rider_id}")
            return
            
        # Get rider statistics
        rider_stats = delivery_state.metrics.get('rider_stats', {}).get(rider_id, {})
        
        # Calculate logged time directly from shift start time
        logged_time = 0
        if rider.get('shift_start_time'):
            try:
                from datetime import datetime
                current_time = datetime.now()
                
                # Use actual simulation time if available
                if delivery_state.env:
                    from ..utils import simpy_now_to_datetime
                    current_time = simpy_now_to_datetime(delivery_state.env.now)
                
                # Parse shift start time
                if isinstance(rider['shift_start_time'], str):
                    shift_start = datetime.strptime(rider['shift_start_time'], '%Y-%m-%d %H:%M:%S')
                else:
                    shift_start = rider['shift_start_time']
                
                # If rider is logged off, use logged_off_at time
                if rider.get('status') == 'offline' and rider.get('logged_off_at'):
                    if isinstance(rider['logged_off_at'], str):
                        end_time = datetime.strptime(rider['logged_off_at'], '%Y-%m-%d %H:%M:%S')
                    else:
                        end_time = rider['logged_off_at']
                    
                    logged_time = (end_time - shift_start).total_seconds()
                else:
                    # Otherwise use current time
                    logged_time = (current_time - shift_start).total_seconds()
                
                # Safeguard against negative or unreasonably large values
                if logged_time < 0 or logged_time > 24 * 60 * 60:  # > 24 hours
                    logger.warning(f"Unreasonable logged_time for rider {rider_id}: {logged_time} seconds")
                    logged_time = 0
            except Exception as e:
                logger.error(f"Error calculating logged_time for rider {rider_id}: {e}")
                logged_time = 0
        
        # Calculate correct distance percentages
        first_mile_total = rider_stats.get('first_mile_total', 0.0)
        last_mile_total = rider_stats.get('last_mile_total', 0.0)
        empty_mile_total = rider_stats.get('empty_mile_total', 0.0)
        total_distance = rider_stats.get('total_distance', 0.0)
        
        # If total_distance isn't matching component sum, recalculate
        component_sum = first_mile_total + last_mile_total + empty_mile_total
        if abs(component_sum - total_distance) > 0.1 and component_sum > 0:
            # Use component sum as source of truth
            total_distance = component_sum
            
        # Calculate correct percentages
        if total_distance > 0:
            first_mile_percentage = (first_mile_total / total_distance) * 100
            last_mile_percentage = (last_mile_total / total_distance) * 100
            empty_mile_percentage = (empty_mile_total / total_distance) * 100
        else:
            first_mile_percentage = 0.0
            last_mile_percentage = 0.0
            empty_mile_percentage = 0.0
        
        # Default update with basic rider info
        update = {
            'rider_id': rider_id,
            'lat': rider.get('current_lat'),
            'lon': rider.get('current_lon'),
            'status': rider.get('status', 'available'),
            'platform': rider.get('platform'),
            'current_order': rider.get('current_order'),
            'phase': rider.get('phase', rider.get('status', 'available')),
            'timestamp': get_simpy_now_formatted(),
            'avg_speed': rider.get('avg_speed', 15.0) if rider.get('avg_speed', 0) > 0 else 15.0,
            'earnings_total': rider_stats.get('earnings', rider.get('earnings_total', 0.0)),
            'orders_completed': rider_stats.get('orders_completed', 0),
            # Add detailed earnings metrics
            'first_mile_total': first_mile_total,
            'last_mile_total': last_mile_total,
            'empty_mile_total': empty_mile_total,
            'total_distance': total_distance,
            # Add correct percentage calculations
            'first_mile_percentage': first_mile_percentage,
            'last_mile_percentage': last_mile_percentage,
            'empty_mile_percentage': empty_mile_percentage,
            # Add pre-calculated earnings metrics from earnings.py
            'earnings_per_order': rider_stats.get('earnings_per_order', 0.0),
            'earnings_per_hour': rider_stats.get('earnings_per_hour', 0.0),
            'active_time': rider_stats.get('active_time', 0.0),
            'idle_time': rider_stats.get('idle_time', 0.0),
            # Add logged time directly calculated from backend
            'logged_time': logged_time
        }
        
        # Add any extra fields
        update.update(extra_fields)
        
        # Send the update
        socketio.emit('rider_update', update)
    except Exception as e:
        logger.error(f"Error sending rider update: {e}")
        logger.error(traceback.format_exc())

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

