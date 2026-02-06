"""
Earnings and Payment Rate Configuration Module

This module serves as the single source of truth for all earnings calculations,
payment rates, and related functionality across various platforms.
"""

import logging
import math
from .delivery_state import delivery_state

logger = logging.getLogger(__name__)

# ========== PAYMENT RATE CONFIGURATION ==========

# Platform names (ensure consistency with platform names used in the system)
PLATFORMS = [
    'Zepto',
    'Blinkit',
    'Instamart',
    'Zomato',
    'Swiggy',
    'Others'
]

# Default pricing parameters used across platforms
DEFAULT_PRICING = {
    'base_rate': 45.0,  # Fixed base rate for minimum distance
    'minimum_distance': 3.0,  # Minimum distance threshold (km)
    'has_first_mile_pay': True,  # Whether platform has special rate for pickup distance
    'first_mile_rate': 15.0,  # Rate per km for pickup distance (if has_first_mile_pay is true)
    'has_last_mile_pay': True,  # Whether platform has special last mile rate
    'last_mile_rate': 15.0,  # Rate for last mile of delivery distance beyond minimum
}

# Default surge pricing tiers (configurable by distance)
DEFAULT_SURGE_TIERS = [
    {'distance_threshold': 3.0, 'extra_pay': 15.0},   # Tier 1: <= 3km: ₹15 extra
    {'distance_threshold': 5.0, 'extra_pay': 25.0},   # Tier 2: <= 5km: ₹25 extra
    {'distance_threshold': float('inf'), 'extra_pay': 40.0}  # Tier 3: > 5km: ₹40 extra
]

# Default peak hour definitions (configurable)
DEFAULT_PEAK_HOURS = [
    # Morning peak (commute hours)
    {'start_hour': 7, 'end_hour': 10, 'days': [0, 1, 2, 3, 4]},  # Weekdays 7-10 AM
    # Lunch peak
    {'start_hour': 12, 'end_hour': 14, 'days': [0, 1, 2, 3, 4, 5, 6]},  # All days 12-2 PM
    # Evening peak
    {'start_hour': 17, 'end_hour': 21, 'days': [0, 1, 2, 3, 4]},  # Weekdays 5-9 PM
    # Weekend evening peak (slightly different hours)
    {'start_hour': 18, 'end_hour': 22, 'days': [5, 6]}   # Weekend days 6-10 PM
]

# Default orders per minute threshold for dynamic peak detection
DEFAULT_ORDERS_PER_MINUTE_THRESHOLD = 100.0

# Default weather and distance incentives (fixed amounts)
DEFAULT_INCENTIVES = {
    'inclement_weather': 25.0,   # Extra pay during bad weather conditions
    'long_distance': 0.0        # Extra for orders beyond certain distance
}

# Default long distance threshold in km
DEFAULT_LONG_DISTANCE_THRESHOLD = 8.0

# Default late night fee (11 PM - 6 AM)
DEFAULT_LATE_NIGHT_FEE = 0.0

# Default late night hours (24-hour format)
DEFAULT_LATE_NIGHT_HOURS = {
    'start_hour': 23,  # 11 PM
    'end_hour': 6      # 6 AM
}

# Platform-specific late night fees
PLATFORM_LATE_NIGHT_FEES = {
    'zepto': 0.0,
    'blinkit': 0.0,
    'instamart': 0.0,
    'quick_commerce': 0.0,
    'swiggy': 0.0,
    'zomato': 0.0,
    'food': 0.0
}

# Platform-specific late night hours
PLATFORM_LATE_NIGHT_HOURS = {
    # By default, all platforms use the same late night hours
    # Can be customized per platform later
}

# Platform-specific pricing parameters
PLATFORM_PRICING = {
    'zepto': {
        'base_rate': 20.0,
        'minimum_distance': 2.0,
        'has_first_mile_pay': False,  # QC platforms don't have first mile pay
        'first_mile_rate': 16.0,
        'has_last_mile_pay': True,
        'last_mile_rate': 10.0,
    },
    'blinkit': {
        'base_rate': 20.0,
        'minimum_distance': 2.0,
        'has_first_mile_pay': False,  # QC platforms don't have first mile pay
        'first_mile_rate': 15.5,
        'has_last_mile_pay': True,
        'last_mile_rate': 10,
    },
    'instamart': {
        'base_rate': 20.0,
        'minimum_distance': 2.0,
        'has_first_mile_pay': False,  # QC platforms don't have first mile pay
        'first_mile_rate': 15.0,
        'has_last_mile_pay': True,
        'last_mile_rate': 10,
    },
    'quick_commerce': {
        'base_rate': 20.0,
        'minimum_distance': 2.0,
        'has_first_mile_pay': False,  # QC platforms don't have first mile pay
        'first_mile_rate': 15.0,
        'has_last_mile_pay': True,
        'last_mile_rate': 10,
    },
    'swiggy': {
        'base_rate': 25.0,
        'minimum_distance': 2,
        'has_first_mile_pay': True,  # Food platforms have first mile pay
        'first_mile_rate': 4.0,
        'has_last_mile_pay': True,
        'last_mile_rate': 10.0,
    },
    'zomato': {
        'base_rate': 25.0,
        'minimum_distance': 2,
        'has_first_mile_pay': True,  # Food platforms have first mile pay
        'first_mile_rate': 4.0,
        'has_last_mile_pay': True,
        'last_mile_rate': 10.0,
    },
    'food': {
        'base_rate': 25.0,
        'minimum_distance': 2,
        'has_first_mile_pay': True,  # Food platforms have first mile pay
        'first_mile_rate': 5.0,
        'has_last_mile_pay': True,
        'last_mile_rate': 10.0,
    },
    'others': {
        'base_rate': 25.0,
        'minimum_distance': 2.0,
        'has_first_mile_pay': True, 
        'first_mile_rate': 15.0,
        'has_last_mile_pay': True,
        'last_mile_rate': 15.0,
    }
}

# Platform-specific surge tiers
PLATFORM_SURGE_TIERS = {
    # Default for all platforms, can be customized per platform
    'zepto': [
        {'distance_threshold': 3.0, 'extra_pay': 15.0},
        {'distance_threshold': 5.0, 'extra_pay': 25.0},
        {'distance_threshold': float('inf'), 'extra_pay': 40.0}
    ],
    'blinkit': [
        {'distance_threshold': 3.0, 'extra_pay': 15.0},
        {'distance_threshold': 5.0, 'extra_pay': 25.0},
        {'distance_threshold': float('inf'), 'extra_pay': 40.0}
    ],
    'instamart': [
        {'distance_threshold': 3.0, 'extra_pay': 20.0},
        {'distance_threshold': 5.0, 'extra_pay': 30.0},
        {'distance_threshold': float('inf'), 'extra_pay': 45.0}
    ],
    'quick_commerce': [
        {'distance_threshold': 3.0, 'extra_pay': 12.0},
        {'distance_threshold': 5.0, 'extra_pay': 20.0},
        {'distance_threshold': float('inf'), 'extra_pay': 35.0}
    ],
    'swiggy': [
        {'distance_threshold': 3.0, 'extra_pay': 20.0},
        {'distance_threshold': 5.0, 'extra_pay': 30.0},
        {'distance_threshold': float('inf'), 'extra_pay': 45.0}
    ],
    'zomato': [
        {'distance_threshold': 3.0, 'extra_pay': 20.0},
        {'distance_threshold': 5.0, 'extra_pay': 30.0},
        {'distance_threshold': float('inf'), 'extra_pay': 45.0}
    ],
    'food': [
        {'distance_threshold': 3.0, 'extra_pay': 20.0},
        {'distance_threshold': 5.0, 'extra_pay': 30.0},
        {'distance_threshold': float('inf'), 'extra_pay': 45.0}
    ]
}

# Platform-specific peak hours
PLATFORM_PEAK_HOURS = {
    # By default, all platforms use the same peak hours
    # Can be customized per platform later
}

# Platform-specific orders per minute thresholds
PLATFORM_OPM_THRESHOLDS = {
    # By default, all platforms use the same threshold
    # Can be customized per platform later
}

# Platform-specific incentives
PLATFORM_INCENTIVES = {
    'zepto': {
        'inclement_weather': 25.0,
        'long_distance': 30.0
    },
    'blinkit': {
        'inclement_weather': 25.0,
        'long_distance': 30.0
    },
    'instamart': {
        'inclement_weather': 30.0,
        'long_distance': 35.0
    },
    'quick_commerce': {
        'inclement_weather': 20.0,
        'long_distance': 25.0
    },
    'swiggy': {
        'inclement_weather': 30.0,
        'long_distance': 35.0
    },
    'zomato': {
        'inclement_weather': 30.0,
        'long_distance': 35.0
    },
    'food': {
        'inclement_weather': 30.0,
        'long_distance': 35.0
    }
}

# Platform-specific long distance thresholds
PLATFORM_LONG_DISTANCE_THRESHOLDS = {
    'zepto': 8.0,
    'blinkit': 8.0,
    'instamart': 8.0,
    'quick_commerce': 9.0,
    'swiggy': 10.0,
    'zomato': 10.0,
    'food': 10.0
}

def normalize_platform_name(platform):
    """
    Normalize platform name for consistent lookup.
    
    Args:
        platform: The delivery platform name
        
    Returns:
        Normalized platform name
    """
    if platform and isinstance(platform, str):
        platform_lower = platform.lower()
        
        # Handle special case for swiggyinstamart
        if platform_lower == 'swiggyinstamart':
            return 'instamart'
            
        return platform_lower
    return None

def get_platform_pricing(platform):
    """
    Get pricing parameters for a specific platform.
    Falls back to default pricing if platform not found.
    
    Args:
        platform: The delivery platform name
        
    Returns:
        Dictionary of pricing parameters
    """
    platform_lower = normalize_platform_name(platform)
    if platform_lower:
        return PLATFORM_PRICING.get(platform_lower, DEFAULT_PRICING)
    return DEFAULT_PRICING

# Function for backward compatibility
def get_payment_rate(platform, mile_type):
    """
    Get the payment rate for a specific platform and mile type.
    
    Args:
        platform (str): Platform name (case insensitive)
        mile_type (str): 'first_mile' or 'last_mile'
        
    Returns:
        float: Payment rate in ₹ per kilometer
    """
    # Convert to the new system
    pricing = get_platform_pricing(platform)
    
    # Return appropriate rate based on mile type
    if mile_type == 'first_mile':
        return pricing['first_mile_rate']
    elif mile_type == 'last_mile':
        return pricing['last_mile_rate']
    else:
        # Default to first_mile rate if type is unknown
        return pricing['first_mile_rate']

def get_surge_tiers(platform):
    """
    Get surge pricing tiers for a specific platform.
    Falls back to default tiers if platform not found.
    
    Args:
        platform: The delivery platform name
        
    Returns:
        List of surge pricing tiers
    """
    platform_lower = normalize_platform_name(platform)
    if platform_lower:
        return PLATFORM_SURGE_TIERS.get(platform_lower, DEFAULT_SURGE_TIERS)
    return DEFAULT_SURGE_TIERS

def get_platform_peak_hours(platform):
    """
    Get peak hours for a specific platform.
    Falls back to default peak hours if platform not found.
    
    Args:
        platform: The delivery platform name
        
    Returns:
        List of peak hour definitions
    """
    platform_lower = normalize_platform_name(platform)
    if platform_lower:
        return PLATFORM_PEAK_HOURS.get(platform_lower, DEFAULT_PEAK_HOURS)
    return DEFAULT_PEAK_HOURS

def get_platform_opm_threshold(platform):
    """
    Get orders per minute threshold for a specific platform.
    Falls back to default threshold if platform not found.
    
    Args:
        platform: The delivery platform name
        
    Returns:
        Orders per minute threshold value
    """
    platform_lower = normalize_platform_name(platform)
    if platform_lower:
        return PLATFORM_OPM_THRESHOLDS.get(platform_lower, DEFAULT_ORDERS_PER_MINUTE_THRESHOLD)
    return DEFAULT_ORDERS_PER_MINUTE_THRESHOLD

def get_platform_incentives(platform):
    """
    Get incentives for a specific platform.
    Falls back to default incentives if platform not found.
    
    Args:
        platform: The delivery platform name
        
    Returns:
        Dictionary of incentive values
    """
    platform_lower = normalize_platform_name(platform)
    if platform_lower:
        return PLATFORM_INCENTIVES.get(platform_lower, DEFAULT_INCENTIVES)
    return DEFAULT_INCENTIVES

def get_platform_long_distance_threshold(platform):
    """
    Get long distance threshold for a specific platform.
    Falls back to default threshold if platform not found.
    
    Args:
        platform: The delivery platform name
        
    Returns:
        Long distance threshold value in km
    """
    platform_lower = normalize_platform_name(platform)
    if platform_lower:
        return PLATFORM_LONG_DISTANCE_THRESHOLDS.get(platform_lower, DEFAULT_LONG_DISTANCE_THRESHOLD)
    return DEFAULT_LONG_DISTANCE_THRESHOLD

def get_platform_late_night_fee(platform):
    """
    Get late night fee for a specific platform.
    Falls back to default fee if platform not found.
    
    Args:
        platform: The delivery platform name
        
    Returns:
        Late night fee amount
    """
    platform_lower = normalize_platform_name(platform)
    if platform_lower:
        return PLATFORM_LATE_NIGHT_FEES.get(platform_lower, DEFAULT_LATE_NIGHT_FEE)
    return DEFAULT_LATE_NIGHT_FEE

def get_platform_late_night_hours(platform):
    """
    Get late night hours for a specific platform.
    Falls back to default hours if platform not found.
    
    Args:
        platform: The delivery platform name
        
    Returns:
        Dictionary with start_hour and end_hour
    """
    platform_lower = normalize_platform_name(platform)
    if platform_lower:
        return PLATFORM_LATE_NIGHT_HOURS.get(platform_lower, DEFAULT_LATE_NIGHT_HOURS)
    return DEFAULT_LATE_NIGHT_HOURS

# Legacy function for backward compatibility
def is_peak_hour(current_hour):
    """
    Check if the current hour is a peak hour.
    
    Args:
        current_hour (int): Current hour in 24-hour format (0-23)
        
    Returns:
        bool: True if current hour is a peak hour, False otherwise
    """
    # Use the default peak hours
    for peak in DEFAULT_PEAK_HOURS:
        if peak['start_hour'] <= current_hour < peak['end_hour']:
            return True
    return False

# Legacy function for backward compatibility
def get_peak_hour_bonus(platform):
    """
    Get the peak hour bonus amount for a specific platform.
    
    Args:
        platform (str): Platform name (case insensitive)
        
    Returns:
        float: Bonus amount in ₹
    """
    # Use the surge amount for the first tier as the peak hour bonus
    surge_tiers = get_surge_tiers(platform)
    if surge_tiers and len(surge_tiers) > 0:
        return surge_tiers[0]['extra_pay']
    return 0.0

# Legacy function for backward compatibility
def calculate_long_distance_bonus(total_distance):
    """
    Calculate bonus for long distance orders.
    
    Args:
        total_distance (float): Total distance in kilometers
        
    Returns:
        float: Bonus amount in ₹
    """
    # Use the default long distance threshold and incentive
    threshold = DEFAULT_LONG_DISTANCE_THRESHOLD
    
    if total_distance <= threshold:
        return 0.0
    
    # Calculate bonus as a flat amount from incentives
    return DEFAULT_INCENTIVES['long_distance']

def check_is_peak_hour(platform=None, current_time=None, orders_per_minute=None):
    """
    Determine if current time is a peak hour based on time or order volume.
    Uses SimPy time model for time calculations.
    
    Args:
        platform: The delivery platform (for platform-specific thresholds)
        current_time: Current datetime (uses simulation current time if None)
        orders_per_minute: Current orders per minute rate (optional)
        
    Returns:
        Boolean indicating if it's a peak hour
    """
    # Get platform-specific configuration
    opm_threshold = get_platform_opm_threshold(platform)
    peak_hours = get_platform_peak_hours(platform)
    
    # Check orders per minute if provided
    if orders_per_minute is not None and orders_per_minute >= opm_threshold:
        return True
    
    # Check time-based peak hours
    if current_time is None:
        # Use SimPy time model to get current time
        from .utils import simpy_now_to_datetime
        from .delivery_state import delivery_state
        
        if delivery_state.env is None:
            import datetime
            current_time = datetime.datetime.now()  # Fallback if simulation not running
        else:
            current_time = simpy_now_to_datetime(delivery_state.env.now)
    
    current_hour = current_time.hour
    current_day = current_time.weekday()  # 0-6 (Monday-Sunday)
    
    for peak in peak_hours:
        # Check if current day is in the peak days list
        if current_day in peak['days']:
            # Check if current hour is within peak hours
            if peak['start_hour'] <= current_hour < peak['end_hour']:
                return True
    
    return False

def get_surge_amount(total_distance, platform):
    """
    Calculate surge amount based on distance tiers, but only if within peak hours.
    
    Args:
        total_distance: Total trip distance in kilometers
        platform: Platform name for platform-specific surge tiers
        
    Returns:
        Surge amount based on distance tiers, or 0 if not in peak hours
    """
    # First check if current time is within peak hours
    # If not in peak hours, no surge should be applied
    if not check_is_peak_hour(platform):
        return 0.0
        
    # Apply surge based on platform-specific surge tiers
    surge_tiers = get_surge_tiers(platform)
    
    # Find the applicable tier based on distance
    for tier in surge_tiers:
        if total_distance <= tier['distance_threshold']:
            return tier['extra_pay']
    
    # Default to last tier if distance exceeds all thresholds
    return surge_tiers[-1]['extra_pay'] if surge_tiers else 0.0

def get_incentives(total_distance, platform, weather_condition=None):
    """
    Calculate applicable incentives.
    
    Args:
        total_distance: Total trip distance
        platform: Platform name
        weather_condition: Current weather condition (None, 'rain', 'snow', etc.)
        
    Returns:
        Total incentive amount
    """
    incentives = 0.0
    
    # Get platform-specific incentives and threshold
    platform_incentives = get_platform_incentives(platform)
    long_distance_threshold = get_platform_long_distance_threshold(platform)
    
    # Long distance incentive
    if total_distance >= long_distance_threshold:
        incentives += platform_incentives['long_distance']
    
    # Weather incentive
    if weather_condition in ['rain', 'snow', 'storm']:
        incentives += platform_incentives['inclement_weather']
    
    return incentives

def estimate_order_earnings(pickup_distance, delivery_distance, platform, order=None, 
                           is_peak=None, is_late_night=None, weather_condition=None):
    """
    Estimate potential earnings for an order.
    Returns a normalized score (0-1) for assignment calculations.
    """
    # Get platform-specific pricing
    pricing = get_platform_pricing(platform)
    
    # Calculate distance-based pay
    distance_pay = 0.0
    
    # Handle pickup distance (first mile pay)
    if pickup_distance > 0:
        if pricing['has_first_mile_pay']:
            # Apply first mile rate to entire pickup distance
            distance_pay += pricing['first_mile_rate'] * pickup_distance
        else:
            # No first mile special rate, use last_mile_rate for all pickup
            distance_pay += pricing['last_mile_rate'] * pickup_distance
    
    # Handle delivery distance with minimum distance threshold
    if delivery_distance <= pricing['minimum_distance']:
        # If delivery distance is less than minimum, apply base rate
        distance_pay += pricing['base_rate']
    else:
        # Apply base rate for minimum distance
        distance_pay += pricing['base_rate']
        
        # Calculate remaining delivery distance beyond minimum
        remaining_delivery = delivery_distance - pricing['minimum_distance']
        
        # Apply last mile rate to remaining delivery distance
        if pricing['has_last_mile_pay'] and remaining_delivery > 0:
            last_mile = min(1.0, remaining_delivery)
            extra_delivery = max(0, remaining_delivery - last_mile)
            
            # Apply last mile rate to first km of remaining delivery
            distance_pay += pricing['last_mile_rate'] * last_mile
            
            # Apply last mile rate to any additional distance
            distance_pay += pricing['last_mile_rate'] * extra_delivery
        else:
            # No last mile special rate, use last_mile_rate for all remaining delivery
            distance_pay += pricing['last_mile_rate'] * remaining_delivery
    
    # Check for peak hour surge pricing
    surge_amount = 0.0
    if is_peak is None:
        # If not explicitly provided, check if current time is peak
        is_peak_time = check_is_peak_hour(platform)
    else:
        is_peak_time = is_peak
    
    if is_peak_time:
        # Calculate total distance for surge determination
        total_distance = pickup_distance + delivery_distance
        surge_amount = get_surge_amount(total_distance, platform)
    
    # Check for late night fee
    late_night_fee = 0.0
    if is_late_night is None:
        # If not explicitly provided, check if current time is late night
        is_late_night_time = check_is_late_night(platform)
    else:
        is_late_night_time = is_late_night
    
    if is_late_night_time:
        late_night_fee = get_platform_late_night_fee(platform)
    
    # Check for incentives
    total_distance = pickup_distance + delivery_distance
    incentive_amount = get_incentives(total_distance, platform, weather_condition)
    
    # Calculate total earnings
    total_earnings = distance_pay + surge_amount + late_night_fee + incentive_amount
    
    # Normalize to 0-1 scale for assignment algorithm
    normalized_earnings = min(total_earnings / 350, 1.0)
    
    return normalized_earnings

def calculate_actual_order_earnings(pickup_distance, delivery_distance, platform, 
                                   tips=0.0, weather_condition=None, is_peak=None,
                                   is_late_night=None, custom_incentive=None, order=None):
    """
    Calculate actual earnings for a completed order.
    Returns the actual earnings amount in currency units (not normalized).
    
    Args:
        pickup_distance: Distance traveled to pickup (km)
        delivery_distance: Distance from pickup to dropoff (km)
        platform: Order platform (e.g., 'zepto', 'swiggy')
        tips: Customer tips amount
        weather_condition: Weather conditions for incentive calculation
        is_peak: Override whether to apply peak pricing
        is_late_night: Override whether to apply late night fee
        custom_incentive: Custom incentive amount (overrides calculated incentives)
        order: Order object for additional context
        
    Returns:
        Either total earnings amount (float) or dictionary with earnings breakdown
    """
    # Get platform-specific pricing
    pricing = get_platform_pricing(platform)
    
    # Calculate distance-based pay
    first_mile_pay = 0.0
    last_mile_pay = 0.0
    base_pay = 0.0
    
    # Handle pickup distance (first mile pay)
    if pickup_distance > 0:
        if pricing['has_first_mile_pay']:
            # Apply first mile rate to entire pickup distance
            first_mile_pay = pricing['first_mile_rate'] * pickup_distance
        else:
            # No first mile special rate, use last_mile_rate for all pickup
            first_mile_pay = pricing['last_mile_rate'] * pickup_distance
    
    # Handle delivery distance with minimum distance threshold
    if delivery_distance <= pricing['minimum_distance']:
        # If delivery distance is less than minimum, apply base rate
        base_pay = pricing['base_rate']
        last_mile_pay = 0.0
    else:
        # Apply base rate for minimum distance
        base_pay = pricing['base_rate']
        
        # Calculate remaining delivery distance beyond minimum
        remaining_delivery = delivery_distance - pricing['minimum_distance']
        
        # Apply last mile rate to remaining delivery distance
        if pricing['has_last_mile_pay'] and remaining_delivery > 0:
            last_mile = min(1.0, remaining_delivery)
            extra_delivery = max(0, remaining_delivery - last_mile)
            
            # Apply last mile rate to first km of remaining delivery
            last_mile_pay = pricing['last_mile_rate'] * last_mile
            
            # Apply last mile rate to any additional distance
            last_mile_pay += pricing['last_mile_rate'] * extra_delivery
        else:
            # No last mile special rate, use last_mile_rate for all remaining delivery
            last_mile_pay = pricing['last_mile_rate'] * remaining_delivery
    
    # Total distance-based pay
    distance_pay = first_mile_pay + base_pay + last_mile_pay
    
    # Check for peak hour surge pricing
    surge_amount = 0.0
    if is_peak is None:
        # If not explicitly provided, check if current time is peak
        is_peak_time = check_is_peak_hour(platform)
    else:
        is_peak_time = is_peak
    
    if is_peak_time:
        # Calculate total distance for surge determination
        total_distance = pickup_distance + delivery_distance
        surge_amount = get_surge_amount(total_distance, platform)
    
    # Check for late night fee
    late_night_fee = 0.0
    if is_late_night is None:
        # If not explicitly provided, check if current time is late night
        is_late_night_time = check_is_late_night(platform)
    else:
        is_late_night_time = is_late_night
    
    if is_late_night_time:
        late_night_fee = get_platform_late_night_fee(platform)
    
    # Check for incentives
    total_distance = pickup_distance + delivery_distance
    incentive_amount = custom_incentive if custom_incentive is not None else get_incentives(total_distance, platform, weather_condition)
    
    # Calculate total earnings
    total_earnings = distance_pay + surge_amount + late_night_fee + incentive_amount + tips
    
    # Return detailed breakdown of earnings
    return {
        'total': total_earnings,
        'first_mile_pay': first_mile_pay,
        'base_pay': base_pay,
        'last_mile_pay': last_mile_pay,
        'surge': surge_amount,
        'late_night_fee': late_night_fee,
        'incentives': incentive_amount,
        'tips': tips
    }

def update_rider_earnings(rider_id, additional_earnings):
    """
    Update a rider's earnings safely.
    
    Args:
        rider_id: ID of the rider
        additional_earnings: Amount to add to rider's earnings, or dictionary with earnings breakdown
        
    Returns:
        Updated total earnings
    """
    if rider_id not in delivery_state.metrics.get('rider_stats', {}):
        delivery_state.metrics.setdefault('rider_stats', {})
        delivery_state.metrics['rider_stats'].setdefault(rider_id, {})
    
    # Ensure the rider stats has an earnings field
    rider_stats = delivery_state.metrics['rider_stats'][rider_id]
    if 'earnings' not in rider_stats:
        rider_stats['earnings'] = 0.0
    
    # Initialize earning components if they don't exist
    if 'first_mile_pay_total' not in rider_stats:
        rider_stats['first_mile_pay_total'] = 0.0
    if 'last_mile_pay_total' not in rider_stats:
        rider_stats['last_mile_pay_total'] = 0.0
    if 'base_pay_total' not in rider_stats:
        rider_stats['base_pay_total'] = 0.0
    if 'surge_total' not in rider_stats:
        rider_stats['surge_total'] = 0.0
    if 'incentives_total' not in rider_stats:
        rider_stats['incentives_total'] = 0.0
    if 'tips_total' not in rider_stats:
        rider_stats['tips_total'] = 0.0
    if 'late_night_fee_total' not in rider_stats:
        rider_stats['late_night_fee_total'] = 0.0
    
    # Handle earnings as dict with breakdown or as simple float
    if isinstance(additional_earnings, dict):
        # Extract total earnings
        earnings_amount = additional_earnings.get('total', 0.0)
        
        # Update earnings components
        rider_stats['first_mile_pay_total'] += additional_earnings.get('first_mile_pay', 0.0)
        rider_stats['last_mile_pay_total'] += additional_earnings.get('last_mile_pay', 0.0)
        rider_stats['base_pay_total'] += additional_earnings.get('base_pay', 0.0)
        rider_stats['surge_total'] += additional_earnings.get('surge', 0.0)
        rider_stats['incentives_total'] += additional_earnings.get('incentives', 0.0)
        rider_stats['tips_total'] += additional_earnings.get('tips', 0.0)
        rider_stats['late_night_fee_total'] += additional_earnings.get('late_night_fee', 0.0)
    else:
        # Handle legacy case where earnings is just a float
        earnings_amount = additional_earnings
        
        # Since we don't have a breakdown, distribute earnings proportionally based on existing 
        # first/last mile totals, or just split 50/50 if we have no data
        first_mile = rider_stats.get('first_mile_total', 0.0)
        last_mile = rider_stats.get('last_mile_total', 0.0)
        total_distance = first_mile + last_mile
        
        if total_distance > 0:
            first_mile_ratio = first_mile / total_distance
            rider_stats['first_mile_pay_total'] += earnings_amount * first_mile_ratio
            rider_stats['last_mile_pay_total'] += earnings_amount * (1 - first_mile_ratio)
        else:
            # Just split 50/50 if we don't have distance data
            rider_stats['first_mile_pay_total'] += earnings_amount * 0.5
            rider_stats['last_mile_pay_total'] += earnings_amount * 0.5
    
    # Update total earnings in metrics
    rider_stats['earnings'] += earnings_amount
    
    # Also update earnings_total in the rider object for frontend display
    if rider_id in delivery_state.riders:
        if 'earnings_total' not in delivery_state.riders[rider_id]:
            delivery_state.riders[rider_id]['earnings_total'] = 0.0
        delivery_state.riders[rider_id]['earnings_total'] += earnings_amount
    
    # Calculate and update derived earnings metrics
    update_rider_earnings_metrics(rider_id)
    
    logger.debug(f"Updated rider {rider_id} earnings: +{earnings_amount:.2f}, total: {rider_stats['earnings']:.2f}")
    
    return rider_stats['earnings']

def update_rider_earnings_metrics(rider_id):
    """
    Calculate and update derived earnings metrics for a rider.
    
    Args:
        rider_id: ID of the rider
    """
    if rider_id not in delivery_state.metrics.get('rider_stats', {}):
        return
    
    rider_stats = delivery_state.metrics['rider_stats'][rider_id]
    total_earnings = rider_stats.get('earnings', 0.0)
    
    # Calculate earnings per order
    orders_completed = rider_stats.get('orders_completed', 0)
    if orders_completed > 0:
        earnings_per_order = total_earnings / orders_completed
        rider_stats['earnings_per_order'] = earnings_per_order
    else:
        rider_stats['earnings_per_order'] = 0.0
    
    # Calculate earnings per hour
    active_time_seconds = rider_stats.get('active_time', 0.0)
    if active_time_seconds > 0:
        # Convert seconds to hours
        active_time_hours = active_time_seconds / 3600.0
        earnings_per_hour = total_earnings / active_time_hours
        rider_stats['earnings_per_hour'] = earnings_per_hour
    else:
        rider_stats['earnings_per_hour'] = 0.0
    
    # Store these in the rider object too for frontend display
    if rider_id in delivery_state.riders:
        delivery_state.riders[rider_id]['earnings_per_order'] = rider_stats['earnings_per_order']
        delivery_state.riders[rider_id]['earnings_per_hour'] = rider_stats['earnings_per_hour']

def get_rider_earnings(rider_id):
    """
    Get a rider's current earnings safely.
    
    Args:
        rider_id: ID of the rider
        
    Returns:
        Current earnings total (0.0 if not set)
    """
    if rider_id not in delivery_state.metrics.get('rider_stats', {}):
        return 0.0
    
    return delivery_state.metrics['rider_stats'][rider_id].get('earnings', 0.0)

def initialize_rider_earnings(rider_id):
    """
    Initialize earnings for a new rider.
    
    Args:
        rider_id: ID of the rider
    """
    # Initialize earnings in rider_stats
    if 'rider_stats' not in delivery_state.metrics:
        delivery_state.metrics['rider_stats'] = {}
    
    if rider_id not in delivery_state.metrics['rider_stats']:
        delivery_state.metrics['rider_stats'][rider_id] = {}
    
    delivery_state.metrics['rider_stats'][rider_id]['earnings'] = 0.0
    
    # Also initialize earnings_total in the rider object for frontend display
    if rider_id in delivery_state.riders:
        delivery_state.riders[rider_id]['earnings_total'] = 0.0
    
    logger.debug(f"Initialized earnings for rider {rider_id}")

def update_platform_pricing(platform, pricing_params):
    """
    Update pricing parameters for a specific platform.
    
    Args:
        platform: The platform to update
        pricing_params: Dictionary of pricing parameters to update
        
    Returns:
        Updated pricing parameters dictionary
    """
    if not platform or not isinstance(platform, str):
        return None
    
    platform_lower = platform.lower()
    
    # Create platform entry if it doesn't exist
    if platform_lower not in PLATFORM_PRICING:
        PLATFORM_PRICING[platform_lower] = DEFAULT_PRICING.copy()
        
    # Update only the provided parameters
    for key, value in pricing_params.items():
        if key in DEFAULT_PRICING:  # Only update valid parameters
            PLATFORM_PRICING[platform_lower][key] = value
            
    return PLATFORM_PRICING[platform_lower]

def update_surge_tiers(platform, surge_tiers):
    """
    Update surge pricing tiers for a specific platform.
    
    Args:
        platform: The platform to update
        surge_tiers: List of tier dictionaries with 'distance_threshold' and 'extra_pay'
        
    Returns:
        Updated surge tiers
    """
    if not platform or not isinstance(platform, str):
        return None
    
    platform_lower = platform.lower()
    
    # Validate and sort surge tiers by distance threshold
    if not isinstance(surge_tiers, list) or not surge_tiers:
        return None
    
    # Ensure all tiers have required fields
    for tier in surge_tiers:
        if 'distance_threshold' not in tier or 'extra_pay' not in tier:
            return None
    
    # Sort tiers by distance threshold
    sorted_tiers = sorted(surge_tiers, key=lambda x: x['distance_threshold'])
    
    # Update platform-specific surge tiers
    PLATFORM_SURGE_TIERS[platform_lower] = sorted_tiers
    
    return PLATFORM_SURGE_TIERS[platform_lower]

def update_peak_hours(platform, peak_hours):
    """
    Update peak hours configuration for a specific platform.
    
    Args:
        platform: The platform to update
        peak_hours: List of dictionaries with 'start_hour', 'end_hour', and 'days'
        
    Returns:
        Updated peak hours
    """
    if not platform or not isinstance(platform, str):
        return None
    
    platform_lower = platform.lower()
    
    # Validate peak hours format
    if not isinstance(peak_hours, list) or not peak_hours:
        return None
    
    # Ensure all peak hour entries have required fields
    for peak in peak_hours:
        if ('start_hour' not in peak or 'end_hour' not in peak or 'days' not in peak or
            not isinstance(peak['days'], list)):
            return None
        
        # Validate hour ranges
        if not (0 <= peak['start_hour'] < 24 and 0 <= peak['end_hour'] <= 24):
            return None
        
        # Validate days of week
        if not all(0 <= day <= 6 for day in peak['days']):
            return None
    
    # Update platform-specific peak hours
    PLATFORM_PEAK_HOURS[platform_lower] = peak_hours
    
    return PLATFORM_PEAK_HOURS[platform_lower]

def update_opm_threshold(platform, threshold):
    """
    Update orders per minute threshold for a specific platform.
    
    Args:
        platform: The platform to update
        threshold: New orders per minute threshold
        
    Returns:
        Updated threshold
    """
    if not platform or not isinstance(platform, str):
        return None
    
    platform_lower = platform.lower()
    
    if not isinstance(threshold, (int, float)) or threshold <= 0:
        return None
    
    # Update platform-specific OPM threshold
    PLATFORM_OPM_THRESHOLDS[platform_lower] = threshold
    
    return PLATFORM_OPM_THRESHOLDS[platform_lower]

def update_incentives(platform, incentives):
    """
    Update incentives for a specific platform.
    
    Args:
        platform: Platform name
        incentives: Dictionary of incentive amounts
        
    Returns:
        Boolean indicating success
    """
    if not platform or not isinstance(platform, str):
        return False
    
    platform_lower = platform.lower()
    
    if not isinstance(incentives, dict):
        return False
    
    # Create new or update existing
    if platform_lower not in PLATFORM_INCENTIVES:
        PLATFORM_INCENTIVES[platform_lower] = DEFAULT_INCENTIVES.copy()
    
    for key, value in incentives.items():
        if key in DEFAULT_INCENTIVES:
            PLATFORM_INCENTIVES[platform_lower][key] = value
    
    logger.info(f"Updated incentives for platform: {platform_lower}")
    return True

def update_platform_incentives(platform, incentives):
    """
    Update incentives for a specific platform.
    
    Args:
        platform: Platform name
        incentives: Dictionary of incentive amounts
        
    Returns:
        Boolean indicating success
    """
    return update_incentives(platform, incentives)

def update_long_distance_threshold(platform, threshold):
    """
    Update long distance threshold for a specific platform.
    
    Args:
        platform: The platform to update
        threshold: New long distance threshold in km
        
    Returns:
        Updated threshold
    """
    if not platform or not isinstance(platform, str):
        return None
    
    platform_lower = platform.lower()
    
    if not isinstance(threshold, (int, float)) or threshold <= 0:
        return None
    
    # Update platform-specific long distance threshold
    PLATFORM_LONG_DISTANCE_THRESHOLDS[platform_lower] = threshold
    
    return PLATFORM_LONG_DISTANCE_THRESHOLDS[platform_lower]

def create_new_platform(platform_name, base_rate=None, minimum_distance=None,
                        has_first_mile_pay=None, first_mile_rate=None, 
                        has_last_mile_pay=None, last_mile_rate=None,
                        surge_tiers=None, peak_hours=None, incentives=None,
                        late_night_fee=None, late_night_hours=None):
    """
    Create or update platform-specific pricing parameters.
    
    Args:
        platform_name: Name of the platform to create/update
        base_rate: Fixed base rate for minimum distance orders
        minimum_distance: Minimum distance threshold in km
        has_first_mile_pay: Whether first mile has special pricing
        first_mile_rate: Rate for first mile of pickup
        has_last_mile_pay: Whether last mile has special pricing
        last_mile_rate: Rate for last mile of delivery
        surge_tiers: List of surge pricing tiers
        peak_hours: List of peak hour periods
        incentives: Dictionary of incentive amounts
        late_night_fee: Fee amount for late night deliveries
        late_night_hours: Dictionary with start and end hours for late night
        
    Returns:
        Dictionary of the platform pricing configuration
    """
    # Start with default values
    new_platform = get_platform_pricing('quick_commerce')
    
    # Update with provided values
    if base_rate is not None:
        new_platform['base_rate'] = base_rate
    if minimum_distance is not None:
        new_platform['minimum_distance'] = minimum_distance
    if has_first_mile_pay is not None:
        new_platform['has_first_mile_pay'] = has_first_mile_pay
    if first_mile_rate is not None:
        new_platform['first_mile_rate'] = first_mile_rate
    if has_last_mile_pay is not None:
        new_platform['has_last_mile_pay'] = has_last_mile_pay
    if last_mile_rate is not None:
        new_platform['last_mile_rate'] = last_mile_rate
    
    # Add to platform pricing
    PLATFORM_PRICING[platform_name] = new_platform
    
    # Update surge tiers if provided
    if surge_tiers is not None:
        update_surge_tiers(platform_name, surge_tiers)
    
    # Update peak hours if provided
    if peak_hours is not None:
        update_peak_hours(platform_name, peak_hours)
    
    # Update incentives if provided
    if incentives is not None:
        update_platform_incentives(platform_name, incentives)
    
    # Update late night fee if provided
    if late_night_fee is not None:
        update_late_night_fee(platform_name, late_night_fee)
    
    # Update late night hours if provided
    if late_night_hours is not None:
        update_late_night_hours(platform_name, late_night_hours)
    
    return new_platform

def check_is_late_night(platform=None, current_time=None):
    """
    Determine if current time is considered late night for the platform.
    Uses SimPy time model for time calculations.
    
    Args:
        platform: The delivery platform (for platform-specific hours)
        current_time: Current datetime (uses simulation current time if None)
        
    Returns:
        Boolean indicating if it's late night
    """
    # Get platform-specific late night hours
    late_night_hours = get_platform_late_night_hours(platform)
    
    # Check time
    if current_time is None:
        # Use SimPy time model to get current time
        from .utils import simpy_now_to_datetime
        from .delivery_state import delivery_state
        
        if delivery_state.env is None:
            import datetime
            current_time = datetime.datetime.now()  # Fallback if simulation not running
        else:
            current_time = simpy_now_to_datetime(delivery_state.env.now)
    
    current_hour = current_time.hour
    
    # Handle overnight period (e.g., 11 PM to 6 AM)
    if late_night_hours['start_hour'] > late_night_hours['end_hour']:
        # Late night spans midnight
        return current_hour >= late_night_hours['start_hour'] or current_hour < late_night_hours['end_hour']
    else:
        # Late night doesn't span midnight
        return late_night_hours['start_hour'] <= current_hour < late_night_hours['end_hour']

def update_late_night_fee(platform, fee):
    """
    Update late night fee for a specific platform.
    
    Args:
        platform: The platform to update
        fee: New late night fee amount
        
    Returns:
        Updated fee amount
    """
    if not platform or not isinstance(platform, str):
        return None
    
    platform_lower = platform.lower()
    
    if not isinstance(fee, (int, float)) or fee < 0:
        return None
    
    # Update platform-specific late night fee
    PLATFORM_LATE_NIGHT_FEES[platform_lower] = fee
    
    return PLATFORM_LATE_NIGHT_FEES[platform_lower]

def update_late_night_hours(platform, start_hour, end_hour):
    """
    Update late night hours for a specific platform.
    
    Args:
        platform: The platform to update
        start_hour: Hour when late night begins (0-23)
        end_hour: Hour when late night ends (0-23)
        
    Returns:
        Updated late night hours dictionary
    """
    if not platform or not isinstance(platform, str):
        return None
    
    platform_lower = platform.lower()
    
    if not (0 <= start_hour < 24 and 0 <= end_hour < 24):
        return None
    
    # Update platform-specific late night hours
    PLATFORM_LATE_NIGHT_HOURS[platform_lower] = {
        'start_hour': start_hour,
        'end_hour': end_hour
    }
    
    return PLATFORM_LATE_NIGHT_HOURS[platform_lower]