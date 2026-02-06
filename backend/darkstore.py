# darkstore.py

import logging
from .socket_manager import socketio
from .delivery_state import delivery_state
from .utils import calculate_distance
from .darkstore_queue import queue_manager
from datetime import datetime

logger = logging.getLogger(__name__)

DARK_STORES = {}

def analyze_orders_for_location(lat, lng, platform):
    """Analyze orders to forecast initial queue length for a new darkstore."""
    orders_in_area = []
    for order in delivery_state.orders.values():
        if (order.get('platform', '').lower() == platform.lower() and
            calculate_distance(lat, lng, order['pickup_lat'], order['pickup_lng']) <= 0.1):
            orders_in_area.append(order)
    
    if not orders_in_area:
        return 2  # More conservative default if no historical data (changed from 10)
    
    # Group orders by hour
    hourly_counts = {}
    for order in orders_in_area:
        hour = datetime.strptime(order['timestamp'], '%Y-%m-%d %H:%M:%S').hour
        hourly_counts[hour] = hourly_counts.get(hour, 0) + 1
    
    # Calculate peak hourly demand
    peak_demand = max(hourly_counts.values()) if hourly_counts else 2
    # More conservative calculation: use 120% of peak demand instead of 150%
    initial_length = max(2, min(10, int(peak_demand * 1.2)))
    logger.info(f"Calculated initial queue length {initial_length} based on peak demand {peak_demand}")
    return initial_length

def get_or_create_darkstore(pickup_lat, pickup_lng, platform):
    """Get or create a darkstore for the given location/platform."""
    try:
        for store_id, store in DARK_STORES.items():
            dist = calculate_distance(store['lat'], store['lng'], pickup_lat, pickup_lng)
            if dist <= 0.1 and store['platform'].lower() == platform.lower():
                return store_id, store

        # Analyze orders to determine initial queue length
        initial_queue_length = analyze_orders_for_location(pickup_lat, pickup_lng, platform)
        logger.info(f"Initial queue length for new darkstore: {initial_queue_length}")

        store_id = f"DS{len(DARK_STORES) + 1}"
        store_name = f"{platform.title()} Darkstore {len(DARK_STORES) + 1}"
        
        # Initialize queue first
        queue = queue_manager.get_or_create_queue(
            store_id, 
            platform,
            float(pickup_lat),
            float(pickup_lng)
        )
        queue.max_queue_length = initial_queue_length
        
        # Get initial stats
        initial_stats = queue_manager.get_queue_stats(store_id) or {
            "queue_length": 0,
            "max_queue_length": initial_queue_length,
            "utilization": 0,
            "current_demand": 0
        }
        logger.info(f"Initial stats for darkstore {store_id}: {initial_stats}")

        DARK_STORES[store_id] = {
            "id": store_id,
            "platform": platform,
            "name": store_name,
            "lat": float(pickup_lat),
            "lng": float(pickup_lng),
            "locked_riders": 0,
            "queue_stats": initial_stats
        }

        # Emit both the new darkstore and its initial stats
        new_store_data = {
            'store_id': store_id,
            'store': DARK_STORES[store_id]
        }
        logger.info(f"Emitting new darkstore: {new_store_data}")
        socketio.emit('new_darkstore', new_store_data)
        
        stats_data = {
            'store_id': store_id,
            'stats': initial_stats
        }
        logger.info(f"Emitting initial darkstore stats: {stats_data}")
        socketio.emit('darkstore_stats_update', stats_data)

        return store_id, DARK_STORES[store_id]

    except Exception as e:
        logger.error(f"Error in get_or_create_darkstore: {e}")
        return None, None

def add_rider_to_queue(store_id, rider_id):
    """Add a rider to a darkstore's queue."""
    if store_id in DARK_STORES:
        store = DARK_STORES[store_id]
        success = queue_manager.add_rider_to_queue(
            store_id, 
            store['platform'],
            store['lat'],
            store['lng'],
            rider_id
        )
        if success:
            # Update store's queue stats
            stats = queue_manager.get_queue_stats(store_id)
            if stats:
                store['queue_stats'] = stats
                stats_data = {
                    'store_id': store_id,
                    'stats': stats
                }
                logger.info(f"Updating darkstore stats after adding rider: {stats_data}")
                socketio.emit('darkstore_stats_update', stats_data)
        return success
    return False

def get_next_rider_from_queue(store_id):
    """Get the next available rider from a darkstore's queue."""
    if store_id in DARK_STORES:
        rider_id = queue_manager.get_next_rider(store_id)
        if rider_id:
            # Update store's queue stats
            stats = queue_manager.get_queue_stats(store_id)
            if stats:
                DARK_STORES[store_id]['queue_stats'] = stats
                stats_data = {
                    'store_id': store_id,
                    'stats': stats
                }
                logger.info(f"Updating darkstore stats after getting rider: {stats_data}")
                socketio.emit('darkstore_stats_update', stats_data)
        return rider_id
    return None

def get_darkstore_queue_stats(store_id):
    """Get queue statistics for a darkstore."""
    if store_id in DARK_STORES:
        return queue_manager.get_queue_stats(store_id)
    return None

def update_darkstore_rider_count(store_id, count):
    """Update the number of riders at a darkstore."""
    if store_id in DARK_STORES:
        DARK_STORES[store_id]['locked_riders'] = count
        rider_data = {
            'store_id': store_id,
            'count': count
        }
        logger.info(f"Updating rider count for darkstore {store_id}: {rider_data}")
        socketio.emit('darkstore_rider_count_update', rider_data)

def initialize_darkstores():
    """Initialize the predefined darkstores."""
    global DARK_STORES
    
    predefined_stores = [
        # Zepto darkstores
        {"id": "1", "platform": "zepto", "name": "Koregaon Park", "lat": 18.5329568, "lng": 73.8846082},
        {"id": "2", "platform": "zepto", "name": "Vimannagar", "lat": 18.5667556, "lng": 73.9048356},
        {"id": "3", "platform": "zepto", "name": "Keshavnagar", "lat": 18.5339122, "lng": 73.9424575},
        {"id": "4", "platform": "zepto", "name": "Dhanori", "lat": 18.5890741, "lng": 73.8880417},
        {"id": "5", "platform": "zepto", "name": "Lohgaon", "lat": 18.6003751, "lng": 73.9093084},
        {"id": "6", "platform": "zepto", "name": "Wagholi", "lat": 18.5839312, "lng": 73.9994580},
        {"id": "7", "platform": "zepto", "name": "Wagholi Gagan Adira", "lat": 18.550436, "lng": 73.9171615},
        
        # Blinkit darkstores
        {"id": "8", "platform": "blinkit", "name": "Bundgarden", "lat": 18.5322809, "lng": 73.8759195},
        {"id": "9", "platform": "blinkit", "name": "Vimannagar", "lat": 18.5653894, "lng": 73.9139111},
        {"id": "10", "platform": "blinkit", "name": "Kharadi", "lat": 18.5623787, "lng": 73.9492079},
        {"id": "11", "platform": "blinkit", "name": "Dhanori", "lat": 18.589032, "lng": 73.8880427},
        {"id": "12", "platform": "blinkit", "name": "Wagholi", "lat": 18.5839312, "lng": 73.9994580},
        {"id": "13", "platform": "blinkit", "name": "Vadgaon Sheri", "lat": 18.5512070, "lng": 73.9309760},
        {"id": "14", "platform": "blinkit", "name": "Wagholi Gagan Adira", "lat": 18.5504360, "lng": 73.9171615},
        {"id": "15", "platform": "blinkit", "name": "Phursungi IT Park", "lat": 18.4876490, "lng": 73.9526750},
        
        # Instamart darkstores
        {"id": "16", "platform": "instamart", "name": "Kharadi", "lat": 18.5623787, "lng": 73.9492079},
        {"id": "17", "platform": "instamart", "name": "Good Will Lohgaon", "lat": 18.5960357, "lng": 73.9078585},
        {"id": "18", "platform": "instamart", "name": "Manjari", "lat": 18.5258372, "lng": 73.9585905},
        {"id": "19", "platform": "instamart", "name": "Amanora", "lat": 18.520752, "lng": 73.935806},
        {"id": "20", "platform": "instamart", "name": "Vadgaon Sheri", "lat": 18.551207, "lng": 73.930976},
        {"id": "21", "platform": "instamart", "name": "Airport Road", "lat": 18.5756584, "lng": 73.9129368},
        {"id": "22", "platform": "instamart", "name": "Kalyaninagar", "lat": 18.5507651, "lng": 73.9045824},
        {"id": "23", "platform": "instamart", "name": "Wagholi", "lat": 18.583931, "lng": 73.999458},
        {"id": "24", "platform": "instamart", "name": "Alfa Homes", "lat": 18.5845591, "lng": 73.9700024}
    ]
    
    # Clear existing darkstores
    DARK_STORES.clear()
    
    # Initialize each darkstore
    for store in predefined_stores:
        store_id = store['id']
        
        # Initialize queue
        queue = queue_manager.get_or_create_queue(
            store_id,
            store['platform'],
            store['lat'],
            store['lng']
        )
        
        # Set initial stats
        initial_stats = {
            "queue_length": 0,
            "max_queue_length": queue.max_queue_length,
            "utilization": 0,
            "current_demand": 0
        }
        
        # Create darkstore entry
        DARK_STORES[store_id] = {
            "id": store_id,
            "platform": store['platform'],
            "name": store['name'],
            "lat": store['lat'],
            "lng": store['lng'],
            "locked_riders": 0,
            "queue_stats": initial_stats
        }
        
        # Emit new darkstore and stats events
        new_store_data = {
            'store_id': store_id,
            'store': DARK_STORES[store_id]
        }
        socketio.emit('new_darkstore', new_store_data)
        
        stats_data = {
            'store_id': store_id,
            'stats': initial_stats
        }
        socketio.emit('darkstore_stats_update', stats_data)
        
    logger.info(f"Initialized {len(DARK_STORES)} predefined darkstores")
    return DARK_STORES