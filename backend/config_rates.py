"""
Legacy module for backward compatibility.

This module re-exports functions from earnings.py, which is now the 
single source of truth for payment rates and earnings calculations.

IMPORTANT: For new code, import directly from earnings.py instead.
"""

# Import and re-export functions from earnings.py
from .earnings import (
    get_payment_rate,
    is_peak_hour,
    get_peak_hour_bonus,
    calculate_long_distance_bonus,
    PLATFORMS
)

# Define constants for backward compatibility
# These are now derived from PLATFORM_PRICING in earnings.py
from .earnings import (
    DEFAULT_PRICING,
    PLATFORM_PRICING,
    PLATFORM_SURGE_TIERS,
    PLATFORM_INCENTIVES,
    DEFAULT_LONG_DISTANCE_THRESHOLD
)

# For backwards compatibility, define these variables
# They're not used in the new system
PAYMENT_RATES = {platform.lower(): {'first_mile': PLATFORM_PRICING.get(platform.lower(), DEFAULT_PRICING)['first_mile_rate'], 
                                  'last_mile': PLATFORM_PRICING.get(platform.lower(), DEFAULT_PRICING)['last_mile_rate']} 
                for platform in PLATFORMS}

PEAK_HOUR_BONUS = {platform.lower(): 5.0 for platform in PLATFORMS}  # Default value

PEAK_HOURS = [(11, 14), (19, 22)]  # Default values

LONG_DISTANCE_BONUS = {
    'distance_threshold': DEFAULT_LONG_DISTANCE_THRESHOLD,
    'bonus_per_km': 3.0
}

# Provide a deprecation warning
import warnings
warnings.warn(
    "The config_rates.py module is deprecated. "
    "Please import directly from earnings.py instead.",
    DeprecationWarning,
    stacklevel=2
) 