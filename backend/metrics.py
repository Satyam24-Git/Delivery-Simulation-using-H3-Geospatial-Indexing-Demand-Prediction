"""
Metrics Facade - Main entry point for metrics functionality

This module serves as a facade for the new metrics system, providing 
backward compatibility while using the new metrics module as the single source of truth.

IMPORTANT: All metrics functionality has been moved to the metrics/ directory.
This module now only provides backwards compatibility with existing code.
New code should import directly from the metrics/ modules.
"""

import logging
import traceback
import json
from datetime import datetime, timedelta
from .socket_manager import socketio
from .delivery_state import delivery_state
from .darkstore import DARK_STORES
from .darkstore_queue import queue_manager
from .utils import simpy_now_to_datetime, get_simpy_now_formatted
import threading
import copy
import time

# Import from our new metrics module
from .metrics import adapters
from .metrics.core import initialize_metrics
from .metrics.network import update_network_metrics, get_network_mode_metrics

logger = logging.getLogger(__name__)

# Initialize the metrics system when this module is imported
initialize_metrics()

# Define optimization hypotheses and their target improvements
# This will be moved to the metrics module in the future
OPTIMIZATION_HYPOTHESES = {
    'empty_miles_reduction': {
        'description': 'Reduction in empty miles per order',
        'target_percentage': -30.0,  # Target a 30% reduction
        'key_metric': 'empty_miles_per_order',
        'direction': 'decrease'  # Lower is better
    },
    'delivery_time_improvement': {
        'description': 'Improvement in average delivery time',
        'target_percentage': -20.0,  # Target a 20% reduction
        'key_metric': 'avg_delivery_time',
        'direction': 'decrease'  # Lower is better
    },
    'rider_efficiency': {
        'description': 'Improvement in rider utilization rate',
        'target_percentage': 15.0,  # Target a 15% increase
        'key_metric': 'rider_utilization_rate',
        'direction': 'increase'  # Higher is better
    },
    'sla_improvement': {
        'description': 'Improvement in SLA compliance',
        'target_percentage': 10.0,  # Target a 10% increase
        'key_metric': 'sla_compliance',
        'direction': 'increase'  # Higher is better
    }
}

# Forward to adapter functions to maintain backward compatibility
update_metrics_in_background = adapters.update_metrics_in_background
update_metrics = adapters.update_metrics
calculate_hypothesis_metrics = adapters.calculate_hypothesis_metrics
log_comparative_statistics = adapters.log_comparative_statistics
track_empty_miles = adapters.track_empty_miles

# Export functions to maintain backward compatibility
__all__ = [
    'update_metrics',
    'update_metrics_in_background',
    'calculate_hypothesis_metrics',
    'log_comparative_statistics',
    'track_empty_miles',
    'OPTIMIZATION_HYPOTHESES',
    'update_network_metrics',
    'get_network_mode_metrics'
]