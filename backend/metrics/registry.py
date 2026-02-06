"""
Metrics Registry - The central registry for all metrics in the system

This module provides a centralized way to register, access, and update metrics
ensuring there is a single source of truth for all metrics in the system.
"""

import logging
import threading
from typing import Dict, Any, Optional, Callable, List, Tuple, Union
from datetime import datetime

logger = logging.getLogger(__name__)

class MetricsRegistry:
    """
    A singleton registry that stores all metric definitions, current values,
    and metadata about each metric.
    """
    
    _instance = None
    _lock = threading.RLock()
    
    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super(MetricsRegistry, cls).__new__(cls)
                cls._instance._metrics = {}  # All registered metrics
                cls._instance._calculators = {}  # Functions that calculate metrics
                cls._instance._dependencies = {}  # Metric dependencies
                cls._instance._categories = {}  # Metric categories
                cls._instance._initialized = False
            return cls._instance
    
    def register(self, name: str, category: str, description: str, unit: str = "",
                calculator: Optional[Callable] = None, default_value: Any = 0, 
                dependencies: List[str] = None, history_limit: int = 100) -> None:
        """
        Register a new metric with the registry.
        
        Args:
            name: The unique identifier for the metric
            category: The category this metric belongs to
            description: A human-readable description of the metric
            unit: The unit of measurement (e.g., "km", "%", "min")
            calculator: Optional function to calculate this metric
            default_value: The default value for this metric
            dependencies: List of metrics this one depends on
            history_limit: How many historical values to keep
        """
        with self._lock:
            if name in self._metrics:
                logger.warning(f"Metric '{name}' already registered. Overwriting definition.")
            
            self._metrics[name] = {
                "name": name,
                "category": category,
                "description": description,
                "unit": unit,
                "value": default_value,
                "history": [],
                "history_limit": history_limit,
                "last_updated": None,
                "default_value": default_value
            }
            
            if calculator:
                self._calculators[name] = calculator
            
            if dependencies:
                self._dependencies[name] = dependencies
            
            # Ensure category exists in categories dict
            if category not in self._categories:
                self._categories[category] = []
            
            if name not in self._categories[category]:
                self._categories[category].append(name)
    
    def update(self, name: str, value: Any, timestamp: Optional[datetime] = None) -> bool:
        """
        Update the value of a metric and record this in its history.
        
        Args:
            name: The name of the metric to update
            value: The new value
            timestamp: Optional timestamp for this update
        
        Returns:
            bool: True if update was successful, False otherwise
        """
        with self._lock:
            if name not in self._metrics:
                logger.warning(f"Cannot update unregistered metric '{name}'")
                return False
            
            if timestamp is None:
                timestamp = datetime.now()
            
            # Store current value in history before updating
            metric = self._metrics[name]
            history_entry = {"value": metric["value"], "timestamp": metric["last_updated"]}
            
            if metric["last_updated"] is not None:  # Don't store None timestamps
                metric["history"].append(history_entry)
                
                # Limit history size
                if len(metric["history"]) > metric["history_limit"]:
                    metric["history"] = metric["history"][-metric["history_limit"]:]
            
            # Update value and timestamp
            metric["value"] = value
            metric["last_updated"] = timestamp
            
            return True
    
    def get(self, name: str) -> Any:
        """
        Get the current value of a metric.
        
        Args:
            name: The name of the metric
            
        Returns:
            Any: The current value of the metric or None if not found
        """
        with self._lock:
            if name not in self._metrics:
                logger.warning(f"Cannot get unregistered metric '{name}'")
                return None
            
            return self._metrics[name]["value"]
    
    def get_all(self) -> Dict[str, Any]:
        """
        Get all current metric values as a flat dictionary.
        
        Returns:
            Dict: Dictionary of metric_name: current_value pairs
        """
        with self._lock:
            return {name: metric["value"] for name, metric in self._metrics.items()}
    
    def get_by_category(self, category: str) -> Dict[str, Any]:
        """
        Get all metric values for a specific category.
        
        Args:
            category: The category to filter by
            
        Returns:
            Dict: Dictionary of metric_name: current_value pairs for the category
        """
        with self._lock:
            if category not in self._categories:
                logger.warning(f"Category '{category}' not found")
                return {}
            
            return {name: self._metrics[name]["value"] 
                   for name in self._categories[category] 
                   if name in self._metrics}
    
    def get_metadata(self, name: str) -> Dict[str, Any]:
        """
        Get the full metadata for a specific metric.
        
        Args:
            name: The name of the metric
            
        Returns:
            Dict: All metadata for the metric or empty dict if not found
        """
        with self._lock:
            if name not in self._metrics:
                logger.warning(f"Cannot get metadata for unregistered metric '{name}'")
                return {}
            
            # Return a copy to prevent external modification
            return self._metrics[name].copy()
    
    def get_history(self, name: str, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        Get the historical values for a metric.
        
        Args:
            name: The name of the metric
            limit: Optional limit on number of historical entries to return
            
        Returns:
            List: List of historical values with timestamps
        """
        with self._lock:
            if name not in self._metrics:
                logger.warning(f"Cannot get history for unregistered metric '{name}'")
                return []
            
            history = self._metrics[name]["history"]
            
            if limit is not None and limit > 0:
                return history[-limit:]
            return history
    
    def calculate(self, name: str) -> Tuple[bool, Any]:
        """
        Calculate the value of a metric using its registered calculator function.
        
        Args:
            name: The name of the metric to calculate
            
        Returns:
            Tuple[bool, Any]: (success, value) pair
        """
        if name not in self._calculators:
            logger.warning(f"No calculator registered for metric '{name}'")
            return False, None
        
        try:
            # Get dependencies if any
            deps = {}
            if name in self._dependencies:
                for dep_name in self._dependencies[name]:
                    deps[dep_name] = self.get(dep_name)
            
            # Call the calculator function with dependencies
            value = self._calculators[name](**deps)
            
            # Update the metric with the calculated value
            self.update(name, value)
            
            return True, value
        except Exception as e:
            logger.error(f"Error calculating metric '{name}': {str(e)}")
            return False, None
    
    def calculate_all(self) -> Dict[str, Any]:
        """
        Calculate all metrics that have registered calculator functions.
        
        Returns:
            Dict: Dictionary of updated metric values
        """
        results = {}
        
        # Sort metrics by dependencies to calculate in proper order
        calculation_order = self._get_calculation_order()
        
        for name in calculation_order:
            if name in self._calculators:
                success, value = self.calculate(name)
                if success:
                    results[name] = value
        
        # Call the MetricsManager's calculate_derived to add additional calculated metrics
        # Import here to avoid circular imports
        from .core import _manager
        if hasattr(_manager, 'calculate_derived'):
            _manager.calculate_derived()
        
        return results
    
    def _get_calculation_order(self) -> List[str]:
        """
        Determine the order to calculate metrics based on their dependencies.
        
        Returns:
            List[str]: Metrics in order of calculation
        """
        # Implementation of topological sort
        visited = set()
        temp_visited = set()
        order = []
        
        def visit(metric):
            if metric in temp_visited:
                logger.error(f"Circular dependency detected involving metric '{metric}'")
                return
            
            if metric not in visited:
                temp_visited.add(metric)
                
                # Process dependencies first
                if metric in self._dependencies:
                    for dep in self._dependencies[metric]:
                        visit(dep)
                
                temp_visited.remove(metric)
                visited.add(metric)
                order.append(metric)
        
        # Visit all metrics
        for metric in self._metrics:
            if metric not in visited:
                visit(metric)
        
        return order
    
    def reset(self, name: Optional[str] = None) -> None:
        """
        Reset a metric (or all metrics) to its default value.
        
        Args:
            name: Optional name of specific metric to reset, or None for all
        """
        with self._lock:
            if name:
                if name in self._metrics:
                    self._metrics[name]["value"] = self._metrics[name]["default_value"]
                    self._metrics[name]["history"] = []
                    self._metrics[name]["last_updated"] = None
            else:
                # Reset all metrics
                for metric_name in self._metrics:
                    self._metrics[metric_name]["value"] = self._metrics[metric_name]["default_value"]
                    self._metrics[metric_name]["history"] = []
                    self._metrics[metric_name]["last_updated"] = None
    
    def export_all(self) -> Dict[str, Any]:
        """
        Export all metrics data including metadata, current values, and history.
        
        Returns:
            Dict: Complete metrics data
        """
        with self._lock:
            return {
                "metrics": self._metrics,
                "categories": self._categories,
                "export_time": datetime.now().isoformat()
            }
    
    def import_from(self, data: Dict[str, Any]) -> bool:
        """
        Import metrics data from an exported format.
        
        Args:
            data: The exported metrics data
            
        Returns:
            bool: True if import successful, False otherwise
        """
        try:
            with self._lock:
                if "metrics" in data:
                    self._metrics = data["metrics"]
                
                if "categories" in data:
                    self._categories = data["categories"]
                
                return True
        except Exception as e:
            logger.error(f"Error importing metrics data: {str(e)}")
            return False

# Global instance of the registry
_registry = MetricsRegistry()

# Helper functions to simplify access to the registry
def register_metric(name: str, category: str, description: str, unit: str = "",
                  calculator: Optional[Callable] = None, default_value: Any = 0,
                  dependencies: List[str] = None, history_limit: int = 100) -> None:
    """Register a new metric with the global registry."""
    _registry.register(name, category, description, unit, calculator, 
                     default_value, dependencies, history_limit)

def get_metric(name: str) -> Any:
    """Get a metric value from the global registry."""
    return _registry.get(name)

def get_all_metrics() -> Dict[str, Any]:
    """Get all metric values from the global registry."""
    return _registry.get_all()

def update_metric(name: str, value: Any, timestamp: Optional[datetime] = None) -> bool:
    """Update a metric value in the global registry."""
    return _registry.update(name, value, timestamp)

def calculate_metric(name: str) -> Tuple[bool, Any]:
    """Calculate a metric using its registered calculator."""
    return _registry.calculate(name)

def calculate_all_metrics() -> Dict[str, Any]:
    """Calculate all metrics that have registered calculators."""
    return _registry.calculate_all()

def get_metrics_by_category(category: str) -> Dict[str, Any]:
    """Get all metrics in a specific category."""
    return _registry.get_by_category(category)

def reset_metrics(name: Optional[str] = None) -> None:
    """Reset metrics to default values."""
    _registry.reset(name)

def export_metrics() -> Dict[str, Any]:
    """Export complete metrics data."""
    return _registry.export_all() 