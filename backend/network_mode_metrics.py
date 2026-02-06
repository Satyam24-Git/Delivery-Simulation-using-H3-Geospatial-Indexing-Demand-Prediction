# network_mode_metrics.py - Legacy wrapper for the new metrics system

import logging
import traceback
from datetime import datetime, timedelta
from .delivery_state import delivery_state
from .socket_manager import socketio
from .darkstore import DARK_STORES
import time

# Add imports for time handling utilities
from .utils import simpy_now_to_datetime, get_simpy_now_formatted

# Import the new implementations from the metrics module
from .metrics.network import update_network_metrics as new_update_network_metrics
from .metrics.network import get_network_mode_metrics as new_get_network_mode_metrics
from .metrics.network import TIME_SERIES_DATA

logger = logging.getLogger(__name__)

# Define rider states here to avoid circular import
# This should match the values in rider.py
RIDER_STATES_LOCAL = {
    'AVAILABLE': 'available',
    'ASSIGNED': 'assigned',
    'ENROUTE': 'enroute',
    'DELIVERING': 'delivering',
    'REPOSITIONING': 'repositioning'
}

# Define network mode metrics categories based on the markdown specification
NETWORK_MODE_METRICS = {
    "rider_efficiency": {
        "title": "Rider Efficiency Metrics",
        "metrics": {
            "total_rider_count": {
                "description": "Number of riders needed to fulfill all orders",
                "calculation": "Direct count",
                "target": "25% reduction",
                "value": 0,
                "baseline": 0,
                "change_pct": 0.0
            },
            "rider_utilization_rate": {
                "description": "Percentage of time riders are actively handling orders",
                "calculation": "Active time / Total time × 100%",
                "target": "Increase",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "orders_per_rider": {
                "description": "Average number of orders completed per rider",
                "calculation": "Total completed orders / Total riders",
                "target": "Increase",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "rider_time_distribution": {
                "description": "Breakdown of rider time spent in different states",
                "calculation": "% in each state (idle, moving to pickup, waiting, delivering)",
                "target": "Reduce idle time",
                "value": {
                    "idle": 0.0,
                    "moving_to_pickup": 0.0,
                    "waiting": 0.0,
                    "delivering": 0.0
                },
                "baseline": {
                    "idle": 0.0,
                    "moving_to_pickup": 0.0,
                    "waiting": 0.0,
                    "delivering": 0.0
                },
                "change_pct": {
                    "idle": 0.0,
                    "moving_to_pickup": 0.0,
                    "waiting": 0.0,
                    "delivering": 0.0
                }
            },
            "platform_specific_rider_count": {
                "description": "Number of riders by platform (Zomato, Zepto, etc.)",
                "calculation": "Direct count per platform",
                "target": "Monitor distribution",
                "value": {},
                "baseline": {},
                "change_pct": {}
            },
            "total_riders_created": {
                "description": "Total number of riders created during simulation",
                "calculation": "Cumulative counter",
                "target": "25% reduction",
                "value": 0,
                "baseline": 0,
                "change_pct": 0.0
            }
        }
    },
    "distance_movement": {
        "title": "Distance and Movement Metrics",
        "metrics": {
            "empty_miles_per_order": {
                "description": "Distance traveled without an active order",
                "calculation": "Total empty miles / Total orders",
                "target": "30% reduction",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "empty_miles_per_rider": {
                "description": "Average empty distance traveled per rider",
                "calculation": "Total empty miles / Total riders",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "first_mile_efficiency": {
                "description": "Average distance to pickup point",
                "calculation": "Total first mile distance / Total orders",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "last_mile_efficiency": {
                "description": "Average distance from pickup to dropoff",
                "calculation": "Total last mile distance / Total orders",
                "target": "Monitor",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "total_distance_per_order": {
                "description": "Average total distance per completed order",
                "calculation": "Total distance / Total completed orders",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "total_distance_per_rider": {
                "description": "Average total kilometers traveled per rider",
                "calculation": "Total distance / Total riders",
                "target": "Optimize",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "empty_miles_percentage": {
                "description": "Percentage of average rider total distance traveled without orders",
                "calculation": "Average of (Empty miles / Total miles) × 100% per rider",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "repositioning_distance": {
                "description": "Distance traveled for strategic repositioning",
                "calculation": "Total repositioning distance",
                "target": "Monitor efficiency",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            }
        }
    },
    "financial": {
        "title": "Financial Metrics",
        "metrics": {
            "rider_earnings_per_hour": {
                "description": "Average earnings per hour per rider",
                "calculation": "Total rider earnings / Total rider hours",
                "target": "20% increase",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "earnings_per_order": {
                "description": "Average earnings per order",
                "calculation": "Total rider earnings / Total completed orders",
                "target": "Monitor",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "earnings_per_kilometer": {
                "description": "Average earnings per kilometer traveled",
                "calculation": "Total rider earnings / Total kilometers",
                "target": "Increase",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "cost_efficiency": {
                "description": "Earnings per order relative to distance",
                "calculation": "Earnings per order / Total distance per order",
                "target": "Increase",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "platform_earnings_comparison": {
                "description": "Earnings breakdown by platform",
                "calculation": "Average earnings per platform",
                "target": "Identify opportunities",
                "value": {},
                "baseline": {},
                "change_pct": {}
            }
        }
    },
    "service_level": {
        "title": "Service Level Metrics",
        "metrics": {
            "pickup_sla_performance": {
                "description": "Percentage of orders picked up within SLA time",
                "calculation": "Orders within pickup SLA / Total orders × 100%",
                "target": "Maintain or improve",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "delivery_sla_performance": {
                "description": "Percentage of orders delivered within SLA time",
                "calculation": "Orders within delivery SLA / Total orders × 100%",
                "target": "Maintain or improve",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "avg_pickup_wait_time": {
                "description": "Average time restaurant/store waits for rider pickup",
                "calculation": "Sum of all pickup wait times / Total orders",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "avg_delivery_time": {
                "description": "Average time from order creation to delivery",
                "calculation": "Sum of all delivery times / Total orders",
                "target": "Maintain or improve",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "order_acceptance_rate": {
                "description": "Percentage of orders accepted by riders",
                "calculation": "Orders accepted / Orders assigned × 100%",
                "target": "Maintain or improve",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            }
        }
    },
    "darkstore": {
        "title": "Darkstore-Specific Metrics",
        "metrics": {
            "darkstore_coverage": {
                "description": "Average number of riders covering each darkstore",
                "calculation": "Sum of riders at darkstores / Number of darkstores",
                "target": "Optimize",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "darkstore_queue_length": {
                "description": "Average number of riders in queue at darkstores",
                "calculation": "Sum of queue lengths / Number of darkstores",
                "target": "Optimize",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "darkstore_wait_time": {
                "description": "Average time riders spend waiting at darkstores",
                "calculation": "Sum of wait times / Number of darkstore visits",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "darkstore_order_fulfillment": {
                "description": "Percentage of QC orders fulfilled by riders at darkstores",
                "calculation": "QC orders fulfilled / Total QC orders × 100%",
                "target": "100%",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            }
        }
    },
    "prediction": {
        "title": "Prediction Accuracy Metrics",
        "metrics": {
            "hotspot_prediction_accuracy": {
                "description": "Accuracy of predicted vs. actual hotspots",
                "calculation": "Orders within 500m of predicted hotspot / Total orders × 100%",
                "target": "Increase",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "rider_positioning_efficiency": {
                "description": "Effectiveness of rider positioning near demand",
                "calculation": "Orders with nearby riders / Total orders × 100%",
                "target": "Increase",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "demand_forecast_accuracy": {
                "description": "Accuracy of demand forecasting by time and location",
                "calculation": "Error between predicted and actual demand",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            }
        }
    },
    "order_metrics": {
        "title": "Order Metrics",
        "metrics": {
            "order_inflow_rate": {
                "description": "Number of orders per hour",
                "calculation": "Order count per hour window",
                "target": "Monitor",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "active_orders": {
                "description": "Number of active orders in the system",
                "calculation": "Count of orders in non-terminal states",
                "target": "Monitor",
                "value": 0,
                "baseline": 0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "order_density_heatmap": {
                "description": "Heatmap of order density",
                "calculation": "Spatial distribution of orders",
                "target": "Monitor",
                "value": {},
                "baseline": {},
                "change_pct": 0.0,
                "needs_heatmap": True
            },
            "rider_supply_heatmap": {
                "description": "Heatmap of rider supply",
                "calculation": "Spatial distribution of riders",
                "target": "Optimize distribution",
                "value": {},
                "baseline": {},
                "change_pct": 0.0,
                "needs_heatmap": True
            }
        }
    },
    "time_metrics": {
        "title": "Time Metrics",
        "metrics": {
            "order_creation_to_assignment": {
                "description": "Time from order creation to rider assignment",
                "calculation": "Assignment timestamp - Creation timestamp",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "first_mile_time": {
                "description": "Time taken to reach pickup location",
                "calculation": "Pickup timestamp - Assignment timestamp",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "pickup_wait_time": {
                "description": "Time spent waiting at pickup location",
                "calculation": "Pickup completed timestamp - Pickup arrival timestamp",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "last_mile_time": {
                "description": "Time taken from pickup to dropoff",
                "calculation": "Dropoff timestamp - Pickup completed timestamp",
                "target": "Maintain",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "final_mile_drop_time": {
                "description": "Time spent at dropoff location",
                "calculation": "Delivery timestamp - Dropoff arrival timestamp",
                "target": "Maintain",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "avg_rider_idle_time": {
                "description": "Average time riders spend idle",
                "calculation": "Sum of all idle times / Number of riders",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "wait_time_between_orders": {
                "description": "Average wait time between completing one order and receiving the next",
                "calculation": "Sum of wait times / Number of order transitions",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "wait_until_reposition_or_assignment": {
                "description": "Average wait time until a rider is repositioned or assigned a new order",
                "calculation": "Sum of wait times / Number of rider state transitions",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            }
        }
    },
    "distance_metrics": {
        "title": "Distance Metrics",
        "metrics": {
            "distance_to_nearest_rider": {
                "description": "Distance from order pickup to selected rider",
                "calculation": "Distance between order pickup location and assigned rider",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "duration_to_nearest_rider": {
                "description": "Duration to nearest rider at pickup",
                "calculation": "Travel time for nearest rider to reach pickup",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "avg_rider_first_mile": {
                "description": "Average rider total first mile",
                "calculation": "Sum of all rider first miles / Total riders",
                "target": "Optimize",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "avg_rider_last_mile": {
                "description": "Average rider total last mile",
                "calculation": "Sum of all rider last miles / Total riders",
                "target": "Monitor",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "avg_rider_empty_mile": {
                "description": "Average rider total empty mile",
                "calculation": "Sum of all rider empty miles / Total riders",
                "target": "Decrease",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            },
            "avg_rider_total_distance": {
                "description": "Average rider total distance",
                "calculation": "Sum of all rider distances / Total riders",
                "target": "Optimize",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0
            }
        }
    },
    "rider_metrics": {
        "title": "Rider Metrics",
        "metrics": {
            "idle_vs_occupied_percentage": {
                "description": "Idle vs occupied rider percentage",
                "calculation": "Idle riders / Total riders vs Occupied riders / Total riders",
                "target": "Increase occupancy",
                "value": {"idle": 0.0, "occupied": 0.0},
                "baseline": {"idle": 0.0, "occupied": 0.0},
                "change_pct": {"idle": 0.0, "occupied": 0.0},
                "time_series": [],
                "needs_graph": True
            },
            "riders_spawned_per_hour": {
                "description": "Number of new riders created per hour",
                "calculation": "Count of riders created in each hour window",
                "target": "Optimize",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "riders_logged_off_per_hour": {
                "description": "Number of riders logged off in an hour",
                "calculation": "Count of riders that became inactive in each hour window",
                "target": "Monitor",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "active_full_time_riders_per_hour": {
                "description": "Active full time riders per hour (10-hour shifts)",
                "calculation": "Count of active full-time riders in each hour window",
                "target": "Optimize",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "active_part_time_riders_per_hour": {
                "description": "Active part time riders per hour (4-hour shifts)",
                "calculation": "Count of active part-time riders in each hour window",
                "target": "Optimize",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "total_full_time_riders": {
                "description": "Total full time riders created (10-hour shifts)",
                "calculation": "Cumulative count of full-time riders",
                "target": "Monitor",
                "value": 0,
                "baseline": 0,
                "change_pct": 0.0
            },
            "total_part_time_riders": {
                "description": "Total part time riders created (4-hour shifts)",
                "calculation": "Cumulative count of part-time riders",
                "target": "Monitor",
                "value": 0,
                "baseline": 0,
                "change_pct": 0.0
            }
        }
    },
    "earnings_metrics": {
        "title": "Earnings Metrics",
        "metrics": {
            "avg_rider_earnings_per_hour": {
                "description": "Average rider earnings per hour",
                "calculation": "Total rider earnings / Total rider hours",
                "target": "Increase",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "avg_rider_earnings_total": {
                "description": "Average total earnings per rider",
                "calculation": "Total rider earnings / Total riders",
                "target": "Increase",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "earnings_to_distance_ratio": {
                "description": "Total distance to earnings ratio",
                "calculation": "Total rider earnings / Total distance traveled",
                "target": "Increase",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            }
        }
    },
    "environmental_metrics": {
        "title": "Environmental Metrics",
        "metrics": {
            "total_co2_emissions": {
                "description": "Total CO2 emissions in grams",
                "calculation": "Total distance * CO2 per km factor",
                "target": "Reduce",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            },
            "co2_per_order": {
                "description": "CO2 emissions per completed order",
                "calculation": "Total CO2 emissions / Total completed orders",
                "target": "Reduce",
                "value": 0.0,
                "baseline": 0.0,
                "change_pct": 0.0,
                "time_series": [],
                "needs_graph": True
            }
        }
    }
}

# Define time series tracking for metrics that need graphs
# TIME_SERIES_DATA is now imported from metrics.network
from .metrics.network import TIME_SERIES_DATA

# Maximum number of data points to keep in time series
MAX_TIME_SERIES_POINTS = 1000  # Increased from 100 to 1000 to preserve more history

# Function to initialize time series data structure
def initialize_time_series():
    """
    Initialize time series data - just a wrapper around the new metrics module.
    """
    # The initialization is now handled by the new metrics module
    logger.info("Time series initialization is handled by the new metrics module")
    return

# Function to update time series data
def update_time_series(current_time):
    """
    Update the time series data with current metric values
    
    Args:
        current_time: Current simulation time (datetime object)
    """
    global TIME_SERIES_DATA
    
    # Import delivery_state at the function scope to avoid UnboundLocalError
    from .delivery_state import delivery_state
    
    # Convert datetime to timestamp for consistent storage in time series
    # Properly handle time based on SimPy time model
    if current_time is None:
        # If no time provided, use current simulation time from delivery state
        if delivery_state.env:
            try:
                # Use SimPy time conversion utility to get current datetime
                from .utils import simpy_now_to_datetime
                current_time = simpy_now_to_datetime(delivery_state.env.now)
            except Exception as e:
                logger.error(f"Error getting SimPy time for time series: {str(e)}, using system time")
                current_time = datetime.now()
        else:
            logger.warning("No SimPy environment available for time_series update, using system time")
            current_time = datetime.now()
    
    # Ensure we have a valid datetime object
    if isinstance(current_time, datetime):
        timestamp_value = current_time.timestamp()
    else:
        # Already a numeric value or None
        timestamp_value = current_time
        logger.warning(f"Non-datetime value passed to update_time_series: {current_time}")
    
    # Check if this timestamp already exists (avoid duplicates)
    if TIME_SERIES_DATA["timestamp"] and abs(TIME_SERIES_DATA["timestamp"][-1] - timestamp_value) < 0.1:
        logger.debug(f"Skipping duplicate timestamp: {timestamp_value}")
        return
        
    # Add current timestamp
    TIME_SERIES_DATA["timestamp"].append(timestamp_value)
    
    # Limit array size by removing oldest data if needed
    if len(TIME_SERIES_DATA["timestamp"]) > MAX_TIME_SERIES_POINTS:
        TIME_SERIES_DATA["timestamp"] = TIME_SERIES_DATA["timestamp"][-MAX_TIME_SERIES_POINTS:]
    
    # Add current values for each metric
    for category_key, category in NETWORK_MODE_METRICS.items():
        for metric_key, metric in category["metrics"].items():
            full_key = f"{category_key}.{metric_key}"
            if full_key in TIME_SERIES_DATA["metrics"]:
                # Special handling for complex metrics
                if isinstance(metric["value"], dict):
                    # For metrics with dict values, store a snapshot copy
                    TIME_SERIES_DATA["metrics"][full_key].append(metric["value"].copy())
                else:
                    # For simple values, store directly
                    TIME_SERIES_DATA["metrics"][full_key].append(metric["value"])
                
                # Limit array size
                if len(TIME_SERIES_DATA["metrics"][full_key]) > MAX_TIME_SERIES_POINTS:
                    TIME_SERIES_DATA["metrics"][full_key] = TIME_SERIES_DATA["metrics"][full_key][-MAX_TIME_SERIES_POINTS:]
                    
    # Log update in debug mode - include current simulation mode for debugging
    mode = delivery_state.simulation_mode if hasattr(delivery_state, 'simulation_mode') else 'unknown'
    logger.debug(f"Updated time series data with timestamp {timestamp_value} in {mode} mode")

def safe_update_metric(metrics_data, category, metric_name, value):
    """Safely update a metric value with error handling.
    
    Args:
        metrics_data: Metrics data dictionary
        category: Category name (e.g., 'rider_efficiency')
        metric_name: Metric name (e.g., 'utilization_rate')
        value: Value to set
    
    Returns:
        True if update succeeded, False otherwise
    """
    try:
        metrics_data[category]["metrics"][metric_name]["value"] = value
        return True
    except KeyError:
        logger.debug(f"Metric key not found: {category}.metrics.{metric_name}")
        return False
    except Exception as e:
        logger.error(f"Error updating metric {category}.{metric_name}: {e}")
        return False

# Function to update network mode metrics
def update_network_metrics():
    """
    Update network mode metrics by calling the new implementation.
    This maintains backward compatibility with existing code that calls this function.
    """
    logger.info("Calling new metrics implementation from legacy wrapper")
    return new_update_network_metrics()

# Initialize time series data on module load
initialize_time_series()

# API endpoint to get the network mode metrics
def get_network_mode_metrics():
    """
    Get network mode metrics by calling the new implementation.
    This maintains backward compatibility with existing code that calls this function.
    """
    logger.info("Getting network metrics from new implementation via legacy wrapper")
    return new_get_network_mode_metrics()

# Initialize time series data - handled by the new implementation
# Keep this reference for backward compatibility
def initialize_time_series():
    """
    Initialize time series data - just a wrapper around the new implementation.
    """
    # The initialization is now handled by the new metrics module
    logger.info("Time series initialization is handled by the new metrics module")
    return 