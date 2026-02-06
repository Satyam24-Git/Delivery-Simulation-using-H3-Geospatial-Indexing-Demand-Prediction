"""
Metrics Module - Single Source of Truth for all Simulation Metrics

This module provides a centralized, consistent approach for defining, calculating,
and accessing all metrics in the simulation system.
"""

from .registry import MetricsRegistry, register_metric, get_metric, update_metric
from .core import MetricsManager, initialize_metrics, update_all_metrics
from .categories import METRIC_CATEGORIES, METRICS_DEFINITIONS
from .network import update_network_metrics, get_network_mode_metrics, update_time_series
from .adapters import update_metrics, update_metrics_in_background, track_empty_miles, calculate_hypothesis_metrics, log_comparative_statistics
from .rider_metrics import (
    initialize_rider_metrics, 
    update_rider_metrics, 
    export_rider_metrics,
    track_rider_creation, 
    track_rider_log_off
)

# Define optimization hypotheses and their target improvements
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

__all__ = [
    # Core metrics functionality
    'MetricsRegistry', 'register_metric', 'get_metric', 'update_metric',
    'MetricsManager', 'initialize_metrics', 'update_all_metrics',
    'METRIC_CATEGORIES', 'METRICS_DEFINITIONS',
    
    # Network integration
    'update_network_metrics', 'get_network_mode_metrics', 'update_time_series',
    
    # Legacy adapters
    'update_metrics', 'update_metrics_in_background', 'track_empty_miles', 'calculate_hypothesis_metrics', 'log_comparative_statistics',
    
    # Rider metrics
    'initialize_rider_metrics', 'update_rider_metrics', 'export_rider_metrics',
    'track_rider_creation', 'track_rider_log_off',
    
    # Optimization hypotheses
    'OPTIMIZATION_HYPOTHESES'
] 