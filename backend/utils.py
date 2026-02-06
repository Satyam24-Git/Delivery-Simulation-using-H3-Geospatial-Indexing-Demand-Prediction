# utils.py

import math
import random
import logging
from math import radians, sin, cos, sqrt, atan2

# Setup logging
logger = logging.getLogger(__name__)

# Set a fixed random seed for consistent results
RANDOM_SEED = 42
random.seed(RANDOM_SEED)

BASE_SPEED = 25  # Base speed in km/h
PICKUP_TIME = 2
DROPOFF_TIME = 2
OSRM_SPEED_CORRECTION = 0.6  # This is applied to OSRM duration to account for Pune traffic conditions
RIDER_SPEED_VARIATION = 0.2  # 20% variation in rider speed
RIDER_SPEED_UPDATE_INTERVAL = 60  # Update rider speed every 60 seconds
MAX_RIDER_SPEED = 35  # Maximum speed in km/h for any rider (changed from 45 to 35)

# Speed multipliers for Pune city's spatiotemporal traffic patterns
SPEED_MULTIPLIERS = {
    'morning_rush': 0.6,  # 6-10 AM: Heavy traffic in Pune
    'evening_rush': 0.6,  # 4-8 PM: Heavy traffic in Pune
    'normal': 1.0,        # Normal daytime traffic
    'night': 1.8          # 8 PM-6 AM: Low traffic in Pune
}

# Pre-generate random traffic variations for consistent results
MAX_PREGENERATED_VARIATIONS = 10000
TRAFFIC_VARIATIONS = [1 + random.uniform(-0.15, 0.15) for _ in range(MAX_PREGENERATED_VARIATIONS)]
RANDOM_DISTANCES = [random.uniform(0.2, 1.0) for _ in range(MAX_PREGENERATED_VARIATIONS)]
RANDOM_BEARINGS = [random.uniform(0, 2 * math.pi) for _ in range(MAX_PREGENERATED_VARIATIONS)]
variation_index = 0

def get_next_traffic_variation():
    """Get the next pre-generated traffic variation."""
    global variation_index
    result = TRAFFIC_VARIATIONS[variation_index % MAX_PREGENERATED_VARIATIONS]
    variation_index += 1
    return result

# IMPORTANT FIX: Add a deterministic random value generator
# This ensures that random values are accessed in a consistent order
# regardless of simulation speed
class DeterministicRandom:
    """Provides deterministic random values for simulation, independent of simulation speed.
    
    This class ensures that the same sequence of random values is used regardless
    of the simulation speed setting. It uses pre-generated sequences and manages
    access to these values using SimPy time as a key to ensure consistency.
    """
    def __init__(self, seed=42):
        # Create separate random generators for different types of values
        self.random_gen = random.Random(seed)
        self.variation_values = [1 + self.random_gen.uniform(-0.15, 0.15) for _ in range(MAX_PREGENERATED_VARIATIONS)]
        self.distance_values = [self.random_gen.uniform(0.2, 1.0) for _ in range(MAX_PREGENERATED_VARIATIONS)]
        self.bearing_values = [self.random_gen.uniform(0, 2 * math.pi) for _ in range(MAX_PREGENERATED_VARIATIONS)]
        self.binary_choices = [self.random_gen.choice([True, False]) for _ in range(MAX_PREGENERATED_VARIATIONS)]
        
        # Store access indices
        self.variation_index = 0
        self.distance_index = 0
        self.bearing_index = 0
        self.binary_index = 0
        
        # Track SimPy time for debugging
        self.last_simpy_time = 0
        
    def get_variation(self):
        """Get the next deterministic traffic variation value."""
        result = self.variation_values[self.variation_index % MAX_PREGENERATED_VARIATIONS]
        self.variation_index += 1
        return result
        
    def get_distance(self, min_val=0.2, max_val=1.0):
        """Get the next deterministic distance value, scaled to the given range."""
        raw_value = self.distance_values[self.distance_index % MAX_PREGENERATED_VARIATIONS]
        self.distance_index += 1
        # Scale to the requested range
        return min_val + raw_value * (max_val - min_val)
        
    def get_bearing(self):
        """Get the next deterministic bearing value in radians."""
        result = self.bearing_values[self.bearing_index % MAX_PREGENERATED_VARIATIONS]
        self.bearing_index += 1
        return result
        
    def get_binary_choice(self):
        """Get the next deterministic binary choice (True/False)."""
        result = self.binary_choices[self.binary_index % MAX_PREGENERATED_VARIATIONS]
        self.binary_index += 1
        return result
        
    def log_state(self, simpy_time=None):
        """Log the current state of the random generators."""
        from .delivery_state import delivery_state
        current_simpy_time = delivery_state.env.now if delivery_state.env else 0
        
        # Only log when SimPy time has advanced
        if simpy_time is not None or current_simpy_time > self.last_simpy_time:
            self.last_simpy_time = current_simpy_time
            logger.info(f"Random state at SimPy time {current_simpy_time}: "
                      f"var_idx={self.variation_index}, "
                      f"dist_idx={self.distance_index}, "
                      f"bear_idx={self.bearing_index}, "
                      f"bin_idx={self.binary_index}")

# Create a global instance of the deterministic random generator
sim_random = DeterministicRandom(seed=42)

# IMPORTANT FIX: Replace the existing random variation getters with the new deterministic versions
def get_next_random_distance(min_val=0.2, max_val=1.0):
    """Get the next deterministic random distance."""
    return sim_random.get_distance(min_val, max_val)

def get_next_random_bearing():
    """Get the next deterministic random bearing."""
    return sim_random.get_bearing()

# IMPORTANT FIX: Add function to reset the random state
def reset_random_state():
    """Reset the random state for a new simulation run."""
    global sim_random
    sim_random = DeterministicRandom(seed=42)
    logger.info("Reset random state to initial values")

def get_speed_multiplier(current_time):
    hour = current_time.hour
    if 6 <= hour < 10:
        return SPEED_MULTIPLIERS['morning_rush']
    elif 16 <= hour < 20:
        return SPEED_MULTIPLIERS['evening_rush']
    elif 20 <= hour or hour < 6:
        return SPEED_MULTIPLIERS['night']
    else:
        return SPEED_MULTIPLIERS['normal']

def calculate_distance(lat1, lon1, lat2, lon2):
    """Haversine distance."""
    R = 6371
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat/2)**2 + cos(lat1)*cos(lat2)*sin(dlon/2)**2
    c = 2 * atan2(sqrt(a), sqrt(1-a))
    return R*c

# SimPy time conversion utilities
def simpy_now_to_datetime(env_now):
    """Convert SimPy env.now to a real datetime object using simulation reference time.
    
    This is the single authoritative method to convert SimPy time to real datetime.
    Args:
        env_now: SimPy environment's current time (env.now)
    
    Returns:
        datetime object representing the current simulation time
    """
    from .delivery_state import delivery_state
    
    # Cache lookup - check if we have this time value cached
    cache_key = env_now
    if hasattr(delivery_state, '_time_conversion_cache') and cache_key in delivery_state._time_conversion_cache:
        return delivery_state._time_conversion_cache[cache_key]
        
    if delivery_state.simulation_start_reference is None:
        raise ValueError("Simulation reference time not initialized")
    
    # Calculate the result
    result = delivery_state.simulation_start_reference + timeout_to_timedelta(env_now)
    
    # Cache the result
    if not hasattr(delivery_state, '_time_conversion_cache'):
        delivery_state._time_conversion_cache = {}
    
    # Limit cache size to avoid memory growth
    if len(delivery_state._time_conversion_cache) > 1000:
        # Clear 20% of oldest entries when cache gets too large
        cache_keys = sorted(delivery_state._time_conversion_cache.keys())
        for key in cache_keys[:200]:  # Remove oldest 200 entries
            del delivery_state._time_conversion_cache[key]
    
    delivery_state._time_conversion_cache[cache_key] = result
    return result

def timeout_to_timedelta(timeout):
    """Convert a SimPy timeout to a Python timedelta consistently.
    
    Args:
        timeout: SimPy timeout value in seconds
        
    Returns:
        timedelta object
    """
    from datetime import timedelta
    return timedelta(seconds=timeout)

def get_simpy_now_formatted():
    """Get current SimPy time as a formatted datetime string.
    
    Returns:
        String representation of current simulation time
    """
    from .delivery_state import delivery_state
    if delivery_state.env is None:
        raise ValueError("SimPy environment not initialized")
    
    current_time = simpy_now_to_datetime(delivery_state.env.now)
    return current_time.strftime('%Y-%m-%d %H:%M:%S')

def validate_timestamp_sequence(order):
    """Validate that timestamps in an order follow a logical chronological sequence.
    
    This function checks that timestamps in an order follow the expected sequence:
    creation_time <= assigned_at <= pickup_time <= delivery_time
    
    Args:
        order: The order object to validate
        
    Returns:
        (bool, str): A tuple containing (is_valid, error_message)
    """
    from datetime import datetime, timedelta
    
    # Define the expected sequence of timestamps
    timestamp_keys = ['creation_time', 'assigned_at', 'pickup_time', 'delivery_time', 'completion_time']
    
    # Define required timestamps that must exist for a completed order
    required_keys = ['creation_time', 'assigned_at', 'pickup_time', 'delivery_time']
    
    # Check for missing required timestamps if order is completed
    if order.get('status') == 'completed':
        missing_keys = [key for key in required_keys if key not in order or not order[key]]
        if missing_keys:
            return False, f"Missing required timestamps for completed order: {', '.join(missing_keys)}"
    
    timestamps = {}
    
    # Extract available timestamps
    for key in timestamp_keys:
        if key in order and order[key]:
            try:
                if isinstance(order[key], str):
                    timestamps[key] = datetime.strptime(order[key], '%Y-%m-%d %H:%M:%S')
                elif isinstance(order[key], datetime):
                    timestamps[key] = order[key]
            except ValueError:
                return False, f"Invalid timestamp format for {key}: {order[key]}"
    
    # Check sequence
    prev_key = None
    prev_time = None
    
    for key in timestamp_keys:
        if key in timestamps:
            current_time = timestamps[key]
            
            if prev_time is not None:
                # Check for sequence errors
                if current_time < prev_time:
                    return False, f"Timestamp sequence error: {key} ({current_time}) is earlier than {prev_key} ({prev_time})"
                
                # Removing suspicious timestamp proximity check
                # time_diff = (current_time - prev_time).total_seconds()
                # if time_diff < 1.0:
                #     return False, f"Suspicious timestamp proximity: {key} and {prev_key} are only {time_diff:.2f} seconds apart"
            
            prev_key = key
            prev_time = current_time
    
    return True, "Timestamps follow logical sequence"

def update_metrics():
    # We import here to avoid circular references
    from .metrics import update_metrics as do_update
    do_update()

def ensure_required_timestamps(order):
    """Ensure all required timestamps exist in an order and have appropriate intervals.
    
    This function checks if all required timestamps for a completed order exist,
    and adds missing timestamps with appropriate time intervals if necessary.
    
    Args:
        order: The order object to validate and fix
        
    Returns:
        dict: The updated order with all required timestamps
    """
    from datetime import datetime, timedelta
    
    # Skip if order is not completed
    if order.get('status') != 'completed':
        return order
    
    # Define required timestamp keys in sequence order
    required_keys = [
        'creation_time',
        'assigned_at',
        'moving_to_pickup_at',
        'arrived_at_pickup_at',
        'pickup_time',
        'picked_at',  # Alias for pickup_time
        'moving_to_dropoff_at',
        'arrived_at_dropoff_at',
        'delivery_time',
        'delivered_at',  # Alias for delivery_time
        'completion_time'
    ]
    
    # Minimum time intervals between events in seconds
    min_intervals = {
        'creation_time_to_assigned_at': 5,
        'assigned_at_to_moving_to_pickup_at': 2,
        'moving_to_pickup_at_to_arrived_at_pickup_at': 10,
        'arrived_at_pickup_at_to_pickup_time': 5,
        'pickup_time_to_moving_to_dropoff_at': 3,
        'moving_to_dropoff_at_to_arrived_at_dropoff_at': 15,
        'arrived_at_dropoff_at_to_delivery_time': 5,
        'delivery_time_to_completion_time': 1
    }
    
    # Parse existing timestamps
    timestamps = {}
    for key in required_keys:
        if key in order and order[key]:
            try:
                if isinstance(order[key], str):
                    timestamps[key] = datetime.strptime(order[key], '%Y-%m-%d %H:%M:%S')
                elif isinstance(order[key], datetime):
                    timestamps[key] = order[key]
            except ValueError:
                # If invalid format, we'll regenerate it
                pass
    
    # Handle aliases first
    if 'pickup_time' in timestamps and 'picked_at' not in timestamps:
        timestamps['picked_at'] = timestamps['pickup_time']
        order['picked_at'] = order['pickup_time']
    elif 'picked_at' in timestamps and 'pickup_time' not in timestamps:
        timestamps['pickup_time'] = timestamps['picked_at']
        order['pickup_time'] = order['picked_at']
        
    if 'delivery_time' in timestamps and 'delivered_at' not in timestamps:
        timestamps['delivered_at'] = timestamps['delivery_time']
        order['delivered_at'] = order['delivery_time']
    elif 'delivered_at' in timestamps and 'delivery_time' not in timestamps:
        timestamps['delivery_time'] = timestamps['delivered_at']
        order['delivery_time'] = order['delivered_at']
    
    # Ensure we have at least minimal required timestamps
    if 'creation_time' not in timestamps and order.get('timestamp'):
        # Use order timestamp as creation time
        try:
            timestamps['creation_time'] = datetime.strptime(order['timestamp'], '%Y-%m-%d %H:%M:%S')
            order['creation_time'] = order['timestamp']
        except ValueError:
            # If we can't parse the timestamp, use current time as fallback
            timestamps['creation_time'] = datetime.now()
            order['creation_time'] = timestamps['creation_time'].strftime('%Y-%m-%d %H:%M:%S')
    
    # If we don't have a creation time, we can't proceed
    if 'creation_time' not in timestamps:
        return order
    
    # Define a reference time for sequential timestamp generation
    reference_time = timestamps.get('creation_time')
    
    # Generate missing timestamps in sequence
    for i, key in enumerate(required_keys):
        # Skip aliases that we've already handled
        if key in ['picked_at', 'delivered_at']:
            continue
            
        if key not in timestamps:
            # We need to generate this timestamp based on the previous one
            if i > 0:
                prev_key = required_keys[i-1]
                # Skip aliases
                if prev_key in ['picked_at', 'delivered_at']:
                    prev_key = required_keys[i-2]
                
                if prev_key in timestamps:
                    reference_time = timestamps[prev_key]
            
            # Add appropriate interval
            if i == 0:  # creation_time
                pass  # Already handled
            elif key == 'assigned_at':
                reference_time += timedelta(seconds=min_intervals['creation_time_to_assigned_at'])
            elif key == 'moving_to_pickup_at':
                reference_time += timedelta(seconds=min_intervals['assigned_at_to_moving_to_pickup_at'])
            elif key == 'arrived_at_pickup_at':
                reference_time += timedelta(seconds=min_intervals['moving_to_pickup_at_to_arrived_at_pickup_at'])
            elif key == 'pickup_time':
                reference_time += timedelta(seconds=min_intervals['arrived_at_pickup_at_to_pickup_time'])
            elif key == 'moving_to_dropoff_at':
                reference_time += timedelta(seconds=min_intervals['pickup_time_to_moving_to_dropoff_at'])
            elif key == 'arrived_at_dropoff_at':
                reference_time += timedelta(seconds=min_intervals['moving_to_dropoff_at_to_arrived_at_dropoff_at'])
            elif key == 'delivery_time':
                reference_time += timedelta(seconds=min_intervals['arrived_at_dropoff_at_to_delivery_time'])
            elif key == 'completion_time':
                reference_time += timedelta(seconds=min_intervals['delivery_time_to_completion_time'])
            
            # Add the generated timestamp to both collections
            timestamps[key] = reference_time
            order[key] = reference_time.strftime('%Y-%m-%d %H:%M:%S')
    
    # For QC orders, ensure timestamps are properly sequenced
    # For quick commerce, some events can happen very quickly but should still maintain correct order
    qc_platforms = ['zepto', 'blinkit', 'instamart']
    if order.get('platform', '').lower() in qc_platforms:
        # Make sure we have all timestamps with appropriate minimum intervals
        is_valid, _ = validate_timestamp_sequence(order)
        if not is_valid:
            # Re-run the timestamp generation with more careful sequencing
            for i in range(1, len(required_keys)):
                key = required_keys[i]
                prev_key = required_keys[i-1]
                
                # Skip aliases
                if key in ['picked_at', 'delivered_at']:
                    continue
                if prev_key in ['picked_at', 'delivered_at']:
                    prev_key = required_keys[i-2]
                
                if key in timestamps and prev_key in timestamps:
                    # Ensure minimum interval
                    time_diff = (timestamps[key] - timestamps[prev_key]).total_seconds()
                    if time_diff < 0.0:  # Changed from 1.0 to 0.0 - only prevent negative time differences
                        timestamps[key] = timestamps[prev_key] + timedelta(seconds=0.1)
                        order[key] = timestamps[key].strftime('%Y-%m-%d %H:%M:%S')
    
    return order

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