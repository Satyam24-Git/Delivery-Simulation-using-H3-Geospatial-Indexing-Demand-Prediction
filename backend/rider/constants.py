# Constants for rider states - ensure consistent values across the app
RIDER_STATES = {
    'AVAILABLE': 'available',
    'ASSIGNED': 'assigned',
    'ENROUTE': 'enroute', 
    'DELIVERING': 'delivering',
    'REPOSITIONING': 'repositioning',
    'ON_BREAK': 'on_break'  # Add missing break state
}

# Constants for rider processes
PICKUP_TIME = 60  # seconds
DROPOFF_TIME = 60  # seconds
FOOD_PICKUP_MIN_WAIT = 3 * 60  # 3 minutes in seconds
FOOD_PICKUP_MAX_WAIT = 15 * 60  # 15 minutes in seconds
QC_PICKUP_WAIT = 2 * 60  # 2 minutes in seconds
DROPOFF_MIN_WAIT = 2.5 * 60  # 2.5 minutes in seconds
DROPOFF_MAX_WAIT = 3 * 60  # 3 minutes in seconds
FOOD_RIDER_POST_DELIVERY_WAIT = 5 * 60  # 5 minutes post-delivery wait for food riders 