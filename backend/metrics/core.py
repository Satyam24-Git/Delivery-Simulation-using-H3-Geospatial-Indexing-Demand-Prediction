"""
Metrics Core - Core functionality for metrics management

This module provides the central metrics manager and core functions for
initializing, calculating, and updating metrics in the system.
"""

import logging
import threading
from typing import Dict, Any, Optional, List, Callable
from datetime import datetime
import copy
import math
import traceback

from .registry import MetricsRegistry, register_metric, update_metric, get_metric
from .categories import METRICS_DEFINITIONS
from ..delivery_state import delivery_state
from ..utils import simpy_now_to_datetime
from ..earnings import calculate_actual_order_earnings, get_rider_earnings

logger = logging.getLogger(__name__)

class MetricsManager:
    """
    Manages the lifecycle and operations of metrics in the system.
    Provides methods for initialization, calculation, and updates.
    """
    
    _instance = None
    _lock = threading.RLock()
    
    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(MetricsManager, cls).__new__(cls)
                cls._instance._registry = MetricsRegistry()
                cls._instance._calculators = {}
                cls._instance._initialized = False
            return cls._instance
    
    def initialize(self) -> None:
        """
        Initialize the metrics system, registering all standard metrics.
        """
        if self._initialized:
            logger.debug("Metrics system already initialized")
            return
        
        # Register all metrics from the definitions
        for name, definition in METRICS_DEFINITIONS.items():
            register_metric(
                name=name,
                category=definition.get('category', 'uncategorized'),
                description=definition.get('description', ''),
                unit=definition.get('unit', ''),
                default_value=definition.get('default_value', 0),
                dependencies=definition.get('dependencies', None)
            )
            
            # If this metric has a calculator function, register it
            if name in self._calculators:
                self._registry._calculators[name] = self._calculators[name]
        
        # Register metric calculator functions
        self._register_calculators()
        
        self._initialized = True
        logger.info(f"Metrics system initialized with {len(METRICS_DEFINITIONS)} standard metrics")
    
    def _register_calculators(self) -> None:
        """
        Register calculator functions for metrics that can be calculated from others.
        """
        # Register calculator for rider_utilization_rate
        self._registry._calculators['rider_utilization_rate'] = lambda active_time, total_time: (
            (active_time / total_time) * 100.0 if total_time > 0 else 0.0
        )
        
        # Orders per rider
        self._registry._calculators['orders_per_rider'] = lambda completed_orders, total_riders_created: (
            completed_orders / total_riders_created if total_riders_created > 0 else 0.0
        )
        
        # Active rider percentage
        self._registry._calculators['active_rider_percentage'] = lambda active_riders, total_riders_created: (
            (active_riders / total_riders_created) * 100.0 if total_riders_created > 0 else 0.0
        )
        
        # Average first mile
        self._registry._calculators['avg_first_mile'] = lambda total_first_mile, total_orders: (
            total_first_mile / total_orders if total_orders > 0 else 0.0
        )
        
        # Average last mile
        self._registry._calculators['avg_last_mile'] = lambda total_last_mile, total_orders: (
            total_last_mile / total_orders if total_orders > 0 else 0.0
        )
        
        # Average empty mile
        self._registry._calculators['avg_empty_mile'] = lambda total_empty_miles, total_orders: (
            total_empty_miles / total_orders if total_orders > 0 else 0.0
        )
        
        # Empty miles percentage
        self._registry._calculators['empty_miles_percentage'] = lambda total_empty_miles, total_distance: (
            (total_empty_miles / total_distance) * 100.0 if total_distance > 0 else 0.0
        )
        
        # Empty miles per order
        self._registry._calculators['empty_miles_per_order'] = lambda total_empty_miles, completed_orders: (
            total_empty_miles / completed_orders if completed_orders > 0 else 0.0
        )
        
        # Empty miles per rider
        self._registry._calculators['empty_miles_per_rider'] = lambda total_empty_miles, total_riders_created: (
            total_empty_miles / total_riders_created if total_riders_created > 0 else 0.0
        )
        
        # Total distance per order
        self._registry._calculators['total_distance_per_order'] = lambda total_distance, completed_orders: (
            total_distance / completed_orders if completed_orders > 0 else 0.0
        )
        
        # Total distance per rider
        self._registry._calculators['total_distance_per_rider'] = lambda total_distance, total_riders_created: (
            total_distance / total_riders_created if total_riders_created > 0 else 0.0
        )
        
        # Average rider earnings
        self._registry._calculators['avg_rider_earnings'] = lambda total_earnings, total_riders_created: (
            total_earnings / total_riders_created if total_riders_created > 0 else 0.0
        )
        
        # Earnings per hour (convert seconds to hours)
        self._registry._calculators['earnings_per_hour'] = lambda total_earnings, total_time: (
            (total_earnings / (total_time / 3600.0)) if total_time > 0 else 0.0
        )
        
        # Earnings per km
        self._registry._calculators['earnings_per_km'] = lambda total_earnings, total_distance: (
            total_earnings / total_distance if total_distance > 0 else 0.0
        )
        
        # Earnings per order
        self._registry._calculators['earnings_per_order'] = lambda total_earnings, completed_orders: (
            total_earnings / completed_orders if completed_orders > 0 else 0.0
        )
        
        # Cost efficiency
        self._registry._calculators['cost_efficiency'] = lambda earnings_per_order, total_distance_per_order: (
            earnings_per_order / total_distance_per_order if total_distance_per_order > 0 else 0.0
        )
        
        # CO2 emissions total (100g per km as a simple estimate)
        self._registry._calculators['co2_emissions_total'] = lambda total_distance: (
            total_distance * 100.0  # 100g CO2 per km as a simple estimate
        )
        
        # CO2 emissions per order
        self._registry._calculators['co2_emissions_per_order'] = lambda co2_emissions_total, completed_orders: (
            co2_emissions_total / completed_orders if completed_orders > 0 else 0.0
        )
    
    def register_calculator(self, metric_name: str, calculator_func: Callable) -> None:
        """
        Register a custom calculator function for a metric.
        
        Args:
            metric_name: The name of the metric
            calculator_func: The function to calculate the metric
        """
        self._calculators[metric_name] = calculator_func
        
        # If metrics are already initialized, also update the registry
        if self._initialized:
            self._registry._calculators[metric_name] = calculator_func
    
    def update_all(self) -> Dict[str, Any]:
        """
        Update all metrics from the delivery state and return the current metrics.
        
        Returns:
            Dict[str, Any]: The updated metrics
        """
        # Make sure we're initialized
        if not self._initialized:
            self.initialize()
            
        # Import here to avoid circular imports
        from .platform_metrics import update_platform_metrics
        from .time_metrics import update_specialized_time_metrics

        # Count orders directly from the source to ensure accuracy
        with delivery_state._orders_lock:
            # Count total orders
            total_orders = len(delivery_state.orders)
            
            # Count completed orders by iterating through all orders
            completed_orders = sum(1 for order in delivery_state.orders.values() if order.get('status') == 'completed')
            
            # Set the values in both places for consistency
            with delivery_state._metrics_lock:
                delivery_state.total_orders = total_orders
                delivery_state.completed_orders = completed_orders
                delivery_state.metrics['total_orders'] = total_orders
                delivery_state.metrics['completed_orders'] = completed_orders
        
        # Update the metrics with the synchronized values
        update_metric('total_orders', total_orders)
        update_metric('completed_orders', completed_orders)
        
        # Calculate active orders (non-completed orders)
        active_orders = total_orders - completed_orders
        update_metric('active_orders', active_orders)

        # Rider counts
        total_riders = len(delivery_state.riders)
        update_metric('total_riders_created', total_riders)
        
        active_riders = 0
        available_riders = 0
        idle_riders = 0
        
        # Distance metrics
        total_distance = 0
        total_first_mile = 0
        total_last_mile = 0
        total_empty_miles = 0
        
        # Time metrics
        total_active_seconds = 0
        total_idle_seconds = 0
        
        # Calculate rider-specific metrics
        all_rider_first_miles = []
        all_rider_last_miles = []
        all_rider_empty_miles = []
        all_rider_total_distances = []
        nearest_rider_distances = []
        nearest_rider_durations = []
        
        for rider_id, rider in delivery_state.riders.items():
            # Basic counts
            if rider['status'] != 'available':
                active_riders += 1
            else:
                available_riders += 1
                if rider.get('is_idle', False):
                    idle_riders += 1
            
            # Accumulate distance metrics from both the rider object and rider_stats
            # First get stats from the rider object
            rider_total_distance = rider.get('total_distance', 0)
            rider_first_mile = rider.get('first_mile_total', 0)
            rider_last_mile = rider.get('last_mile_total', 0)
            rider_empty_miles = rider.get('empty_mile_total', 0)
            
            # Then check if there are rider stats in metrics
            rider_stats = {}
            if 'rider_stats' in delivery_state.metrics and rider_id in delivery_state.metrics['rider_stats']:
                rider_stats = delivery_state.metrics['rider_stats'][rider_id]
                
                # Use stats from metrics if they exist and are larger
                if 'total_distance' in rider_stats and rider_stats['total_distance'] > rider_total_distance:
                    rider_total_distance = rider_stats['total_distance']
                if 'first_mile_total' in rider_stats and rider_stats['first_mile_total'] > rider_first_mile:
                    rider_first_mile = rider_stats['first_mile_total']
                if 'last_mile_total' in rider_stats and rider_stats['last_mile_total'] > rider_last_mile:
                    rider_last_mile = rider_stats['last_mile_total']
                if 'empty_mile_total' in rider_stats and rider_stats['empty_mile_total'] > rider_empty_miles:
                    rider_empty_miles = rider_stats['empty_mile_total']
            
            # CRITICAL FIX: Cap first_mile metrics at our defined limits for consistency
            # Get the rider's platform and determine the appropriate distance limit
            is_qc_rider = rider.get('is_qc_rider', False)
            is_network_mode = delivery_state.simulation_mode == "network"
            
            # Set max distance based on order type and mode
            if is_qc_rider:
                if is_network_mode:
                    first_mile_cap = 2.0  # QC in network mode
                else:
                    first_mile_cap = 0.2  # QC in fleet mode
            else:
                first_mile_cap = 5.0  # Food orders
            
            # Check if first_mile exceeds the cap and log for transparency
            if rider_first_mile > first_mile_cap * 2:  # Allow double the cap for metrics to avoid too aggressive capping
                logger.warning(f"METRICS CAPPING: Rider {rider_id} first_mile_total capped from {rider_first_mile:.2f}km to {first_mile_cap:.2f}km to match distance limits")
                # Store original for reference
                rider_first_mile_original = rider_first_mile
                # Cap the value for metrics calculations
                rider_first_mile = first_mile_cap
                
                # Update the rider stats for consistency
                if 'rider_stats' in delivery_state.metrics and rider_id in delivery_state.metrics['rider_stats']:
                    # Store original uncapped value for reference
                    delivery_state.metrics['rider_stats'][rider_id]['first_mile_total_original'] = rider_first_mile_original
                    # Update with capped value for future calculations
                    delivery_state.metrics['rider_stats'][rider_id]['first_mile_total'] = rider_first_mile
                
                # Also update rider object for UI consistency
                rider['first_mile_total'] = rider_first_mile
                rider['first_mile_total_original'] = rider_first_mile_original
            
            # Accumulate the metrics
            total_distance += rider_total_distance
            all_rider_total_distances.append(rider_total_distance)
            
            total_first_mile += rider_first_mile
            all_rider_first_miles.append(rider_first_mile)
            
            total_last_mile += rider_last_mile
            all_rider_last_miles.append(rider_last_mile)
            
            total_empty_miles += rider_empty_miles
            all_rider_empty_miles.append(rider_empty_miles)
            
            # Collect distance to nearest rider data (if available)
            if 'nearest_rider_distance' in rider_stats:
                nearest_rider_distances.append(rider_stats['nearest_rider_distance'])
            elif 'nearest_rider_distance' in rider:
                nearest_rider_distances.append(rider['nearest_rider_distance'])
                
            if 'nearest_rider_duration' in rider_stats:
                nearest_rider_durations.append(rider_stats['nearest_rider_duration'])
            elif 'nearest_rider_duration' in rider:
                nearest_rider_durations.append(rider['nearest_rider_duration'])
                
            # Accumulate time metrics
            rider_active_seconds = 0
            rider_idle_seconds = 0
            
            if 'active_seconds' in rider_stats:
                rider_active_seconds = rider_stats['active_seconds']
            elif 'active_time' in rider_stats:
                rider_active_seconds = rider_stats['active_time'] * 60  # Convert minutes to seconds
                
            if 'idle_seconds' in rider_stats:
                rider_idle_seconds = rider_stats['idle_seconds']
            elif 'idle_time' in rider_stats:
                rider_idle_seconds = rider_stats['idle_time'] * 60  # Convert minutes to seconds
                
            total_active_seconds += rider_active_seconds
            total_idle_seconds += rider_idle_seconds
        
        # Update rider count metrics
        update_metric('active_riders', active_riders)
        update_metric('available_riders', available_riders)
        update_metric('idle_riders', idle_riders)
        
        # Update average rider metrics for distances if data available
        if all_rider_first_miles:
            avg_rider_first_mile = sum(all_rider_first_miles) / len(all_rider_first_miles)
            update_metric('avg_rider_first_mile', avg_rider_first_mile)
            
        if all_rider_last_miles:
            avg_rider_last_mile = sum(all_rider_last_miles) / len(all_rider_last_miles)
            update_metric('avg_rider_last_mile', avg_rider_last_mile)
            
        if all_rider_empty_miles:
            avg_rider_empty_mile = sum(all_rider_empty_miles) / len(all_rider_empty_miles)
            update_metric('avg_rider_empty_mile', avg_rider_empty_mile)
            
        if all_rider_total_distances:
            avg_rider_total_distance = sum(all_rider_total_distances) / len(all_rider_total_distances)
            update_metric('avg_rider_total_distance', avg_rider_total_distance)
            
        # Update nearest rider metrics - using most recent value if available
        if nearest_rider_distances:
            # For now, we'll use the most recent nearest rider distance
            # In a real system, you might want a different aggregation method
            update_metric('distance_to_nearest_rider', nearest_rider_distances[-1])
            
        if nearest_rider_durations:
            # Duration in minutes (assuming durations are in seconds)
            update_metric('duration_to_nearest_rider', nearest_rider_durations[-1] / 60.0)

        # Calculate derived metrics
        self.calculate_derived()
        
        # After all the base metrics are calculated, update specialized metrics
        # Update platform-specific metrics
        try:
            update_platform_metrics()
        except Exception as e:
            logger.error(f"Error updating platform metrics: {e}")
            
        # Update specialized time metrics
        try:
            update_specialized_time_metrics()
        except Exception as e:
            logger.error(f"Error updating specialized time metrics: {e}")
        
        # Update basic counters
        update_metric('total_distance', total_distance)
        update_metric('total_first_mile', total_first_mile)
        update_metric('total_last_mile', total_last_mile)
        update_metric('total_empty_miles', total_empty_miles)
        update_metric('total_time', total_active_seconds + total_idle_seconds)
        update_metric('active_time', total_active_seconds)
        update_metric('idle_time', total_idle_seconds)
        
        # Calculate platform-specific earnings using earnings.py module
        try:
            # Initialize total earnings
            total_earnings = 0.0
            
            # Iterate through all riders with earnings
            for rider_id, rider in delivery_state.riders.items():
                # Get earnings directly from rider_stats which is updated by earnings.py
                rider_earnings = get_rider_earnings(rider_id)
                total_earnings += rider_earnings
            
            # Update the total earnings metric
            update_metric('total_earnings', total_earnings)
            
        except Exception as e:
            logger.error(f"Error calculating total earnings: {e}")
            # Fallback to old calculation if there's an error
            billable_distance = total_first_mile + total_last_mile
            update_metric('total_earnings', billable_distance * 15.0)
        
        # Update SLA metrics if available
        sla_metrics = delivery_state.metrics.get('sla_metrics', {})
        if sla_metrics:
            update_metric('sla_compliance', sla_metrics.get('sla_compliance', 0.0))
            update_metric('pickup_sla_percentage', sla_metrics.get('pickup_sla_percentage', 0.0))
            update_metric('delivery_sla_percentage', sla_metrics.get('delivery_sla_percentage', 0.0))
        
        # Update time metrics
        time_metrics = delivery_state.metrics.get('time_metrics', {})
        if time_metrics:
            update_metric('avg_pickup_time', time_metrics.get('avg_pickup_time', 0.0))
            update_metric('avg_delivery_time', time_metrics.get('avg_delivery_time', 0.0))
            update_metric('order_creation_to_assignment', time_metrics.get('order_creation_to_assignment', 0.0))
            update_metric('first_mile_time', time_metrics.get('first_mile_time', 0.0))
            update_metric('pickup_wait_time', time_metrics.get('pickup_wait_time', 0.0))
            update_metric('last_mile_time', time_metrics.get('last_mile_time', 0.0))
            update_metric('final_mile_drop_time', time_metrics.get('final_mile_drop_time', 0.0))
            
            # Also update idle time metrics
            update_metric('avg_rider_idle_time', self.calculate_avg_rider_idle_time())
            update_metric('wait_time_between_orders', self.calculate_wait_time_between_orders())
            update_metric('wait_until_reposition_or_assignment', self.calculate_wait_until_reposition_or_assignment())
        
        # Update darkstore metrics
        darkstore_metrics = delivery_state.metrics.get('darkstore_metrics', {})
        if darkstore_metrics:
            update_metric('darkstore_coverage', darkstore_metrics.get('darkstore_coverage', 0.0))
            update_metric('avg_darkstore_queue', darkstore_metrics.get('avg_darkstore_queue', 0.0))
            update_metric('darkstore_wait_time', darkstore_metrics.get('darkstore_wait_time', 0.0))
        
        # Calculate derived metrics
        self._registry.calculate_all()
        
        # Calculate order inflow rate - orders per hour
        try:
            if delivery_state.env:
                # Get current simulation time
                sim_time = delivery_state.env.now
                
                if sim_time > 0:
                    # Calculate orders per hour using a 15-minute rolling window
                    # for more readable charts in shorter simulations
                    current_time = sim_time
                    # Define window size in seconds (15 minutes = 900 seconds)
                    window_size = 900
                    
                    # Count orders created in the last window_size seconds
                    with delivery_state._orders_lock:
                        recent_orders = [
                            t for t in delivery_state.order_creation_times 
                            if current_time - t <= window_size
                        ]
                        
                        # Calculate orders per hour based on this window
                        order_count = len(recent_orders)
                        # Convert to hourly rate (3600 seconds in an hour)
                        order_inflow_rate = order_count * (3600 / window_size)
                        
                        update_metric('order_inflow_rate', order_inflow_rate)
                        logger.debug(f"Updated order_inflow_rate metric: {order_inflow_rate:.2f} orders/hr (15-min window)")
        except Exception as e:
            logger.error(f"Error calculating order_inflow_rate: {e}")
        
        # Return all updated metrics
        return self._registry.get_all()
    
    def get_formatted_metrics(self) -> Dict[str, Any]:
        """
        Get metrics formatted for UI display with proper units and categories.
        
        Returns:
            Dict: Formatted metrics data
        """
        metrics_values = self._registry.get_all()
        
        # Group by category
        result = {}
        for name, value in metrics_values.items():
            definition = METRICS_DEFINITIONS.get(name, {})
            category = definition.get('category', 'uncategorized')
            
            if category not in result:
                result[category] = {
                    'title': METRICS_DEFINITIONS.get(category, {}).get('name', category.capitalize()),
                    'metrics': {}
                }
            
            # Format the value based on type
            formatted_value = value
            unit = definition.get('unit', '')
            
            # Handle percentage values
            if unit == '%' and isinstance(value, (int, float)):
                formatted_value = f"{value:.1f}%"
            
            # Handle monetary values
            elif unit == '₹' and isinstance(value, (int, float)):
                formatted_value = f"₹{value:.2f}"
            
            # Handle time values (convert from seconds if needed)
            elif unit == 'min' and isinstance(value, (int, float)):
                formatted_value = f"{value:.1f} min"
            
            # Handle distance values
            elif unit == 'km' and isinstance(value, (int, float)):
                formatted_value = f"{value:.2f} km"
            
            result[category]['metrics'][name] = {
                'name': name,
                'description': definition.get('description', ''),
                'value': value,  # Raw value
                'formatted_value': formatted_value,  # Formatted for display
                'unit': unit
            }
        
        return result
    
    def export_for_frontend(self) -> Dict[str, Any]:
        """
        Export metrics formatted specifically for the frontend.
        
        Returns:
            Dict: Frontend-ready metrics
        """
        # Get all metrics values
        all_metrics = self._registry.get_all()
        
        # Import platform metrics module here to avoid circular imports
        from .platform_metrics import export_platform_metrics_for_frontend
        
        # Apply consistent formatting
        frontend_metrics = {
            # Basic metrics
            'totalOrders': all_metrics.get('total_orders', 0),
            'completedOrders': all_metrics.get('completed_orders', 0),
            'activeRiders': all_metrics.get('active_riders', 0),
            'availableRiders': all_metrics.get('available_riders', 0),
            'idleRiders': all_metrics.get('idle_riders', 0),
            'totalRidersCreated': all_metrics.get('total_riders_created', 0),
            
            # Properly formatted metrics with 1 decimal place
            'avgOrdersPerRider': round(all_metrics.get('orders_per_rider', 0.0), 1),
            
            # Distance metrics with 2 decimal places
            'avgFirstMile': round(all_metrics.get('avg_first_mile', 0.0), 2),
            'avgLastMile': round(all_metrics.get('avg_last_mile', 0.0), 2),
            'avgEmptyMile': round(all_metrics.get('avg_empty_mile', 0.0), 2),
            
            # Financial metrics with 2 decimal places
            'avgRiderEarnings': round(all_metrics.get('avg_rider_earnings', 0.0), 2),
            'totalPayments': round(all_metrics.get('total_earnings', 0.0), 2),
            
            # Time metrics - convert to MM:SS format
            'avgPickupWaitTime': self._format_time(all_metrics.get('pickup_wait_time', 0.0)),
            'avgDeliveryTime': self._format_time(all_metrics.get('avg_delivery_time', 0.0)),
            
            # Food and QC pickup times (new specialized metrics)
            'avgFoodPickupTime': self._format_time(all_metrics.get('food_pickup_time', 0.0)),
            'avgQCPickupTime': self._format_time(all_metrics.get('qc_pickup_time', 0.0)),
            
            # SLA metrics as percentages
            'pickupSlaPercentage': round(all_metrics.get('pickup_sla_percentage', 0.0), 1),
            'deliverySlaPercentage': round(all_metrics.get('delivery_sla_percentage', 0.0), 1),
            
            # Include simulation mode
            'simulationMode': delivery_state.simulation_mode,
        }
        
        # Add platform rider counts directly
        try:
            platform_metrics = export_platform_metrics_for_frontend()
            logger.debug(f"Platform metrics for frontend: {platform_metrics}")
            for platform in ['Zepto', 'Blinkit', 'Instamart', 'Zomato', 'Swiggy', 'Others']:
                frontend_metrics[platform] = platform_metrics.get(platform, 0)
        except Exception as e:
            logger.error(f"Error adding platform metrics to frontend data: {e}")
            # Fallback to zeros if platform metrics fails
            for platform in ['Zepto', 'Blinkit', 'Instamart', 'Zomato', 'Swiggy', 'Others']:
                frontend_metrics[platform] = 0
        
        return frontend_metrics
    
    def _format_time(self, seconds: float) -> str:
        """
        Format time in seconds to MM:SS format for frontend display.
        
        Args:
            seconds: Time value in seconds
            
        Returns:
            str: Formatted time string in MM:SS format
        """
        if seconds is None:
            return "0:00"
        
        # Convert to integer seconds
        total_seconds = int(seconds)
        
        # Calculate minutes and remaining seconds
        minutes = total_seconds // 60
        remaining_seconds = total_seconds % 60
        
        # Format as MM:SS
        return f"{minutes}:{remaining_seconds:02d}"
    
    def reset(self) -> None:
        """
        Reset all metrics to their default values.
        """
        self._registry.reset()
        logger.info("Metrics reset completed - using actual data only")

    def has(self, metric_name: str) -> bool:
        """
        Check if a metric exists and has a non-None value.
        
        Args:
            metric_name: Name of the metric to check
            
        Returns:
            bool: True if the metric exists and has a value, False otherwise
        """
        return get_metric(metric_name) is not None
        
    def calculate_derived(self) -> None:
        """Calculate derived metrics from basic metrics."""
        
        # Calculate rider utilization rate if we have the base metrics
        active_time = get_metric('active_time')
        total_time = get_metric('total_time')
        if active_time is not None and total_time is not None and total_time > 0:
            utilization = (active_time / total_time) * 100
            update_metric('rider_utilization_rate', utilization)
        
        # Calculate earnings per hour
        total_earnings = get_metric('total_earnings')
        if total_earnings is not None and total_time is not None and total_time > 0:
            # Convert seconds to hours and calculate
            hours = total_time / 3600
            if hours > 0:
                earnings_per_hour = total_earnings / hours
                update_metric('earnings_per_hour', earnings_per_hour)
        
        # Calculate empty miles per order
        total_empty_miles = get_metric('total_empty_miles')
        total_orders = get_metric('total_orders')
        if total_empty_miles is not None and total_orders is not None and total_orders > 0:
            empty_miles_per_order = total_empty_miles / total_orders
            update_metric('empty_miles_per_order', empty_miles_per_order)
        
        # Calculate empty miles percentage
        total_distance = get_metric('total_distance')
        if total_empty_miles is not None and total_distance is not None and total_distance > 0:
            # MODIFIED: Use the same calculation method as the frontend
            # Calculate empty miles percentage using aggregate values
            empty_miles_pct = (total_empty_miles / total_distance) * 100
            update_metric('empty_miles_percentage', empty_miles_pct)
            
            # Log the calculation for debugging
            logger.debug(f"Updated empty_miles_percentage using aggregate method: {empty_miles_pct:.2f}%")
            logger.debug(f"Calculation: ({total_empty_miles:.2f} / {total_distance:.2f}) * 100")
            
            # Calculate first mile percentage using the same aggregate approach
            total_first_mile = get_metric('total_first_mile')
            if total_first_mile is not None:
                first_mile_pct = (total_first_mile / total_distance) * 100
                update_metric('first_mile_percentage', first_mile_pct)
                logger.debug(f"Updated first_mile_percentage using aggregate method: {first_mile_pct:.2f}%")
            
            # Calculate last mile percentage using the same aggregate approach
            total_last_mile = get_metric('total_last_mile')
            if total_last_mile is not None:
                last_mile_pct = (total_last_mile / total_distance) * 100
                update_metric('last_mile_percentage', last_mile_pct)
                logger.debug(f"Updated last_mile_percentage using aggregate method: {last_mile_pct:.2f}%")
        
        # Calculate total distance per order
        completed_orders = get_metric('completed_orders')
        if total_distance is not None and completed_orders is not None and completed_orders > 0:
            total_distance_per_order = total_distance / completed_orders
            update_metric('total_distance_per_order', total_distance_per_order)
        
        # Calculate earnings per order
        if total_earnings is not None and completed_orders is not None and completed_orders > 0:
            earnings_per_order = total_earnings / completed_orders
            update_metric('earnings_per_order', earnings_per_order)
        
        # Calculate earnings per km
        if total_earnings is not None and total_distance is not None and total_distance > 0:
            earnings_per_km = total_earnings / total_distance
            update_metric('earnings_per_km', earnings_per_km)
        
        # Debug metrics to check for zero values in summary sheet
        zero_metrics = []
        important_metrics = ['total_orders', 'completed_orders', 'total_distance', 
                           'total_empty_miles', 'total_first_mile', 'total_last_mile',
                           'earnings_per_hour', 'total_earnings', 'rider_utilization_rate',
                           'empty_miles_percentage', 'first_mile_percentage', 'last_mile_percentage']
        
        for metric_name in important_metrics:
            value = get_metric(metric_name)
            if value is None or value == 0:
                zero_metrics.append(metric_name)
        
        if zero_metrics:
            logger.warning(f"Zero/null metrics found that may affect summary sheet: {zero_metrics}")
        
        # Calculate active orders - Number of orders in non-terminal states
        from ..delivery_state import delivery_state
        active_orders = 0
        try:
            with delivery_state._orders_lock:
                # Count orders that are not in terminal states (completed, cancelled, etc.)
                active_orders = sum(1 for order in delivery_state.orders.values()
                                   if order.get('status') not in ['completed', 'cancelled', 'failed', 'rejected'])
            # Update the active_orders metric
            update_metric('active_orders', active_orders)
            logger.debug(f"Updated active_orders metric: {active_orders}")
        except Exception as e:
            logger.error(f"Error calculating active_orders: {e}")
        
        # Calculate order inflow rate - orders per hour
        try:
            if delivery_state.env:
                # Get current simulation time
                sim_time = delivery_state.env.now
                
                if sim_time > 0:
                    # Calculate orders per hour using a 15-minute rolling window
                    # for more readable charts in shorter simulations
                    current_time = sim_time
                    # Define window size in seconds (15 minutes = 900 seconds)
                    window_size = 900
                    
                    # Count orders created in the last window_size seconds
                    with delivery_state._orders_lock:
                        recent_orders = [
                            t for t in delivery_state.order_creation_times 
                            if current_time - t <= window_size
                        ]
                        
                        # Calculate orders per hour based on this window
                        order_count = len(recent_orders)
                        # Convert to hourly rate (3600 seconds in an hour)
                        order_inflow_rate = order_count * (3600 / window_size)
                        
                        update_metric('order_inflow_rate', order_inflow_rate)
                        logger.debug(f"Updated order_inflow_rate metric: {order_inflow_rate:.2f} orders/hr (15-min window)")
        except Exception as e:
            logger.error(f"Error calculating order_inflow_rate: {e}")

    def calculate_avg_rider_idle_time(self):
        """Calculate average idle time across all riders"""
        with delivery_state._metrics_lock:
            idle_time = delivery_state.metrics.get('idle_time', 0.0)
            total_riders = delivery_state.metrics.get('total_riders_created', 0)
            
            if total_riders > 0:
                return idle_time / total_riders
            return 0.0

    def calculate_wait_time_between_orders(self):
        """Calculate average wait time between completed orders for active riders"""
        wait_times = []
        
        with delivery_state._riders_lock:
            for rider_id, rider in delivery_state.riders.items():
                if 'order_timestamps' in rider:
                    timestamps = rider['order_timestamps']
                    # Calculate gaps between consecutive timestamps
                    for i in range(1, len(timestamps)):
                        wait_time = timestamps[i] - timestamps[i-1]
                        if wait_time > 0 and wait_time < 3600:  # Filter out unreasonable values (>1hr)
                            wait_times.append(wait_time)
        
        if wait_times:
            return sum(wait_times) / len(wait_times)
        return 0.0

    def calculate_wait_until_reposition_or_assignment(self):
        """Calculate average wait time until a rider is assigned or repositioned"""
        wait_times = []
        
        with delivery_state._riders_lock:
            for rider_id, rider in delivery_state.riders.items():
                if 'status_history' in rider:
                    history = rider['status_history']
                    
                    for i in range(1, len(history)):
                        prev_status, prev_time = history[i-1]
                        curr_status, curr_time = history[i]
                        
                        if prev_status == 'available' and (curr_status in ['assigned', 'repositioning']):
                            wait_time = curr_time - prev_time
                            if wait_time > 0 and wait_time < 1800:  # Reasonable wait time (<30min)
                                wait_times.append(wait_time)
        
        if wait_times:
            return sum(wait_times) / len(wait_times)
        return 0.0

# Global instance
_manager = MetricsManager()

# Helper functions for easier access
def initialize_metrics() -> None:
    """Initialize the metrics system."""
    _manager.initialize()

def update_all_metrics() -> Dict[str, Any]:
    """Update all metrics and return current values."""
    return _manager.update_all()

def get_formatted_metrics() -> Dict[str, Any]:
    """Get metrics formatted by category with proper units."""
    return _manager.get_formatted_metrics()

def export_metrics_for_frontend() -> Dict[str, Any]:
    """Get metrics formatted for frontend consumption."""
    return _manager.export_for_frontend()

def reset_all_metrics() -> None:
    """Reset all metrics to default values."""
    _manager.reset() 