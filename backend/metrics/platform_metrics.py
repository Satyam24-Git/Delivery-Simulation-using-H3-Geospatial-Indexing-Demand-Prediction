"""
Platform-specific metrics implementation

This module provides functions for tracking and calculating metrics related
to different delivery platforms (Zepto, Blinkit, Instamart, etc.)
"""

from typing import Dict, Any, List
import logging

from .registry import update_metric, get_metric
from ..delivery_state import delivery_state

logger = logging.getLogger(__name__)

# Define the platforms we track
SUPPORTED_PLATFORMS = ['Zepto', 'Blinkit', 'Instamart', 'Zomato', 'Swiggy', 'Others']

def update_platform_metrics() -> None:
    """
    Update all platform-specific metrics based on current simulation state.
    """
    try:
        # Get rider counts by platform
        platform_counts = get_platform_rider_counts()
        
        # Get order counts by platform
        order_counts = get_platform_order_counts()
        
        # Merge order counts into platform counts
        for platform in SUPPORTED_PLATFORMS:
            platform_counts[platform] = {
                'total_riders': platform_counts[platform],
                'total_orders': order_counts.get(platform, {}).get('total_orders', 0),
                'completed_orders': order_counts.get(platform, {}).get('completed_orders', 0)
            }
        
        # Update individual platform rider count metrics
        for platform, data in platform_counts.items():
            update_metric(f'{platform.lower()}_riders', data['total_riders'])
        
        # Store the complete structure for export to frontend
        with delivery_state._metrics_lock:
            logger.debug(f"Storing platform_stats structure: {platform_counts}")
            delivery_state.metrics['platform_stats'] = platform_counts
            
        logger.debug(f"Updated platform metrics: {platform_counts}")
    except Exception as e:
        logger.error(f"Error updating platform metrics: {e}")


def get_platform_rider_counts() -> Dict[str, int]:
    """
    Get the count of riders for each platform.
    
    Returns:
        Dict[str, int]: Dictionary mapping platform names to rider counts
    """
    platform_counts = {platform: 0 for platform in SUPPORTED_PLATFORMS}
    
    # Count riders by platform
    with delivery_state._riders_lock:
        for rider_id, rider in delivery_state.riders.items():
            platform = rider.get('platform', 'Others')
            # Make sure we map to a supported platform
            if platform not in SUPPORTED_PLATFORMS:
                platform = 'Others'
            platform_counts[platform] += 1
    
    return platform_counts


def get_platform_order_counts() -> Dict[str, Dict[str, int]]:
    """
    Get the count of total and completed orders for each platform.
    
    Returns:
        Dict[str, Dict[str, int]]: Dictionary mapping platform names to order statistics
    """
    platform_orders = {platform: {'total_orders': 0, 'completed_orders': 0} for platform in SUPPORTED_PLATFORMS}
    
    # Create a lowercase mapping of supported platforms for case-insensitive matching
    supported_platforms_lower = {p.lower(): p for p in SUPPORTED_PLATFORMS}
    
    # Count orders by platform
    order_count = 0
    platform_distribution = {}
    completed_distribution = {}

    with delivery_state._orders_lock:
        for order_id, order in delivery_state.orders.items():
            order_count += 1
            raw_platform = order.get('platform', 'Others')
            order_status = order.get('status', 'unknown')
            
            # Standardize platform name (case-insensitive matching)
            platform_lower = raw_platform.lower()
            
            # More comprehensive platform name normalization
            if 'zepto' in platform_lower:
                platform_lower = 'zepto'
            elif 'blinkit' in platform_lower:
                platform_lower = 'blinkit'
            elif platform_lower == 'swiggyinstamart' or 'instamart' in platform_lower:
                platform_lower = 'instamart'
            elif 'zomato' in platform_lower:
                platform_lower = 'zomato'
            elif 'swiggy' in platform_lower and 'instamart' not in platform_lower:
                platform_lower = 'swiggy'
                
            # Check if it's in supported platforms
            if platform_lower in supported_platforms_lower:
                platform = supported_platforms_lower[platform_lower]
            else:
                platform = 'Others'
            
            # Log platform values to debug
            platform_distribution[raw_platform] = platform_distribution.get(raw_platform, 0) + 1
            
            # Debug first few orders
            if order_count <= 5:
                logger.info(f"Order {order_id}: raw_platform={raw_platform}, normalized={platform}, status={order_status}")
            
            # Increment total orders for this platform
            platform_orders[platform]['total_orders'] += 1
            
            # Increment completed orders if the order is completed
            if order_status == 'completed':
                platform_orders[platform]['completed_orders'] += 1
                # Track completed orders distribution
                completed_key = f"{raw_platform}_completed"
                completed_distribution[completed_key] = completed_distribution.get(completed_key, 0) + 1
    
    # Calculate completion rates
    for platform in SUPPORTED_PLATFORMS:
        total = platform_orders[platform]['total_orders']
        completed = platform_orders[platform]['completed_orders']
        completion_rate = (completed / total * 100) if total > 0 else 0
        platform_orders[platform]['completion_rate'] = round(completion_rate, 1)
    
    # More detailed logging for QC platforms
    qc_platforms = ['Zepto', 'Blinkit', 'Instamart']
    for platform in qc_platforms:
        logger.info(f"QC Platform {platform}: total={platform_orders[platform]['total_orders']}, "
                   f"completed={platform_orders[platform]['completed_orders']}, "
                   f"rate={platform_orders[platform]['completion_rate']}%")
    
    logger.info(f"Order count: {order_count}, platform distribution: {platform_distribution}")
    logger.info(f"Completed order distribution: {completed_distribution}")
    logger.info(f"Platform order counts: {platform_orders}")
    
    return platform_orders


def calculate_platform_efficiency_metrics() -> None:
    """
    Calculate platform-specific efficiency metrics.
    """
    # For each platform, calculate:
    # - Average earnings per rider
    # - Orders per rider
    # - Average rating
    platform_metrics = {}
    
    # Initialize metrics for all supported platforms
    for platform in SUPPORTED_PLATFORMS:
        platform_metrics[platform] = {
            'earnings': 0.0,
            'orders': 0,
            'riders': 0,
            'ratings': [],
        }
    
    # First collect metrics from currently active riders
    with delivery_state._riders_lock:
        for rider_id, rider in delivery_state.riders.items():
            platform = rider.get('platform', 'Others')
            if platform not in SUPPORTED_PLATFORMS:
                platform = 'Others'
                
            # Get rider stats from metrics system which also has historical data
            rider_stats = delivery_state.metrics.get('rider_stats', {}).get(rider_id, {})
            
            platform_metrics[platform]['earnings'] += rider_stats.get('earnings', 0.0)
            platform_metrics[platform]['orders'] += rider_stats.get('orders_completed', 0)
            platform_metrics[platform]['riders'] += 1
            
            if 'rating' in rider:
                platform_metrics[platform]['ratings'].append(rider['rating'])
    
    # Now look for any additional metrics in the rider_stats that might be from offline riders
    with delivery_state._metrics_lock:
        if 'rider_stats' in delivery_state.metrics:
            for rider_id, stats in delivery_state.metrics['rider_stats'].items():
                # Skip riders we've already processed (active riders)
                if rider_id in delivery_state.riders:
                    continue
                    
                # For offline riders, get their platform from the stats
                platform = stats.get('platform', 'Others')
                if platform not in SUPPORTED_PLATFORMS:
                    platform = 'Others'
                
                # Include their earnings and orders in the platform metrics
                if stats.get('earnings', 0.0) > 0 or stats.get('orders_completed', 0) > 0:
                    platform_metrics[platform]['earnings'] += stats.get('earnings', 0.0)
                    platform_metrics[platform]['orders'] += stats.get('orders_completed', 0)
                    platform_metrics[platform]['riders'] += 1
                    
                    if 'rating' in stats:
                        platform_metrics[platform]['ratings'].append(stats['rating'])
    
    # Calculate derived metrics for each platform
    for platform, data in platform_metrics.items():
        if data['riders'] > 0:
            # Average earnings per rider
            avg_earnings = data['earnings'] / data['riders']
            update_metric(f'{platform.lower()}_avg_earnings', avg_earnings)
            
            # Orders per rider
            orders_per_rider = data['orders'] / data['riders']
            update_metric(f'{platform.lower()}_orders_per_rider', orders_per_rider)
            
            # Average rating
            if data['ratings']:
                avg_rating = sum(data['ratings']) / len(data['ratings'])
                update_metric(f'{platform.lower()}_avg_rating', avg_rating)
            
            # Log results for debugging
            logger.debug(f"Platform {platform}: earnings={data['earnings']:.2f}, riders={data['riders']}, " +
                       f"avg_earnings={avg_earnings:.2f}, orders_per_rider={orders_per_rider:.2f}")


def export_platform_metrics_for_frontend() -> Dict[str, Any]:
    """
    Format platform metrics for frontend display.
    
    Returns:
        Dict: Platform metrics formatted for frontend
    """
    # Get platform rider counts
    platform_counts = get_platform_rider_counts()
    
    # Format as needed by the dashboard
    result = {}
    
    # Basic rider counts shown in the Platform Riders section
    for platform in SUPPORTED_PLATFORMS:
        # The frontend expects just the rider count as a direct value here
        result[platform] = platform_counts.get(platform, 0)
    
    # Add additional metrics if needed for advanced dashboard views
    for platform in SUPPORTED_PLATFORMS:
        platform_key = platform.lower()
        
        # Retrieve platform-specific metrics
        avg_earnings = get_metric(f'{platform_key}_avg_earnings')
        orders_per_rider = get_metric(f'{platform_key}_orders_per_rider')
        
        if avg_earnings is not None and orders_per_rider is not None:
            result[f'{platform}_metrics'] = {
                'avg_earnings': avg_earnings,
                'orders_per_rider': orders_per_rider
            }
    
    return result 