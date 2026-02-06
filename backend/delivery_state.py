# delivery_state.py

import simpy
import threading
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

@dataclass
class DeliveryState:
    """Data class to hold delivery state with thread-safe access."""
    orders: Dict = field(default_factory=dict)   # Dictionary to store all orders
    riders: Dict = field(default_factory=dict)   # Dictionary to store all riders
    routes: Dict = field(default_factory=dict)   # Dictionary to store all active routes
    is_running: bool = False
    is_paused: bool = False
    speed: float = 1.0
    env: Optional[simpy.Environment] = None
    metrics: Dict = field(default_factory=dict)  # Dictionary to store simulation metrics
    current_simulation_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    simulation_mode: str = 'network'
    
    # Order and rider counters
    total_orders: int = 0
    completed_orders: int = 0
    
    # Order creation timestamps for rolling window calculations
    order_creation_times: List[float] = field(default_factory=list)
    
    # Time reference points for precise time management
    simulation_start_reference: Optional[datetime] = None  # The absolute reference time for simulation start
    first_order_time: Optional[datetime] = None  # Timestamp of the first order
    last_order_time: Optional[datetime] = None   # Timestamp of the last order
    
    # Event signaling when new orders are added
    _order_added: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    
    # Metrics for each mode
    fleet_food_metrics: Dict = None  # Store fleet food mode metrics
    fleet_qc_metrics: Dict = None    # Store fleet QC mode metrics
    network_food_metrics: Dict = None # Store network food mode metrics
    network_qc_metrics: Dict = None   # Store network QC mode metrics
    
    # New fields for enhanced metrics tracking
    total_riders_created: int = 0  # Counter for total riders created during simulation
    historical_metrics: List[Dict] = field(default_factory=list)  # Store metrics over time for trend analysis
    metrics_snapshots: Dict = field(default_factory=dict)  # Snapshots for A/B comparison
    rider_state_history: Dict = field(default_factory=dict)  # Track rider state transitions
    
    # Granular locks for different parts of the state
    _lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)  # Global lock
    _orders_lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)  # Lock for orders
    _riders_lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)  # Lock for riders
    _metrics_lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)  # Lock for metrics
    _routes_lock: threading.RLock = field(default_factory=threading.RLock, init=False, repr=False)  # Lock for routes
    
    def get_rider(self, rider_id: str) -> Optional[Dict]:
        """Thread-safe access to a rider by ID."""
        with self._riders_lock:
            return self.riders.get(rider_id)
    
    def update_rider(self, rider_id: str, updates: Dict) -> None:
        """Thread-safe update to a rider's data."""
        with self._riders_lock:
            if rider_id in self.riders:
                self.riders[rider_id].update(updates)
    
    def get_order(self, order_id: str) -> Optional[Dict]:
        """Thread-safe access to an order by ID."""
        with self._orders_lock:
            return self.orders.get(order_id)
    
    def update_order(self, order_id: str, updates: Dict) -> None:
        """Thread-safe update to an order's data."""
        with self._orders_lock:
            if order_id in self.orders:
                self.orders[order_id].update(updates)
    
    def add_rider(self, rider_id: str, rider_data: Dict) -> None:
        """Thread-safe addition of a new rider."""
        with self._riders_lock:
            self.riders[rider_id] = rider_data
            self.total_riders_created += 1  # Increment the total riders counter
    
    def add_order(self, order_id: str, order_data: Dict) -> None:
        """
        Add a new order to the orders dictionary (thread-safe)
        """
        with self._orders_lock:
            # Note: We don't check for duplicates - caller is responsible
            self.orders[order_id] = order_data
            self.total_orders += 1
            
            # Track creation time for order inflow rate calculation
            if self.env:
                self.order_creation_times.append(self.env.now)
            
            # Log platform for debugging
            platform = order_data.get('platform', 'unknown')
            logger.debug(f"Added order {order_id} with platform: {platform}")
            
        # Signal any waiters in case they're waiting for new orders
        self._order_added.set()
    
    def remove_rider(self, rider_id: str) -> None:
        """Thread-safe removal of a rider."""
        with self._riders_lock:
            if rider_id in self.riders:
                del self.riders[rider_id]
    
    def update_metrics(self, metrics_updates: Dict) -> None:
        """Thread-safe update to metrics."""
        with self._metrics_lock:
            self.metrics.update(metrics_updates)
    
    def initialize_metrics(self) -> None:
        """Initialize all required metrics fields for network mode optimization tracking."""
        with self._metrics_lock:
            self.metrics = {
                # Basic counters
                'total_orders': 0,
                'completed_orders': 0,
                'active_riders': 0,
                'available_riders': 0,
                'idle_riders': 0,
                
                # Rider utilization metrics
                'rider_utilization_rate': 0.0,  # Percentage of time riders are utilized
                'avg_time_per_state': {
                    'available': 0.0,
                    'assigned': 0.0,
                    'enroute': 0.0,
                    'delivering': 0.0,
                    'repositioning': 0.0
                },
                
                # Time metrics for network mode
                'total_time': 0.0,      # Total time across all riders
                'active_time': 0.0,     # Time spent on active tasks
                'idle_time': 0.0,       # Time spent idle
                'moving_to_pickup_time': 0.0,  # Time spent moving to pickup
                'waiting_time': 0.0,    # Time spent waiting/assigned
                'delivering_time': 0.0, # Time spent delivering
                
                # Distance metrics
                'total_distance': 0.0,   # Total distance across all riders
                'total_first_mile': 0.0,  # Rider to pickup
                'total_last_mile': 0.0,   # Pickup to dropoff
                'total_empty_miles': 0.0,  # Repositioning and returning
                'avg_first_mile': 0.0,
                'avg_last_mile': 0.0,
                'avg_empty_mile': 0.0,
                'empty_miles_percentage': 0.0,
                'empty_miles_per_order': 0.0,
                'distance_to_nearest_rider': 0.0,  # Distance from order pickup to selected rider
                
                # SLA metrics
                'avg_pickup_time': 0.0,   # Time to pickup
                'avg_delivery_time': 0.0,  # Total delivery time
                'sla_compliance': 0.0,     # Percentage of orders delivered within SLA
                
                # Earnings metrics
                'total_earnings': 0.0,     # Total earnings across all riders
                'avg_rider_earnings': 0.0,
                'earnings_per_hour': 0.0,
                'earnings_per_km': 0.0,
                
                # Darkstore metrics
                'darkstore_coverage': 0.0,  # Percentage of area covered
                'avg_darkstore_queue': 0.0,  # Average queue length
                
                # Rider stats details
                'rider_stats': {},
                'platform_stats': {},
                
                # Mode info
                'simulation_mode': self.simulation_mode
            }
            
            # Initialize the time conversion cache for performance optimization
            self._time_conversion_cache = {}
    
    def take_metrics_snapshot(self, label: str) -> None:
        """Take a snapshot of current metrics for later comparison."""
        with self._metrics_lock:
            # Create a deep copy of current metrics
            import copy
            self.metrics_snapshots[label] = copy.deepcopy(self.metrics)
            
            # Add timestamp
            self.metrics_snapshots[label]['snapshot_time'] = datetime.now().isoformat()
    
    def reset_state(self) -> None:
        """Thread-safe reset of simulation state."""
        # For reset_state, we need to lock everything since we're modifying all components
        with self._lock:
            # Preserve network mode metrics if we have them
            preserved_network_metrics = None
            preserved_time_series = None
            
            if hasattr(self, 'network_mode_metrics'):
                preserved_network_metrics = self.network_mode_metrics
                
            if hasattr(self, 'metrics_time_series'):
                preserved_time_series = self.metrics_time_series
            
            # Reset main simulation state
            self.orders = {}
            self.riders = {}
            self.routes = {}
            self.is_running = False
            self.is_paused = False
            self.current_simulation_time = None
            self.end_time = None
            self.simulation_start_reference = None
            self.first_order_time = None
            self.last_order_time = None
            self.total_riders_created = 0
            self.total_orders = 0
            self.completed_orders = 0
            self.historical_metrics = []
            self.metrics_snapshots = {}
            self.rider_state_history = {}
            self.order_creation_times = []
            
            # Reset the event for order addition
            self._order_added.clear()
            
            # Reset the time conversion cache for performance optimization
            self._time_conversion_cache = {}
            
            self.initialize_metrics()
            
            # Restore network metrics if they existed
            if preserved_network_metrics is not None:
                self.network_mode_metrics = preserved_network_metrics
                
            if preserved_time_series is not None:
                self.metrics_time_series = preserved_time_series

# Global instance of DeliveryState
delivery_state = DeliveryState(
    metrics={
        'total_orders': 0,
        'completed_orders': 0,
        'active_riders': 0,
        'available_riders': 0,
        'rider_stats': {},
        'platform_stats': {},
        'simulation_mode': 'network'
    },
    speed=1.0,
    fleet_food_metrics=None,
    fleet_qc_metrics=None,
    network_food_metrics=None,
    network_qc_metrics=None,
    total_riders_created=0
)

# Initialize metrics with all required fields
delivery_state.initialize_metrics()