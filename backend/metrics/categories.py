"""
Metrics Categories and Definitions

This module defines all metric categories and standard metrics used in the system.
"""

from typing import Dict, Any

# Define standard metric categories
METRIC_CATEGORIES = {
    'basic': {
        'name': 'Basic Metrics',
        'description': 'Core simulation counters and basic metrics'
    },
    'rider': {
        'name': 'Rider Metrics',
        'description': 'Metrics related to rider performance and utilization'
    },
    'time': {
        'name': 'Time Metrics',
        'description': 'Metrics related to various time measurements'
    },
    'distance': {
        'name': 'Distance Metrics',
        'description': 'Metrics related to distance traveled and efficiency'
    },
    'order': {
        'name': 'Order Metrics',
        'description': 'Metrics related to orders and their lifecycle'
    },
    'sla': {
        'name': 'SLA Metrics',
        'description': 'Service Level Agreement compliance metrics'
    },
    'financial': {
        'name': 'Financial Metrics',
        'description': 'Metrics related to earnings and financial performance'
    },
    'darkstore': {
        'name': 'Darkstore Metrics',
        'description': 'Metrics specific to darkstore operations'
    },
    'environmental': {
        'name': 'Environmental Metrics',
        'description': 'Metrics tracking environmental impact'
    }
}

# Define standard metrics with their definitions
# This acts as both documentation and structured data for the metrics system
METRICS_DEFINITIONS = {
    # Basic counters
    'total_orders': {
        'category': 'basic',
        'description': 'Total number of orders created',
        'unit': '',
        'default_value': 0
    },
    'completed_orders': {
        'category': 'basic',
        'description': 'Number of completed orders',
        'unit': '',
        'default_value': 0
    },
    'active_orders': {
        'category': 'order',
        'description': 'Number of active orders in the system',
        'unit': '',
        'default_value': 0
    },
    'order_inflow_rate': {
        'category': 'order',
        'description': 'Number of orders per hour',
        'unit': 'orders/hr',
        'default_value': 0.0
    },
    'active_riders': {
        'category': 'basic',
        'description': 'Number of active riders (not idle)',
        'unit': '',
        'default_value': 0
    },
    'available_riders': {
        'category': 'basic',
        'description': 'Number of available riders (without active orders)',
        'unit': '',
        'default_value': 0
    },
    'idle_riders': {
        'category': 'basic',
        'description': 'Number of idle riders (available and not moving)',
        'unit': '',
        'default_value': 0
    },
    'total_riders_created': {
        'category': 'basic',
        'description': 'Total number of riders created',
        'unit': '',
        'default_value': 0
    },
    
    # Rider metrics
    'rider_utilization_rate': {
        'category': 'rider',
        'description': 'Percentage of time riders are actively handling orders',
        'unit': '%',
        'default_value': 0.0,
        'dependencies': ['active_time', 'total_time']
    },
    'orders_per_rider': {
        'category': 'rider',
        'description': 'Average number of orders completed per rider',
        'unit': '',
        'default_value': 0.0,
        'dependencies': ['completed_orders', 'total_riders_created']
    },
    'active_rider_percentage': {
        'category': 'rider',
        'description': 'Percentage of riders that are active',
        'unit': '%',
        'default_value': 0.0,
        'dependencies': ['active_riders', 'total_riders_created']
    },
    
    # Time metrics
    'total_time': {
        'category': 'time',
        'description': 'Total time across all riders',
        'unit': 'min',
        'default_value': 0.0
    },
    'active_time': {
        'category': 'time',
        'description': 'Time spent on active tasks',
        'unit': 'min',
        'default_value': 0.0
    },
    'idle_time': {
        'category': 'time',
        'description': 'Time spent idle',
        'unit': 'min',
        'default_value': 0.0
    },
    'moving_to_pickup_time': {
        'category': 'time',
        'description': 'Time spent moving to pickup',
        'unit': 'min',
        'default_value': 0.0
    },
    'waiting_time': {
        'category': 'time',
        'description': 'Time spent waiting at pickup',
        'unit': 'min',
        'default_value': 0.0
    },
    'delivering_time': {
        'category': 'time',
        'description': 'Time spent delivering',
        'unit': 'min',
        'default_value': 0.0
    },
    'avg_pickup_time': {
        'category': 'time',
        'description': 'Average time to pickup',
        'unit': 'min',
        'default_value': 0.0
    },
    'avg_delivery_time': {
        'category': 'time',
        'description': 'Average total delivery time',
        'unit': 'min',
        'default_value': 0.0
    },
    'order_creation_to_assignment': {
        'category': 'time',
        'description': 'Average time from order creation to rider assignment',
        'unit': 'min',
        'default_value': 0.0
    },
    'first_mile_time': {
        'category': 'time',
        'description': 'Average time from assignment to pickup arrival',
        'unit': 'min',
        'default_value': 0.0
    },
    'pickup_wait_time': {
        'category': 'time',
        'description': 'Average wait time at pickup',
        'unit': 'min',
        'default_value': 0.0
    },
    'last_mile_time': {
        'category': 'time',
        'description': 'Average time from pickup to dropoff',
        'unit': 'min',
        'default_value': 0.0
    },
    'final_mile_drop_time': {
        'category': 'time',
        'description': 'Average time for final dropoff process',
        'unit': 'min',
        'default_value': 0.0
    },
    'wait_until_reposition_or_assignment': {
        'category': 'time',
        'description': 'Average wait time until reposition or order assignment',
        'unit': 'min',
        'default_value': 0.0
    },
    'wait_time_between_orders': {
        'category': 'time',
        'description': 'Average wait time between orders',
        'unit': 'min',
        'default_value': 0.0
    },
    
    # Distance metrics
    'total_distance': {
        'category': 'distance',
        'description': 'Total distance traveled by all riders',
        'unit': 'km',
        'default_value': 0.0
    },
    'total_first_mile': {
        'category': 'distance',
        'description': 'Total first mile distance (rider to pickup)',
        'unit': 'km',
        'default_value': 0.0
    },
    'total_last_mile': {
        'category': 'distance',
        'description': 'Total last mile distance (pickup to dropoff)',
        'unit': 'km',
        'default_value': 0.0
    },
    'total_empty_miles': {
        'category': 'distance',
        'description': 'Total empty miles distance (repositioning and returning)',
        'unit': 'km',
        'default_value': 0.0
    },
    'avg_first_mile': {
        'category': 'distance',
        'description': 'Average first mile distance per order',
        'unit': 'km',
        'default_value': 0.0,
        'dependencies': ['total_first_mile', 'total_orders']
    },
    'avg_last_mile': {
        'category': 'distance',
        'description': 'Average last mile distance per order',
        'unit': 'km',
        'default_value': 0.0,
        'dependencies': ['total_last_mile', 'total_orders']
    },
    'avg_empty_mile': {
        'category': 'distance',
        'description': 'Average empty mile distance per order',
        'unit': 'km',
        'default_value': 0.0,
        'dependencies': ['total_empty_miles', 'total_orders']
    },
    'empty_miles_percentage': {
        'category': 'distance',
        'description': 'Percentage of total distance that is empty miles',
        'unit': '%',
        'default_value': 0.0,
        'dependencies': ['total_empty_miles', 'total_distance']
    },
    'empty_miles_per_order': {
        'category': 'distance',
        'description': 'Average empty miles per order',
        'unit': 'km',
        'default_value': 0.0,
        'dependencies': ['total_empty_miles', 'completed_orders']
    },
    'empty_miles_per_rider': {
        'category': 'distance',
        'description': 'Average empty miles per rider',
        'unit': 'km',
        'default_value': 0.0,
        'dependencies': ['total_empty_miles', 'total_riders_created']
    },
    'distance_to_nearest_rider': {
        'category': 'distance',
        'description': 'Distance to nearest rider at pickup',
        'unit': 'km',
        'default_value': 0.0
    },
    'total_distance_per_order': {
        'category': 'distance',
        'description': 'Average total distance per order',
        'unit': 'km',
        'default_value': 0.0,
        'dependencies': ['total_distance', 'completed_orders']
    },
    'total_distance_per_rider': {
        'category': 'distance',
        'description': 'Average total distance per rider',
        'unit': 'km',
        'default_value': 0.0,
        'dependencies': ['total_distance', 'total_riders_created']
    },
    
    # SLA metrics
    'sla_compliance': {
        'category': 'sla',
        'description': 'Percentage of orders delivered within SLA',
        'unit': '%',
        'default_value': 0.0
    },
    'pickup_sla_percentage': {
        'category': 'sla',
        'description': 'Percentage of pickups completed within SLA',
        'unit': '%',
        'default_value': 0.0
    },
    'delivery_sla_percentage': {
        'category': 'sla',
        'description': 'Percentage of deliveries completed within SLA',
        'unit': '%',
        'default_value': 0.0
    },
    
    # Financial metrics
    'total_earnings': {
        'category': 'financial',
        'description': 'Total earnings across all riders',
        'unit': '₹',
        'default_value': 0.0
    },
    'avg_rider_earnings': {
        'category': 'financial',
        'description': 'Average earnings per rider',
        'unit': '₹',
        'default_value': 0.0,
        'dependencies': ['total_earnings', 'total_riders_created']
    },
    'earnings_per_hour': {
        'category': 'financial',
        'description': 'Average earnings per hour',
        'unit': '₹/hr',
        'default_value': 0.0,
        'dependencies': ['total_earnings', 'total_time']
    },
    'earnings_per_km': {
        'category': 'financial',
        'description': 'Average earnings per kilometer',
        'unit': '₹/km',
        'default_value': 0.0,
        'dependencies': ['total_earnings', 'total_distance']
    },
    'earnings_per_order': {
        'category': 'financial',
        'description': 'Average earnings per order',
        'unit': '₹',
        'default_value': 0.0,
        'dependencies': ['total_earnings', 'completed_orders']
    },
    'cost_efficiency': {
        'category': 'financial',
        'description': 'Earnings per order divided by distance per order',
        'unit': '₹/km',
        'default_value': 0.0,
        'dependencies': ['earnings_per_order', 'total_distance_per_order']
    },
    
    # Darkstore metrics
    'darkstore_coverage': {
        'category': 'darkstore',
        'description': 'Percentage of darkstores with rider coverage',
        'unit': '%',
        'default_value': 0.0
    },
    'avg_darkstore_queue': {
        'category': 'darkstore',
        'description': 'Average queue length at darkstores',
        'unit': '',
        'default_value': 0.0
    },
    'darkstore_wait_time': {
        'category': 'darkstore',
        'description': 'Average wait time at darkstores',
        'unit': 'min',
        'default_value': 0.0
    },
    
    # Environmental metrics
    'co2_emissions_total': {
        'category': 'environmental',
        'description': 'Total CO2 emissions (estimated)',
        'unit': 'g',
        'default_value': 0.0,
        'dependencies': ['total_distance']
    },
    'co2_emissions_per_order': {
        'category': 'environmental',
        'description': 'CO2 emissions per order (estimated)',
        'unit': 'g',
        'default_value': 0.0,
        'dependencies': ['co2_emissions_total', 'completed_orders']
    },
    
    # New distance metrics for the dashboard
    'duration_to_nearest_rider': {
        'category': 'time',
        'description': 'Duration to nearest rider at pickup',
        'unit': 'min',
        'default_value': 0.0
    },
    'avg_rider_first_mile': {
        'category': 'distance',
        'description': 'Average rider first mile distance',
        'unit': 'km',
        'default_value': 0.0
    },
    'avg_rider_last_mile': {
        'category': 'distance',
        'description': 'Average rider last mile distance',
        'unit': 'km',
        'default_value': 0.0
    },
    'avg_rider_empty_mile': {
        'category': 'distance',
        'description': 'Average rider empty mile distance',
        'unit': 'km',
        'default_value': 0.0
    },
    'avg_rider_total_distance': {
        'category': 'distance',
        'description': 'Average rider total distance',
        'unit': 'km',
        'default_value': 0.0
    }
}

# Helper function to get metric definition by name
def get_metric_definition(name: str) -> Dict[str, Any]:
    """
    Get the definition of a specific metric.
    
    Args:
        name: The name of the metric
        
    Returns:
        Dict: The metric definition or an empty dict if not found
    """
    return METRICS_DEFINITIONS.get(name, {}) 