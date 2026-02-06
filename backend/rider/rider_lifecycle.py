"""
Rider Lifecycle Management Module

This module handles the rider lifecycle, including:
- Creation and login
- Shift management
- Break scheduling
- Logging off

The goal is to model real-world rider behavior more accurately.

Time Model: This module follows the SimPy time model where SimPy's env.now is the
single time authority. All datetime operations use the utility functions to ensure
consistency and maintain chronological integrity.
"""

import logging
import random
import traceback
from datetime import datetime, timedelta
import uuid
from typing import Dict, List, Optional, Tuple, Union
import simpy
from simpy.events import NORMAL, URGENT
import h3
import time

# Import from backend modules using absolute imports
from ..delivery_state import delivery_state
from ..socket_manager import socketio
from ..utils import (
    calculate_distance, 
    get_simpy_now_formatted, 
    simpy_now_to_datetime,
    timeout_to_timedelta,
    validate_timestamp_sequence
)
from ..darkstore import update_darkstore_rider_count, DARK_STORES
from ..metrics import update_metrics, track_rider_creation, track_rider_log_off
from ..darkstore_queue import queue_manager

# Import from rider modules using relative imports
from .constants import RIDER_STATES
from .utils import sim_random, rider_hourly_rate
from .rider_positioning import enhanced_proactive_positioning
from .rider_movement import record_state_transition, emit_rider_update

logger = logging.getLogger(__name__)

# ----- Constants for rider shift management -----

# Shift patterns
SHIFT_PATTERNS = {
    "full_time": {
        "morning": {
            "start_time_range": [(5, 0), (10, 0)],  # Between 5:00 AM and 10:00 AM
            "duration_range": (8, 10),  # 8-10 hours
        },
        "afternoon": {
            "start_time_range": [(10, 0), (15, 0)],  # Between 10:00 AM and 3:00 PM
            "duration_range": (8, 10),
        },
        "evening": {
            "start_time_range": [(15, 0), (20, 0)],  # Between 3:00 PM and 8:00 PM
            "duration_range": (8, 10),
        }
    },
    "part_time": {
        "lunch": {
            "start_time_range": [(10, 0), (13, 0)],  # Between 10:00 AM and 1:00 PM
            "duration_range": (4, 6),  # 4-6 hours
        },
        "dinner": {
            "start_time_range": [(16, 0), (19, 0)],  # Between 4:00 PM and 7:00 PM
            "duration_range": (4, 6),
        }
    }
}

# Break scheduling
BREAK_PATTERNS = {
    "full_time": {
        "short_breaks": {
            "count": (1, 2),  # 1-2 short breaks per shift
            "duration": (10, 20),  # 10-20 minutes
            "earliest_percent": 0.2,  # Can occur after 20% of shift
            "latest_percent": 0.8,  # Must begin by 80% of shift
        },
        "meal_break": {
            "probability": 0.9,  # 90% chance of taking a meal break
            "duration": (30, 60),  # 30-60 minute break
            "earliest_percent": 0.3,  # Can occur after 30% of shift
            "latest_percent": 0.7,  # Must begin by 70% of shift
        }
    },
    "part_time": {
        "short_breaks": {
            "count": (0, 1),  # 0-1 short breaks
            "duration": (10, 15),  # 10-15 minutes
            "earliest_percent": 0.3,
            "latest_percent": 0.7,
        },
        "meal_break": {
            "probability": 0.4,  # 40% chance of meal break
            "duration": (20, 30),  # 20-30 minute break
            "earliest_percent": 0.4,
            "latest_percent": 0.6,
        }
    }
}

# Maximum daily distance for riders
MAX_DAILY_DISTANCE = 180  # km - changed from 120km to 180km as requested

# ----- Rider Creation and Login -----

def create_new_rider(lat, lng, platform=None, is_qc_rider=False, locked_darkstore=None):
    """
    Create a new rider at the specified location with a shift starting immediately.
    
    This function models riders as starting their shifts when they first 
    appear in the system, rather than already being partway through their shifts.
    The shift type and timing is determined by the current time of day.
    
    Args:
        lat: Latitude for rider creation
        lng: Longitude for rider creation
        platform: Optional platform name (zepto, blinkit, etc.)
        is_qc_rider: Whether this is a quick commerce rider
        locked_darkstore: Optional darkstore ID to lock the rider to
        
    Returns:
        rider_id: The ID of the newly created rider or None if creation failed
    """
    try:
        # Generate a unique rider ID
        with delivery_state._riders_lock:
            rider_id = f"R{len(delivery_state.riders) + 1}"
        
        # Use SimPy time as the authoritative time source for creation time
        if delivery_state.env is None:
            logger.error("SimPy environment not initialized")
            return None
            
        creation_time = get_simpy_now_formatted()
        
        # Get current simulation time as a datetime object using SimPy utility
        current_sim_time = simpy_now_to_datetime(delivery_state.env.now)
        
        # Randomly select platform if not provided
        if not platform:
            platforms = ['zepto', 'blinkit', 'instamart', 'zomato', 'swiggy', 'other']
            platform = random.choice(platforms)
        
        # Validate coordinates
        try:
            lat = float(lat)
            lng = float(lng)
            if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
                logger.error(f"Invalid coordinates for rider creation: lat={lat}, lng={lng}")
                return None
        except (ValueError, TypeError):
            logger.error(f"Invalid coordinate types for rider creation: lat={lat}, lng={lng}")
            return None
            
        # In network mode, don't set platform, QC status, or darkstore locks
        if delivery_state.simulation_mode == "network":
            platform = None
            is_qc_rider = False
            locked_darkstore = None
            
        # Enhanced rider type assignment with more categories
        rider_types = {
            'full_time': 0.7,  # 70% chance
            'part_time': 0.3,  # 30% chance
        }
        
        # Choose rider type based on weighted probabilities
        rider_type = random.choices(
            population=list(rider_types.keys()),
            weights=list(rider_types.values()),
            k=1
        )[0]
        
        # Add speed variation to each rider
        from ..utils import RIDER_SPEED_VARIATION
        rider_speed_factor = 1.0 + random.uniform(-RIDER_SPEED_VARIATION, RIDER_SPEED_VARIATION)
        
        # Generate a realistic shift schedule based on rider type and current time
        shift_start_time, shift_end_time, shift_hours, shift_pattern = generate_shift_schedule(
            rider_type, current_sim_time
        )
        
        # Login time should match shift start time
        login_time = shift_start_time
        login_time_str = login_time.strftime('%Y-%m-%d %H:%M:%S')
        
        # Log detailed time information for debugging
        logger.info(f"TIME DEBUG - Rider {rider_id} time values:")
        logger.info(f"  Current SimPy time: {current_sim_time}")
        logger.info(f"  Creation time: {creation_time}")
        logger.info(f"  Shift start time: {shift_start_time.strftime('%Y-%m-%d %H:%M:%S')} ({shift_start_time.strftime('%I:%M %p')})")
        logger.info(f"  Shift end time: {shift_end_time.strftime('%Y-%m-%d %H:%M:%S')} ({shift_end_time.strftime('%I:%M %p')})")
        logger.info(f"  Login time: {login_time_str} ({login_time.strftime('%I:%M %p')})")
        
        # Create break schedule using SimPy time
        future_breaks, formatted_past_breaks, total_break_time = generate_break_schedule(
            rider_type, 
            shift_start_time, 
            shift_end_time
        )
        
        # Set rider attributes
        rider = {
            'id': rider_id,
            'current_lat': lat,
            'current_lon': lng,
            'status': 'available',
            'platform': platform,
            'is_qc_rider': is_qc_rider,
            'locked_darkstore': locked_darkstore,
            'current_order': None,
            'orders_completed': 0,
            'total_distance': 0,
            'first_mile_total': 0,
            'last_mile_total': 0,
            'empty_mile_total': 0,
            'avg_speed': 15.0,  # Set a reasonable default average speed
            'phase': 'available',
            'hex_id': h3.latlng_to_cell(lat, lng, 8),  # Add H3 hex initialization
            'creation_time': creation_time,
            'created_at': creation_time,  # Add created_at to match what metrics code expects
            'login_time': login_time_str,  # Add login_time using SimPy time model
            'spawn_time': delivery_state.env.now,  # Add spawn_time in SimPy time for accurate logged time tracking
            'rider_type': rider_type,  # Store as rider_type for metrics compatibility
            'type': rider_type,  # Keep original type field for backward compatibility
            'shift_start_time': shift_start_time.strftime('%Y-%m-%d %H:%M:%S'),
            'shift_end_time': shift_end_time.strftime('%Y-%m-%d %H:%M:%S'),
            'shift_pattern': shift_pattern,
            'shift_hours': shift_hours,
            'speed_factor': rider_speed_factor,
            'earnings_total': 0.0,  # Initialize earnings_total for frontend display
            'break_schedule': future_breaks,
            'next_break_index': 0,  # Index of the next scheduled break
            'on_break': False,
            'breaks_taken': formatted_past_breaks,  # Track actual breaks taken
            'total_break_time': total_break_time  # Track total time spent on breaks
        }
        
        # Validate rider data
        if not all(k in rider for k in ['id', 'current_lat', 'current_lon', 'status', 'phase']):
            logger.error(f"Missing required fields in rider data: {rider}")
            return None
            
        # Use thread-safe method to add rider to delivery state
        delivery_state.add_rider(rider_id, rider)

        # Initialize rider stats with thread-safe metrics update
        with delivery_state._riders_lock:
            if 'rider_stats' not in delivery_state.metrics:
                delivery_state.metrics['rider_stats'] = {}
            
            delivery_state.metrics['rider_stats'][rider_id] = {
                'trips': 0,
                'total_distance': 0.0,
                'total_time': 0.0,
                'first_mile_total': 0.0,
                'last_mile_total': 0.0,
                'empty_mile_total': 0.0,
                'avg_speed': 25.0,  # Set a reasonable default average speed
                'orders_completed': 0,
                'platform': platform,
                'type': rider_type,
                'rider_type': rider_type,  # Add rider_type for metrics compatibility
                'login_time': login_time_str,  # Add login_time to rider stats
                'active_time': 0.0,  # Initialize active_time
                'idle_time': 0.0,  # Initialize idle_time
                'shift_hours': shift_hours,
                'shift_pattern': shift_pattern,
                'break_time': 0.0  # Initialize break time
            }
            
        # Initialize rider earnings
        from .rider import initialize_rider_earnings
        initialize_rider_earnings(rider_id)

        # Track rider creation in metrics system
        track_rider_creation(rider_id, rider_type, current_sim_time)

        # Emit initial rider update
        emit_rider_update(rider_id, {
            'rider_id': rider_id,
            'lat': lat,
            'lon': lng,
            'status': 'available',
            'task': 'Waiting for orders',
            'phase': 'available',
            'platform': platform,
            'current_speed': 0,
            'avg_speed': 15.0,  # Include default avg_speed
            'type': rider_type,
            'shift_end_time': rider['shift_end_time'],
            'shift_pattern': shift_pattern,
            'login_time': login_time_str,  # Add login_time to ensure frontend has correct time
            'shift_start_time': rider['shift_start_time'],  # Add shift_start_time for consistency
            'shift_hours': shift_hours  # Add shift_hours for completeness
        })

        # Update darkstore rider count if QC rider
        if is_qc_rider and locked_darkstore:
            try:
                if locked_darkstore not in DARK_STORES:
                    logger.error(f"Invalid darkstore ID: {locked_darkstore}")
                    return None
                current_count = DARK_STORES[locked_darkstore]['locked_riders']
                update_darkstore_rider_count(locked_darkstore, current_count + 1)
            except KeyError as e:
                logger.error(f"Failed to update darkstore {locked_darkstore} rider count: {e}")
                return None
        
        # Start the break process for this rider
        if delivery_state.env:
            delivery_state.env.process(manage_rider_breaks(delivery_state.env, rider_id))

        # Update log message
        logger.info(f"Created new {rider_type} rider {rider_id} starting {shift_pattern} shift "
                   f"at {shift_start_time.strftime('%H:%M')}, ending {shift_end_time.strftime('%H:%M')}, "
                   f"{shift_hours:.1f}h total duration")
        return rider_id

    except Exception as e:
        logger.error(f"Error creating new rider: {e}")
        logger.error(traceback.format_exc())
        return None

def generate_shift_schedule(rider_type, current_time):
    """
    Generate a realistic shift schedule based on rider type and current time.
    
    The shift always starts at the current time (when rider is spawned),
    with the shift type and pattern determined by the current time of day.
    
    This function follows the SimPy time model - current_time should always be derived
    from SimPy's env.now using the simpy_now_to_datetime utility function.
    
    Args:
        rider_type: Type of rider ('full_time' or 'part_time')
        current_time: Current simulation time (datetime derived from SimPy time)
        
    Returns:
        Tuple of (shift_start_time, shift_end_time, shift_hours, shift_pattern)
    """
    # Ensure current_time is valid
    if not isinstance(current_time, datetime):
        logger.error(f"Invalid current_time: {current_time}, must be a datetime object")
        # Use a fallback in case of error
        if delivery_state.env:
            current_time = simpy_now_to_datetime(delivery_state.env.now)
        else:
            current_time = datetime.now()
            logger.warning("Using system time as fallback - not recommended")
    
    # Get the appropriate shift patterns for this rider type
    patterns = SHIFT_PATTERNS.get(rider_type, SHIFT_PATTERNS['full_time'])
    
    # Choose shift pattern based on time of day - riders only spawn during their typical shift hours
    if rider_type == 'full_time':
        if 5 <= current_time.hour < 10:  # Early morning (5 AM - 10 AM)
            shift_pattern = 'morning'
        elif 10 <= current_time.hour < 15:  # Midday (10 AM - 3 PM)
            shift_pattern = 'afternoon'
        else:  # Evening (3 PM - 8 PM) or night
            shift_pattern = 'evening'
    else:  # part_time
        if 10 <= current_time.hour < 13:  # Lunch hours (10 AM - 1 PM)
            shift_pattern = 'lunch'
        else:  # Dinner hours (4 PM - 7 PM) or other times
            shift_pattern = 'dinner'
    
    # Get pattern details
    pattern_details = patterns[shift_pattern]
    
    # Get shift duration with natural variation
    min_hours, max_hours = pattern_details['duration_range']
    shift_hours = min_hours + random.random() * (max_hours - min_hours)
    shift_hours = round(shift_hours * 2) / 2  # Round to nearest half hour
    
    # Set shift start time to current time (when rider is spawned)
    shift_start_time = current_time
    
    # Calculate end time from start time and duration
    shift_end_time = shift_start_time + timedelta(hours=shift_hours)
    
    # Validate chronological integrity of timestamps
    if not (shift_start_time <= current_time <= shift_end_time):
        logger.warning(f"Chronological integrity issue in shift schedule: " +
                      f"start={shift_start_time}, current={current_time}, end={shift_end_time}")
        # Attempt to fix the issue
        if shift_start_time > current_time:
            shift_start_time = current_time
        if shift_end_time < current_time:
            shift_end_time = current_time + timedelta(hours=1)
        shift_hours = (shift_end_time - shift_start_time).total_seconds() / 3600
    
    logger.info(f"Generated {rider_type} {shift_pattern} shift: Started {shift_start_time.strftime('%H:%M')}, "
                f"ending {shift_end_time.strftime('%H:%M')}, duration {shift_hours:.1f}h")
    
    return shift_start_time, shift_end_time, shift_hours, shift_pattern

def generate_break_schedule(rider_type, shift_start, shift_end):
    """
    Generate a realistic break schedule for a rider's shift.
    
    Since the rider's shift starts when they are spawned, all breaks
    are scheduled for the future.
    
    Args:
        rider_type: Type of rider ('full_time' or 'part_time')
        shift_start: Datetime of shift start
        shift_end: Datetime of shift end
        
    Returns:
        List of future break dictionaries with start_time and duration,
        list of past breaks (empty now since shift starts at spawn time),
        and total break time (0 initially)
    """
    future_breaks = []
    # No past breaks since shift starts now
    past_breaks = []
    total_break_time = 0
    
    # Get current time from simulation using SimPy utility
    if delivery_state.env is None:
        logger.error("SimPy environment not initialized")
        return [], [], 0
        
    current_time = simpy_now_to_datetime(delivery_state.env.now)
    
    shift_duration = (shift_end - shift_start).total_seconds()
    break_pattern = BREAK_PATTERNS.get(rider_type, BREAK_PATTERNS['part_time'])
    
    # Short breaks
    short_break_pattern = break_pattern['short_breaks']
    min_breaks, max_breaks = short_break_pattern['count']
    num_short_breaks = random.randint(min_breaks, max_breaks)
    
    earliest_time = shift_start + timedelta(seconds=shift_duration * short_break_pattern['earliest_percent'])
    latest_time = shift_start + timedelta(seconds=shift_duration * short_break_pattern['latest_percent'])
    
    # If we have a very short shift, don't schedule too many breaks
    if shift_duration < 3600 * 4:  # Less than 4 hours
        num_short_breaks = min(num_short_breaks, 1)
    
    for i in range(num_short_breaks):
        break_minutes = random.randint(short_break_pattern['duration'][0], 
                                     short_break_pattern['duration'][1])
        
        # Calculate a random time for this break
        if earliest_time >= latest_time:
            break_time = earliest_time
        else:
            # Random time between earliest and latest
            seconds_range = int((latest_time - earliest_time).total_seconds())
            if seconds_range > 0:
                random_seconds = random.randint(0, seconds_range)
                break_time = earliest_time + timedelta(seconds=random_seconds)
            else:
                break_time = earliest_time
        
        break_item = {
            'type': 'short_break',
            'start_time': break_time,
            'duration': break_minutes * 60  # Convert to seconds
        }
        
        # All breaks are in the future since shift starts now
        future_breaks.append(break_item)
    
    # Meal break
    meal_break_pattern = break_pattern['meal_break']
    if random.random() < meal_break_pattern['probability']:
        # Calculate meal break time
        earliest_meal = shift_start + timedelta(seconds=shift_duration * meal_break_pattern['earliest_percent'])
        latest_meal = shift_start + timedelta(seconds=shift_duration * meal_break_pattern['latest_percent'])
        
        meal_minutes = random.randint(meal_break_pattern['duration'][0], 
                                     meal_break_pattern['duration'][1])
        
        # Calculate a random time for the meal break
        if earliest_meal >= latest_meal:
            meal_time = earliest_meal
        else:
            # Random time between earliest and latest
            seconds_range = int((latest_meal - earliest_meal).total_seconds())
            if seconds_range > 0:
                random_seconds = random.randint(0, seconds_range)
                meal_time = earliest_meal + timedelta(seconds=random_seconds)
            else:
                meal_time = earliest_meal
        
        break_item = {
            'type': 'meal_break',
            'start_time': meal_time,
            'duration': meal_minutes * 60  # Convert to seconds
        }
        
        # All breaks are in the future since shift starts now
        future_breaks.append(break_item)
    
    # Sort breaks by start time
    future_breaks.sort(key=lambda x: x['start_time'])
    
    # Adjust future break times to avoid overlaps
    for i in range(1, len(future_breaks)):
        prev_break_end = future_breaks[i-1]['start_time'] + timedelta(seconds=future_breaks[i-1]['duration'])
        # Add a 15-minute buffer between breaks
        min_next_start = prev_break_end + timedelta(minutes=15)
        
        if future_breaks[i]['start_time'] < min_next_start:
            future_breaks[i]['start_time'] = min_next_start
    
    # Format datetime objects to strings for future breaks
    for break_item in future_breaks:
        break_item['start_time'] = break_item['start_time'].strftime('%Y-%m-%d %H:%M:%S')
    
    return future_breaks, past_breaks, total_break_time

# ----- Rider Shift and Break Management -----

def manage_rider_breaks(env, rider_id):
    """
    SimPy process to manage rider breaks according to their schedule.
    
    Args:
        env: SimPy environment
        rider_id: ID of the rider to manage breaks for
        
    Yields:
        SimPy timeout events
    """
    try:
        # Wait a bit for the simulation to stabilize
        yield env.timeout(60)
        
        while delivery_state.is_running:
            rider = delivery_state.get_rider(rider_id)
            
            # Exit if rider doesn't exist or is offline
            if not rider or rider.get('status') == 'offline':
                return
            
            # Check if rider has breaks scheduled
            if 'break_schedule' not in rider or not rider['break_schedule']:
                # No breaks scheduled, wait and check again later
                yield env.timeout(300)  # Check every 5 minutes
                continue
                
            # Get the next scheduled break
            next_break_index = rider.get('next_break_index', 0)
            if next_break_index >= len(rider['break_schedule']):
                # No more breaks to take, wait until end of shift
                shift_end_time = datetime.strptime(rider['shift_end_time'], '%Y-%m-%d %H:%M:%S')
                current_time = simpy_now_to_datetime(env.now)
                
                if current_time >= shift_end_time:
                    # Shift has ended, exit break management
                    return
                
                # Wait until shift end - convert to SimPy seconds
                seconds_to_shift_end = (shift_end_time - current_time).total_seconds()
                yield env.timeout(seconds_to_shift_end)
                continue
            
            next_break = rider['break_schedule'][next_break_index]
            
            # Convert break start time to datetime if it's a string
            break_start_time = next_break['start_time']
            if isinstance(break_start_time, str):
                break_start_time = datetime.strptime(break_start_time, '%Y-%m-%d %H:%M:%S')
                
            # Get current time using SimPy utility
            current_time = simpy_now_to_datetime(env.now)
            
            # Calculate time until next break - convert to SimPy seconds
            seconds_to_break = (break_start_time - current_time).total_seconds()
            
            if seconds_to_break > 0:
                # Wait until break time using SimPy timeout
                yield env.timeout(seconds_to_break)
            
            # Recapture rider state after waiting
            rider = delivery_state.get_rider(rider_id)
            if not rider or rider.get('status') == 'offline':
                return
                
            # Only take break if rider is available and not on another break
            if rider.get('status') == 'available' and not rider.get('on_break', False):
                # Take the break
                yield from take_break(env, rider_id, next_break)
                
                # Update the next break index
                rider = delivery_state.get_rider(rider_id)
                if rider:
                    rider['next_break_index'] = next_break_index + 1
            else:
                # Rider is busy, check if we should postpone or skip the break
                current_time = simpy_now_to_datetime(env.now)
                shift_end_time = datetime.strptime(rider['shift_end_time'], '%Y-%m-%d %H:%M:%S')
                
                # Skip break if less than 1 hour left in shift or if more than 1 hour past scheduled time
                if ((shift_end_time - current_time).total_seconds() < 3600 or 
                    (current_time - break_start_time).total_seconds() > 3600):
                    # Skip this break
                    logger.info(f"Rider {rider_id} skipping break due to timing constraints")
                    rider['next_break_index'] = next_break_index + 1
                else:
                    # Postpone break by 15 minutes
                    logger.info(f"Rider {rider_id} postponing break by 15 minutes")
                    yield env.timeout(900)  # 15 minutes
            
            # Wait a short time before checking again
            yield env.timeout(60)
            
    except Exception as e:
        logger.error(f"Error in manage_rider_breaks for rider {rider_id}: {e}")
        logger.error(traceback.format_exc())

def take_break(env, rider_id, break_info):
    """
    SimPy process to make a rider take a break.
    
    Args:
        env: SimPy environment
        rider_id: ID of the rider taking a break
        break_info: Dictionary with break details
        
    Yields:
        SimPy timeout events
    """
    try:
        rider = delivery_state.get_rider(rider_id)
        if not rider:
            return
        
        # Record previous state to return to after break
        previous_state = rider.get('status', RIDER_STATES['AVAILABLE'])
        previous_task = rider.get('task', 'Waiting for orders')
        
        # Set rider as on break
        rider['status'] = RIDER_STATES['ON_BREAK']
        rider['on_break'] = True
        rider['phase'] = 'on_break'
        
        # Record break start time using SimPy as time authority
        break_start_simpy_time = env.now
        break_start_time = get_simpy_now_formatted()
        
        # Determine break type for display
        break_type = break_info.get('type', 'break')
        break_display_name = "Meal Break" if break_type == 'meal_break' else "Short Break"
        
        # Record state transition
        from .rider import record_state_transition
        record_state_transition(rider_id, previous_state, RIDER_STATES['ON_BREAK'])
        
        # Emit rider update for break
        emit_rider_update(rider_id, {
            'rider_id': rider_id,
            'lat': rider['current_lat'],
            'lon': rider['current_lon'],
            'status': RIDER_STATES['ON_BREAK'],
            'task': f"On {break_display_name}",
            'phase': 'on_break',
            'current_order': None,
            'timestamp': break_start_time,
            'avg_speed': rider.get('avg_speed', 15.0)
        })
        
        logger.info(f"Rider {rider_id} started {break_display_name} at {break_start_time}")
        
        # Wait for the break duration using SimPy timeout
        break_duration = break_info.get('duration', 600)  # Default to 10 minutes
        yield env.timeout(break_duration)
        
        # Recapture rider state after break
        rider = delivery_state.get_rider(rider_id)
        if not rider:
            return
            
        # Calculate actual break duration using SimPy time
        break_end_simpy_time = env.now
        break_duration_taken = break_end_simpy_time - break_start_simpy_time
        
        # Store break record with SimPy-derived timestamps
        if 'breaks_taken' not in rider:
            rider['breaks_taken'] = []
            
        rider['breaks_taken'].append({
            'type': break_type,
            'start_time': break_start_time,
            'duration': break_duration_taken,
            'end_time': get_simpy_now_formatted()
        })
        
        # Update total break time
        rider['total_break_time'] = rider.get('total_break_time', 0) + break_duration_taken
        
        # Update rider statistics
        with delivery_state._riders_lock:
            if rider_id in delivery_state.metrics['rider_stats']:
                # Add break time to rider stats
                delivery_state.metrics['rider_stats'][rider_id]['break_time'] = rider.get('total_break_time', 0)
        
        # Return rider to previous state
        rider['status'] = previous_state
        rider['on_break'] = False
        rider['phase'] = previous_state
        
        # Record state transition back
        record_state_transition(rider_id, RIDER_STATES['ON_BREAK'], previous_state)
        
        # Emit rider update for break end
        emit_rider_update(rider_id, {
            'rider_id': rider_id,
            'lat': rider['current_lat'],
            'lon': rider['current_lon'],
            'status': previous_state,
            'task': previous_task,
            'phase': previous_state,
            'current_order': None,
            'timestamp': get_simpy_now_formatted(),
            'avg_speed': rider.get('avg_speed', 15.0)
        })
        
        logger.info(f"Rider {rider_id} finished {break_display_name} after {break_duration_taken/60:.1f} minutes")
        
    except Exception as e:
        logger.error(f"Error during rider break: {e}")
        logger.error(traceback.format_exc())
        
        # Ensure rider returns to available state if break process fails
        try:
            rider = delivery_state.get_rider(rider_id)
            if rider and rider.get('on_break', False):
                rider['status'] = RIDER_STATES['AVAILABLE']
                rider['on_break'] = False
                rider['phase'] = RIDER_STATES['AVAILABLE']
                
                # Emit update to ensure UI consistency
                emit_rider_update(rider_id, {
                    'rider_id': rider_id,
                    'lat': rider['current_lat'],
                    'lon': rider['current_lon'],
                    'status': RIDER_STATES['AVAILABLE'],
                    'task': 'Available for orders',
                    'phase': RIDER_STATES['AVAILABLE'],
                    'current_order': None,
                    'timestamp': get_simpy_now_formatted(),
                    'avg_speed': rider.get('avg_speed', 15.0)
                })
        except Exception as recovery_error:
            logger.error(f"Error recovering from break failure: {recovery_error}")

def check_rider_shifts(env):
    """
    SimPy process to periodically check for riders whose shifts have ended.
    
    This process represents the real-world behavior where riders log off
    at the end of their shift or when they've reached their distance limit.
    
    Args:
        env: SimPy environment
        
    Yields:
        SimPy timeout events
    """
    logger.info("Starting rider shift management process")
    
    # Check every minute (60 seconds in simulation time)
    CHECK_INTERVAL = 60
    
    # Wait a bit before first check to let simulation initialize
    yield env.timeout(60)
    
    while delivery_state.is_running:
        try:
            # Get current simulation time using SimPy utility
            current_time = simpy_now_to_datetime(env.now)
            current_time_str = current_time.strftime('%Y-%m-%d %H:%M:%S')
            
            # List of riders to log off
            riders_to_log_off = []
            
            # Check all riders
            with delivery_state._riders_lock:
                for rider_id, rider in list(delivery_state.riders.items()):
                    # Skip riders who are already offline
                    if rider.get('status') == 'offline':
                        continue
                    
                    # Check if rider has exceeded 200km total distance
                    rider_stats = delivery_state.metrics['rider_stats'].get(rider_id, {})
                    total_distance = rider_stats.get('total_distance', 0)
                    if total_distance > MAX_DAILY_DISTANCE:
                        logger.info(f"Rider {rider_id} has traveled {total_distance:.2f}km, exceeding daily limit. Ending shift.")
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
                                shift_pattern = rider.get('shift_pattern', '')
                                rider_type = rider.get('type', 'unknown')
                                logger.info(f"{rider_type.capitalize()} rider {rider_id}'s {shift_pattern} shift "
                                           f"ending in less than 15 minutes. No new orders will be assigned.")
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
                            shift_pattern = rider.get('shift_pattern', '')
                            rider_type = rider.get('type', 'unknown')
                            logger.info(f"Extending {rider_type} rider {rider_id}'s {shift_pattern} shift "
                                      f"to complete current order {rider.get('current_order')}")
                            rider['shift_extended_for_completion'] = True
                            # Skip logging off this rider for now
                            continue
                    
                    # Log off the rider
                    rider_type = rider.get('type', 'unknown')
                    shift_pattern = rider.get('shift_pattern', '')
                    
                    # Check if this was due to distance limit
                    rider_stats = delivery_state.metrics['rider_stats'].get(rider_id, {})
                    total_distance = rider_stats.get('total_distance', 0)
                    
                    # Calculate shift duration
                    shift_start_time = datetime.strptime(rider.get('shift_start_time', current_time_str), '%Y-%m-%d %H:%M:%S')
                    shift_duration_hours = (current_time - shift_start_time).total_seconds() / 3600
                    
                    if total_distance > MAX_DAILY_DISTANCE:
                        logger.info(f"{rider_type.capitalize()} rider {rider_id}'s {shift_pattern} shift ended after "
                                   f"{shift_duration_hours:.1f}h due to exceeding distance limit ({total_distance:.2f}km). Logging off.")
                    else:
                        logger.info(f"{rider_type.capitalize()} rider {rider_id}'s {shift_pattern} shift ended after "
                                   f"{shift_duration_hours:.1f}h. Logging off.")
                    
                    log_off_rider(rider_id)
            
            if riders_to_log_off:
                # Update metrics after logging off riders
                update_metrics()
                logger.info(f"Logged off {len(riders_to_log_off)} riders whose shifts ended")
            
            # Wait for the next check interval using SimPy timeout
            yield env.timeout(CHECK_INTERVAL)
            
        except Exception as e:
            logger.error(f"Error checking rider shifts: {e}")
            logger.error(traceback.format_exc())
            # Wait a bit before trying again
            yield env.timeout(CHECK_INTERVAL)

def log_off_rider(rider_id):
    """
    Log off a rider, changing their status to 'offline' and recording the state transition.
    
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
            
            # Get current SimPy time using utility function
            timestamp = None
            if delivery_state.env:
                timestamp = simpy_now_to_datetime(delivery_state.env.now)
                logoff_time_str = timestamp.strftime('%Y-%m-%d %H:%M:%S')
            else:
                # Fallback if no SimPy env, but log a warning
                logger.warning("SimPy environment not initialized, using system time as fallback")
                logoff_time_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                
            # Update rider status
            rider['status'] = 'offline'
            rider['phase'] = 'offline'
            rider['logoff_time'] = logoff_time_str
            
            # Record state transition
            from .rider import record_state_transition
            record_state_transition(rider_id, previous_state, 'offline')
            
            # Track rider log-off in metrics system
            track_rider_log_off(rider_id, rider_type, timestamp)
            
            # Update rider stats with logoff time
            if rider_id in delivery_state.metrics.get('rider_stats', {}):
                delivery_state.metrics['rider_stats'][rider_id]['logoff_time'] = logoff_time_str
                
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
            emit_rider_update(rider_id, {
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

# ----- Wrapper Functions for Compatibility -----

def remove_rider(rider_id):
    """
    Remove a rider completely from the simulation.
    Different from log_off which keeps the rider in the system but marks as offline.
    
    Args:
        rider_id: The ID of the rider to remove
    """
    try:
        with delivery_state._riders_lock:
            if rider_id in delivery_state.riders:
                rider = delivery_state.riders[rider_id]
                if rider.get('is_qc_rider') and rider.get('locked_darkstore'):
                    store_id = rider['locked_darkstore']
                    if store_id in DARK_STORES:
                        current_count = DARK_STORES[store_id]['locked_riders']
                        update_darkstore_rider_count(store_id, max(0, current_count - 1))

                del delivery_state.riders[rider_id]
                socketio.emit('remove_rider', {'rider_id': rider_id})

    except Exception as e:
        logger.error(f"Error removing rider: {e}")
        logger.error(traceback.format_exc())

def initialize_rider_lifecycle_processes(env):
    """
    Initialize all rider lifecycle management processes in the SimPy environment.
    
    Args:
        env: SimPy environment
    """
    if env is None:
        logger.error("Cannot initialize rider lifecycle processes: SimPy environment is None")
        return
        
    # Start the rider shift check process using SimPy's process facility
    env.process(check_rider_shifts(env))
    
    logger.info("Rider lifecycle management processes initialized") 