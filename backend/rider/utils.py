"""
Utilities for rider operations to avoid circular imports.
"""

import logging
import random
import time
from datetime import datetime

# Re-export utilities from parent module
from ..utils import (
    simpy_now_to_datetime,
    get_simpy_now_formatted,
    BASE_SPEED,
    get_speed_multiplier,
    OSRM_SPEED_CORRECTION,
    MAX_RIDER_SPEED,
    calculate_distance,
    format_datetime
)

logger = logging.getLogger(__name__)

class SimRandom:
    """
    Deterministic random number generator for simulation.
    This ensures consistent behavior regardless of simulation speed.
    """
    def __init__(self, seed=42):
        self.random = random.Random(seed)
        self.state_log = {}
        
    def get_binary_choice(self, probability=0.5):
        """Get a binary choice (True/False) with given probability."""
        return self.random.random() < probability
        
    def get_float(self, min_val=0.0, max_val=1.0):
        """Get a random float within the given range."""
        return self.random.uniform(min_val, max_val)
        
    def get_int(self, min_val=0, max_val=100):
        """Get a random integer within the given range."""
        return self.random.randint(min_val, max_val)
        
    def choice(self, items):
        """Get a random item from the given list."""
        if not items:
            return None
        return self.random.choice(items)
        
    def sample(self, items, k=1):
        """Get k random items from the given list."""
        if not items or k <= 0:
            return []
        return self.random.sample(items, min(k, len(items)))
        
    def log_state(self, timestamp):
        """Log the current state of the random generator."""
        self.state_log[timestamp] = self.random.getstate()
        return self.state_log[timestamp]
        
    def set_state(self, timestamp):
        """Set the random generator state to a previously logged state."""
        if timestamp in self.state_log:
            self.random.setstate(self.state_log[timestamp])
            return True
        return False

# Create a singleton instance
sim_random = SimRandom()

def rider_hourly_rate(rider_type="full_time", platform=None):
    """
    Determine hourly earnings rate for a rider based on their type and platform.
    
    Args:
        rider_type: Type of rider (full_time, part_time)
        platform: Optional platform the rider works for
        
    Returns:
        float: Hourly rate in currency units
    """
    # Base hourly rates by rider type
    base_rates = {
        "full_time": 200.0,
        "part_time": 180.0
    }
    
    # Platform-specific modifiers
    platform_modifiers = {
        "zepto": 1.1,
        "blinkit": 1.05,
        "instamart": 1.0,
        "zomato": 0.95,
        "swiggy": 0.9,
        "other": 0.85
    }
    
    # Get base rate for rider type
    base_rate = base_rates.get(rider_type, base_rates["full_time"])
    
    # Apply platform modifier if specified
    if platform and platform.lower() in platform_modifiers:
        return base_rate * platform_modifiers[platform.lower()]
    
    # Return base rate if no platform specified
    return base_rate 