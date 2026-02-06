"""
Metrics Adapters - Adapters for integrating with existing metrics code

This module provides adapters to connect the new metrics system with the
existing backend code, ensuring backward compatibility while providing
a cleaner interface for future development.
"""

import logging
import threading
from typing import Dict, Any, Optional
import copy

from .core import update_all_metrics, export_metrics_for_frontend
from .registry import get_metric
from ..delivery_state import delivery_state
from ..socket_manager import socketio

logger = logging.getLogger(__name__)

# Background metrics update lock
_metrics_update_lock = threading.RLock()
_background_metrics_updating = False

def update_metrics() -> Dict[str, Any]:
    """
    Update and return metrics in the format expected by the existing codebase.
    This is a compatibility function that provides the same interface as the
    original update_metrics function in backend/metrics.py.
    
    Returns:
        Dict: Updated metrics in legacy format
    """
    # Use the new metrics system to update all metrics
    update_all_metrics()
    
    # Then get the frontend-friendly format for backward compatibility
    metrics = export_metrics_for_frontend()
    
    # Add specific fields expected by the original code
    # Ensure we maintain the rider_stats and platform_stats
    with delivery_state._metrics_lock:
        rider_stats = copy.deepcopy(delivery_state.metrics.get('rider_stats', {}))
        platform_stats = copy.deepcopy(delivery_state.metrics.get('platform_stats', {}))
        order_status_counts = copy.deepcopy(delivery_state.metrics.get('order_status_counts', {}))
        rider_state_metrics = copy.deepcopy(delivery_state.metrics.get('rider_state_metrics', {}))
    
    logger.debug(f"Platform stats before emission: {platform_stats}")
    metrics['rider_stats'] = rider_stats
    metrics['platform_stats'] = platform_stats
    metrics['order_status_counts'] = order_status_counts
    metrics['rider_state_metrics'] = rider_state_metrics
    
    # Calculate total and average active time metrics
    total_active_time = 0.0
    active_riders_count = 0
    
    for rider_id, stats in rider_stats.items():
        if 'active_time' in stats:
            total_active_time += stats['active_time']
            active_riders_count += 1
    
    # Add active time metrics to the overall metrics
    metrics['total_active_time'] = total_active_time
    metrics['avg_active_time'] = total_active_time / active_riders_count if active_riders_count > 0 else 0
    
    # Emit the metrics update if we have a socketio instance
    socketio.emit('metrics_update', metrics)
    
    return metrics

def update_metrics_in_background() -> None:
    """
    Update metrics in a background thread to avoid blocking the main simulation.
    This is a compatibility function that provides the same interface as the
    original update_metrics_in_background function in backend/metrics.py.
    """
    global _background_metrics_updating
    
    try:
        # Mark that we're updating metrics to prevent overlapping updates
        with _metrics_update_lock:
            if _background_metrics_updating:
                return
            _background_metrics_updating = True
        
        # Update metrics and emit network metrics update
        try:
            # Update metrics using the new implementation directly
            from .network import update_network_metrics, get_network_mode_metrics, update_time_series
            
            # Update time series first to ensure continuous data points
            if hasattr(delivery_state, 'env') and delivery_state.env:
                update_time_series(current_time=delivery_state.env.now)
            
            # Update the metrics
            update_network_metrics()
            # Get the metrics in the format expected by the frontend
            network_metrics = get_network_mode_metrics()
            
            logger.info(f"Updated network metrics in background thread")
            
            # Emit metrics update if we have data
            if network_metrics:
                socketio.emit('network_mode_metrics_update', network_metrics)
                logger.debug("Emitted network metrics from background thread")
        except Exception as network_error:
            logger.error(f"Error updating network metrics in background: {str(network_error)}")
            logger.error("Stack trace", exc_info=True)
    finally:
        # Always reset the flag to ensure future updates can proceed
        _background_metrics_updating = False

def track_empty_miles(rider_id: str, distance: float, movement_type: Optional[str] = None) -> None:
    """
    Track empty miles for a rider. This is a compatibility function that provides
    the same interface as the original track_empty_miles function in backend/metrics.py.
    
    Args:
        rider_id: The ID of the rider
        distance: The distance traveled
        movement_type: Optional type of movement
    """
    # Get the rider_stats from delivery_state
    with delivery_state._metrics_lock:
        rider_stats = delivery_state.metrics.get('rider_stats', {})
        
        # Initialize rider stats if needed
        if rider_id not in rider_stats:
            rider_stats[rider_id] = {
                'total_distance': 0.0,
                'first_mile_total': 0.0,
                'last_mile_total': 0.0,
                'empty_mile_total': 0.0,
                'earnings': 0.0,
                'total_time': 0.0,
                'active_time': 0.0,
                'idle_time': 0.0
            }
        
        # Update empty miles for this rider
        rider_stats[rider_id]['empty_mile_total'] = rider_stats[rider_id].get('empty_mile_total', 0.0) + distance
        rider_stats[rider_id]['total_distance'] = rider_stats[rider_id].get('total_distance', 0.0) + distance
        
        # Update additional fields based on movement type if provided
        if movement_type:
            rider_stats[rider_id][f'{movement_type}_distance'] = rider_stats[rider_id].get(f'{movement_type}_distance', 0.0) + distance
        
        # Update the delivery_state with the modified rider_stats
        delivery_state.metrics['rider_stats'] = rider_stats

def calculate_hypothesis_metrics() -> Dict[str, Any]:
    """
    Calculate metrics for optimization hypotheses. This is a compatibility 
    function that provides the same interface as the original calculate_hypothesis_metrics
    function in backend/metrics.py.
    
    Returns:
        Dict: Hypothesis metrics data
    """
    # Import from the metrics module, now that we've properly defined it there
    from . import OPTIMIZATION_HYPOTHESES
    
    results = {}
    
    for key, hypothesis in OPTIMIZATION_HYPOTHESES.items():
        metric_name = hypothesis.get('key_metric')
        target_percentage = hypothesis.get('target_percentage', 0.0)
        description = hypothesis.get('description', '')
        direction = hypothesis.get('direction', 'decrease')
        
        # Get the current metric value from our new metrics system
        current_value = get_metric(metric_name)
        
        # Get baseline value if available
        with delivery_state._metrics_lock:
            if hasattr(delivery_state, 'fleet_food_metrics') and delivery_state.fleet_food_metrics:
                baseline_value = delivery_state.fleet_food_metrics.get(metric_name, 0.0)
            else:
                baseline_value = 0.0
        
        # Calculate percentage change
        if baseline_value and baseline_value != 0:
            pct_change = ((current_value - baseline_value) / baseline_value) * 100.0
        else:
            pct_change = 0.0
        
        # Determine if we're making progress toward the target
        if direction == 'decrease':
            progress_pct = min(100.0, (pct_change / target_percentage) * 100.0) if target_percentage != 0 else 0.0
            is_improving = pct_change < 0  # Decreasing is improvement
        else:
            progress_pct = min(100.0, (pct_change / target_percentage) * 100.0) if target_percentage != 0 else 0.0
            is_improving = pct_change > 0  # Increasing is improvement
        
        # Store results
        results[key] = {
            'description': description,
            'target_percentage': target_percentage,
            'current_value': current_value,
            'baseline_value': baseline_value,
            'pct_change': pct_change,
            'progress_pct': progress_pct,
            'is_improving': is_improving,
            'direction': direction
        }
    
    return results

def log_comparative_statistics() -> None:
    """
    Log comparative statistics between fleet and network modes.
    This is a compatibility function that provides the same interface as the
    original log_comparative_statistics function in backend/metrics.py.
    """
    # Get network metrics using the new system
    network_metrics = export_metrics_for_frontend()
    
    # Get fleet metrics from delivery_state
    with delivery_state._metrics_lock:
        if hasattr(delivery_state, 'fleet_food_metrics') and delivery_state.fleet_food_metrics:
            fleet_metrics = delivery_state.fleet_food_metrics
        else:
            logger.info("No fleet metrics available for comparison")
            return
    
    # Log key metrics comparison
    logger.info("=== FLEET vs NETWORK MODE COMPARISON ===")
    
    # Define key metrics to compare
    key_metrics = [
        ('total_riders_created', 'Total Riders Created'),
        ('empty_miles_per_order', 'Empty Miles Per Order'),
        ('rider_utilization_rate', 'Rider Utilization Rate'),
        ('sla_compliance', 'SLA Compliance'),
        ('earnings_per_hour', 'Earnings Per Hour')
    ]
    
    for metric_key, metric_name in key_metrics:
        network_value = network_metrics.get(metric_key, 0)
        fleet_value = fleet_metrics.get(metric_key, 0)
        
        if fleet_value and fleet_value != 0:
            pct_change = ((network_value - fleet_value) / fleet_value) * 100.0
            change_text = f"{pct_change:+.1f}%"
        else:
            change_text = "N/A"
        
        logger.info(f"{metric_name}: FLEET={fleet_value:.2f}, NETWORK={network_value:.2f}, CHANGE={change_text}")
    
    logger.info("=====================================")

# Export legacy functions to maintain backward compatibility
__all__ = [
    'update_metrics',
    'update_metrics_in_background',
    'track_empty_miles',
    'calculate_hypothesis_metrics',
    'log_comparative_statistics'
] 