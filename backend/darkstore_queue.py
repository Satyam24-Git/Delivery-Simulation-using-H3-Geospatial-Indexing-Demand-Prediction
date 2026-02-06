import logging
from collections import defaultdict, deque
from datetime import datetime, timedelta
from math import ceil
from typing import Dict, List, Optional
from .delivery_state import delivery_state
from .socket_manager import socketio
from .utils import calculate_distance

logger = logging.getLogger(__name__)

class DarkstoreQueue:
    def __init__(self, store_id: str, platform: str, lat: float, lng: float):
        self.store_id = store_id
        self.platform = platform
        self.lat = lat  # Store darkstore location
        self.lng = lng
        self.rider_queue = deque()  # Queue of waiting riders
        self.rider_states = {}  # Track detailed rider states
        
        # Increased default queue lengths for all modes to better position riders
        self.min_queue_length = 2  # Min of 2 riders (increased from 1)
        
        # Adjust max queue length based on simulation mode
        if delivery_state.simulation_mode == "network":
            self.max_queue_length = 4  # Increased max queue length in network mode (from 2)
        else:
            self.max_queue_length = 3  # Slightly increased for fleet mode as well (from 2)
            
        self.hourly_demand = defaultdict(int)  # Hour -> average order count
        self.last_forecast_update = None
        self.update_interval = timedelta(minutes=5)  # Update forecast every 5 minutes
        self.service_radius = 0.5  # 500m radius for darkstore service area
        self.max_rider_distance = 0.1  # 100m max distance for riders to be eligible for queue
        self.avg_rider_arrival_time = timedelta(minutes=10)  # Default 10 min arrival time
        self.last_rider_times = []  # Track recent rider arrival times

    def update_rider_arrival_time(self, arrival_time_minutes: float):
        """Update the average rider arrival time based on recent data."""
        self.last_rider_times.append(arrival_time_minutes)
        # Keep only last 10 arrival times
        if len(self.last_rider_times) > 10:
            self.last_rider_times.pop(0)
        # Update average
        if self.last_rider_times:
            avg_minutes = sum(self.last_rider_times) / len(self.last_rider_times)
            self.avg_rider_arrival_time = timedelta(minutes=avg_minutes)
            logger.info(f"Updated avg rider arrival time to {avg_minutes} minutes for store {self.store_id}")

    def _is_rider_within_range(self, rider_lat: float, rider_lng: float) -> bool:
        """Check if rider is within acceptable distance of darkstore."""
        distance = calculate_distance(rider_lat, rider_lng, self.lat, self.lng)
        is_within_range = distance <= self.max_rider_distance
        logger.info(f"Checking if rider at ({rider_lat}, {rider_lng}) is within range of store {self.store_id} at ({self.lat}, {self.lng}): {is_within_range} (distance: {distance:.2f}km)")
        return is_within_range

    def add_rider(self, rider_id, rider_lat: float = None, rider_lng: float = None):
        """Add a rider to the queue with tracking information."""
        # Clean up old states if we have too many
        if len(self.rider_states) >= 100:
            self._cleanup_old_states()
            
        # Update forecast before adding rider
        self._update_forecast()
        
        current_time = delivery_state.current_simulation_time or datetime.now()
        
        # Check if rider is already in queue
        if rider_id in self.rider_queue:
            logger.warning(f"Rider {rider_id} is already in queue for store {self.store_id}")
            return False
            
        # Check if rider is already in an active state
        if rider_id in self.rider_states:
            state = self.rider_states[rider_id]
            if state['status'] in ['waiting', 'dispatched']:
                logger.warning(f"Rider {rider_id} is already active in store {self.store_id} with status {state['status']}")
                return False

        # Check rider location if provided
        if rider_lat is not None and rider_lng is not None:
            if not self._is_rider_within_range(rider_lat, rider_lng):
                logger.warning(f"Rider {rider_id} is too far from store {self.store_id}")
                return False
        
        if len(self.rider_queue) < self.max_queue_length:
            # Add to queue
            self.rider_queue.append(rider_id)
            
            # Track rider state
            self.rider_states[rider_id] = {
                'joined_at': current_time,
                'status': 'available',  # Changed from 'waiting' to 'available'
                'last_updated': current_time,
                'location': {'lat': rider_lat, 'lng': rider_lng} if rider_lat is not None else None,
                'dispatch_time': None,
                'arrival_time': None
            }
            
            # Emit queue update
            queue_data = {
                'store_id': self.store_id,
                'queue_length': len(self.rider_queue),
                'utilization': self.utilization,
                'active_riders': self.get_active_riders()
            }
            logger.info(f"Successfully added rider {rider_id} to queue for store {self.store_id}. Queue data: {queue_data}")
            socketio.emit('darkstore_queue_update', queue_data)
            return True
            
        logger.warning(f"Could not add rider {rider_id} to queue for store {self.store_id} - queue full (length: {len(self.rider_queue)}, max: {self.max_queue_length})")
        return False

    def get_next_rider(self) -> Optional[str]:
        """Get the next available rider from the queue."""
        while self.rider_queue:
            rider_id = self.rider_queue[0]  # Peek at next rider
            
            # Check if rider is still valid
            if rider_id in self.rider_states:
                rider_state = self.rider_states[rider_id]
                
                # Only dispatch if rider is still waiting
                if rider_state['status'] == 'waiting':
                    self.rider_queue.popleft()  # Remove from queue
                    
                    # Update rider state
                    current_time = delivery_state.current_simulation_time or datetime.now()
                    rider_state.update({
                        'status': 'dispatched',
                        'dispatch_time': current_time,
                        'last_updated': current_time
                    })
                    
                    # Emit queue update
                    queue_data = {
                        'store_id': self.store_id,
                        'queue_length': len(self.rider_queue),
                        'utilization': self.utilization,
                        'active_riders': self.get_active_riders()
                    }
                    logger.info(f"Queue update after dispatching rider {rider_id}: {queue_data}")
                    socketio.emit('darkstore_queue_update', queue_data)
                    return rider_id
                else:
                    # Rider no longer waiting, remove from queue
                    self.rider_queue.popleft()
                    logger.info(f"Removed non-waiting rider {rider_id} from queue")
            else:
                # Rider not found in states, remove from queue
                self.rider_queue.popleft()
                logger.info(f"Removed invalid rider {rider_id} from queue")
        
        return None

    def update_rider_location(self, rider_id: str, lat: float, lng: float):
        """Update a rider's location and check if they've arrived."""
        if rider_id in self.rider_states:
            current_time = delivery_state.current_simulation_time or datetime.now()
            rider_state = self.rider_states[rider_id]
            
            # Update location
            rider_state['location'] = {'lat': lat, 'lng': lng}
            rider_state['last_updated'] = current_time
            
            # Check if rider has arrived (within service radius)
            distance = calculate_distance(lat, lng, self.lat, self.lng)
            if distance <= self.service_radius and rider_state['status'] == 'dispatched':
                rider_state['status'] = 'arrived'
                rider_state['arrival_time'] = current_time
                
                # Calculate and update arrival time metrics
                if rider_state['dispatch_time']:
                    arrival_time = (current_time - rider_state['dispatch_time']).total_seconds() / 60
                    self.update_rider_arrival_time(arrival_time)
                
                logger.info(f"Rider {rider_id} has arrived at darkstore {self.store_id}")

    def remove_rider(self, rider_id: str):
        """Remove a rider from the queue and tracking."""
        if rider_id in self.rider_states:
            current_time = delivery_state.current_simulation_time or datetime.now()
            
            # Update rider state
            self.rider_states[rider_id]['status'] = 'left'
            self.rider_states[rider_id]['last_updated'] = current_time
            
            # Remove from queue if present
            try:
                self.rider_queue.remove(rider_id)
            except ValueError:
                pass  # Rider not in queue
            
            # Clean up old state after a delay
            if len(self.rider_states) > 100:  # Prevent unlimited growth
                self._cleanup_old_states()
            
            # Emit queue update
            queue_data = {
                'store_id': self.store_id,
                'queue_length': len(self.rider_queue),
                'utilization': self.utilization,
                'active_riders': self.get_active_riders()
            }
            logger.info(f"Queue update after removing rider {rider_id}: {queue_data}")
            socketio.emit('darkstore_queue_update', queue_data)

    def get_active_riders(self) -> List[Dict]:
        """Get list of active riders and their states."""
        active_riders = []
        for rider_id, state in self.rider_states.items():
            if state['status'] in ['waiting', 'dispatched', 'arrived']:
                active_riders.append({
                    'rider_id': rider_id,
                    'status': state['status'],
                    'joined_at': state['joined_at'].isoformat(),
                    'location': state['location']
                })
        return active_riders

    def _cleanup_old_states(self):
        """Clean up old rider states to prevent memory bloat."""
        current_time = delivery_state.current_simulation_time or datetime.now()
        cutoff_time = current_time - timedelta(hours=24)  # Keep 24 hours of history
        
        # Find old riders to remove
        old_riders = [
            rider_id for rider_id, state in self.rider_states.items()
            if (state['last_updated'] < cutoff_time and state['status'] == 'left') or
               (len(self.rider_states) > 100 and state['status'] == 'left')  # More aggressive cleanup when over limit
        ]
        
        # Remove old states
        for rider_id in old_riders:
            del self.rider_states[rider_id]
            
        if old_riders:
            logger.info(f"Cleaned up {len(old_riders)} old rider states from {self.store_id}")

    def _is_rider_near_darkstore(self, order):
        """Check if this order belongs to this darkstore."""
        # Check if order has required location data
        if 'pickup_lat' not in order or 'pickup_lng' not in order:
            logger.warning(f"Order missing location data: {order}")
            return False
            
        # Calculate distance between order pickup and darkstore
        distance = calculate_distance(
            float(order['pickup_lat']), 
            float(order['pickup_lng']),
            self.lat,
            self.lng
        )
        
        # Check if within service radius (100m)
        matches = distance <= self.service_radius
        logger.info(f"Checking if order pickup at ({order['pickup_lat']}, {order['pickup_lng']}) matches store '{self.store_id}' at ({self.lat}, {self.lng}): {matches}")
        return matches

    def _update_forecast(self):
        """Update demand forecast based on upcoming orders in the orderset."""
        now = datetime.now()
        # Scale the update interval based on simulation speed
        scaled_interval = self.update_interval.total_seconds() / delivery_state.speed
        if (self.last_forecast_update and 
            (now - self.last_forecast_update).total_seconds() < scaled_interval):
            return

        # Keep previous forecast for comparison
        previous_demand = dict(self.hourly_demand)
        
        # Clear previous forecast
        self.hourly_demand.clear()
        hour_counts = defaultdict(int)
        quarter_hour_counts = defaultdict(int)  # Track 15-minute interval demand
        logger.info(f"Updating forecast for store {self.store_id}")

        # Look at upcoming orders in the next 3 hours
        current_time = delivery_state.current_simulation_time
        if not current_time:
            return

        look_ahead_time = current_time + timedelta(hours=3)
        logger.info(f"Looking for orders between {current_time} and {look_ahead_time}")
        
        store_orders = []
        for order in delivery_state.orders.values():
            if not self._is_rider_near_darkstore(order):
                continue
                
            order_time = datetime.strptime(order['timestamp'], '%Y-%m-%d %H:%M:%S')
            if current_time <= order_time <= look_ahead_time:
                store_orders.append(order)
                hour = order_time.hour
                # Calculate 15-minute interval (0-3)
                quarter = order_time.minute // 15
                quarter_key = f"{hour}:{quarter}"
                quarter_hour_counts[quarter_key] += 1
                hour_counts[hour] += 1

        # Calculate demand and adjust queue length
        if store_orders:
            current_quarter = (current_time.hour, current_time.minute // 15)
            # Get max demand in next 15-minute window
            next_15min_demand = quarter_hour_counts.get(
                f"{current_quarter[0]}:{current_quarter[1]}", 0
            )
            
            # Calculate required riders based on demand and arrival time
            # Allow more riders for higher demand periods
            required_riders = max(
                self.min_queue_length,
                min(
                    10,  # Increased max from 2 to 10
                    ceil(
                        next_15min_demand * 1.2 * # Reduced buffer from 1.5 to 1.2 for more conservative sizing
                        (self.avg_rider_arrival_time.total_seconds() / 900)  # 900 seconds = 15 minutes
                    )
                )
            )
            
            # Gradually adjust queue length to avoid sudden changes
            if required_riders > self.max_queue_length:
                self.max_queue_length = min(required_riders, self.max_queue_length + 2)
            elif required_riders < self.max_queue_length:
                self.max_queue_length = max(required_riders, self.max_queue_length - 1)
            
            logger.info(f"Adjusted queue length for {self.store_id} to {self.max_queue_length} based on {len(store_orders)} orders and {next_15min_demand} 15-min demand")
            
            # Update hourly demand for broader tracking
            for hour, count in hour_counts.items():
                self.hourly_demand[hour] = count
        else:
            # If no orders, more aggressively reduce queue length to minimum
            if self.max_queue_length > self.min_queue_length:
                # Reduce by up to 3 riders at a time when there's no demand
                reduction = min(3, self.max_queue_length - self.min_queue_length)
                self.max_queue_length = max(self.min_queue_length, self.max_queue_length - reduction)
                logger.info(f"No demand - reducing queue length for {self.store_id} to {self.max_queue_length}")
            self.hourly_demand.clear()

        # After all forecast updates
        # Update the last forecast time
        self.last_forecast_update = now
        
        # Update the queue length based on the new forecast
        self._update_queue_length()
        
        # Log the updated forecast
        logger.info(f"Updated forecast for store {self.store_id}, queue length: {self.max_queue_length}")
        
        # Only emit update if forecast changed
        if self.hourly_demand != previous_demand or len(store_orders) > 0:
            forecast_data = {
                'store_id': self.store_id,
                'hourly_demand': dict(self.hourly_demand),
                'max_queue_length': self.max_queue_length,
                'current_demand': self.get_current_demand(),
                'avg_rider_arrival_time': self.avg_rider_arrival_time.total_seconds() / 60  # in minutes
            }
            logger.info(f"Emitting forecast update for {self.store_id}: {forecast_data}")
            socketio.emit('darkstore_forecast_update', forecast_data)

    def get_current_demand(self) -> float:
        """Get forecasted demand for current hour."""
        if not delivery_state.current_simulation_time:
            return 0
        current_hour = delivery_state.current_simulation_time.hour
        return self.hourly_demand.get(current_hour, 0)

    @property
    def queue_length(self) -> int:
        """Get current queue length."""
        return len(self.rider_queue)

    @property
    def utilization(self) -> float:
        """Get current queue utilization (0-1)."""
        return len(self.rider_queue) / self.max_queue_length if self.max_queue_length > 0 else 0

    def _update_queue_length(self):
        """Update max queue length based on demand forecast."""
        if not self.hourly_demand:
            return
            
        # Calculate demand in the next hour
        current_hour = delivery_state.current_simulation_time.hour if delivery_state.current_simulation_time else datetime.now().hour
        next_hour = (current_hour + 1) % 24
        
        # Calculate weighted demand for the coming hours
        demand_estimate = 0
        demand_estimate += self.hourly_demand.get(current_hour, 0) * 1.5  # Increased weight for current hour
        demand_estimate += self.hourly_demand.get(next_hour, 0) * 1.0
        demand_estimate += self.hourly_demand.get((next_hour + 1) % 24, 0) * 0.5
        
        # Make the formula more aggressive to maintain higher queue lengths
        if delivery_state.simulation_mode == "network":
            # In network mode, be more generous with queue sizing
            ideal_queue = max(self.min_queue_length, min(8, ceil(demand_estimate * 0.6)))
        else:
            # In fleet mode, be more conservative
            ideal_queue = max(self.min_queue_length, min(5, ceil(demand_estimate * 0.4)))
        
        # Don't reduce queue length too rapidly
        if ideal_queue < self.max_queue_length:
            # Gradually reduce - don't drop by more than 1 at a time
            self.max_queue_length = max(ideal_queue, self.max_queue_length - 1)
        else:
            # Rapidly increase if needed
            self.max_queue_length = ideal_queue
            
        logger.info(f"Updated queue length for {self.store_id} to {self.max_queue_length} based on demand estimate {demand_estimate:.1f}")

class DarkstoreQueueManager:
    def __init__(self):
        self.queues: Dict[str, DarkstoreQueue] = {}

    def get_or_create_queue(self, store_id: str, platform: str, lat: float, lng: float) -> DarkstoreQueue:
        """Get or create a queue for a darkstore."""
        if store_id not in self.queues:
            self.queues[store_id] = DarkstoreQueue(store_id, platform, lat, lng)
            logger.info(f"Created new queue for darkstore {store_id}")
        return self.queues[store_id]

    def get_queue(self, store_id: str) -> Optional[DarkstoreQueue]:
        """Get a queue for a darkstore if it exists."""
        return self.queues.get(store_id)

    def add_rider_to_queue(self, store_id: str, platform: str, lat: float, lng: float, rider_id: str, rider_lat: float = None, rider_lng: float = None) -> bool:
        """Add a rider to a darkstore's queue."""
        queue = self.get_or_create_queue(store_id, platform, lat, lng)
        success = queue.add_rider(rider_id, rider_lat, rider_lng)
        
        if success:
            queue_data = {
                'store_id': store_id,
                'queue_length': queue.queue_length,
                'utilization': queue.utilization
            }
            logger.info(f"Emitting queue update for {store_id}: {queue_data}")
            socketio.emit('darkstore_queue_update', queue_data)
        
        return success

    def get_next_rider(self, store_id: str) -> Optional[str]:
        """Get next rider from a darkstore's queue."""
        if store_id in self.queues:
            rider_id = self.queues[store_id].get_next_rider()
            if rider_id:
                queue = self.queues[store_id]
                queue_data = {
                    'store_id': store_id,
                    'queue_length': queue.queue_length,
                    'utilization': queue.utilization
                }
                logger.info(f"Emitting queue update for {store_id}: {queue_data}")
                socketio.emit('darkstore_queue_update', queue_data)
            return rider_id
        return None

    def get_queue_stats(self, store_id: str) -> dict:
        """Get comprehensive statistics for a darkstore's queue."""
        if store_id in self.queues:
            queue = self.queues[store_id]
            
            # Get rider stats from delivery state
            spawned_riders = 0
            available_riders = 0

            # In network mode, count riders in queue and nearby riders
            if delivery_state.simulation_mode == "network":
                # Count riders in queue
                spawned_riders = len(queue.rider_queue)
                # Count available riders near darkstore
                for rider in delivery_state.riders.values():
                    if rider['status'] == 'available':
                        dist = calculate_distance(
                            rider['current_lat'],
                            rider['current_lon'],
                            queue.lat,
                            queue.lng
                        )
                        if dist <= queue.service_radius:
                            available_riders += 1
            else:
                # In fleet mode, count locked riders
                for rider in delivery_state.riders.values():
                    if rider.get('locked_darkstore') == store_id:
                        spawned_riders += 1
                        if rider.get('status') == 'available':
                            available_riders += 1

            # Get current hour for demand
            current_hour = delivery_state.current_simulation_time.hour if delivery_state.current_simulation_time else datetime.now().hour
            
            # Get hourly demand for next 3 hours
            hourly_demand = {}
            for i in range(3):
                hour = (current_hour + i) % 24
                hourly_demand[hour] = queue.hourly_demand.get(hour, 0)

            stats = {
                'queue_length': queue.queue_length,
                'max_queue_length': queue.max_queue_length,
                'utilization': queue.utilization,
                'current_demand': queue.get_current_demand(),
                'spawned_riders': spawned_riders,
                'available_riders': available_riders,
                'hourly_demand': hourly_demand
            }
            logger.info(f"Getting comprehensive queue stats for {store_id}: {stats}")
            return stats
        logger.warning(f"No queue found for darkstore {store_id}")
        return None

# Global instance
queue_manager = DarkstoreQueueManager() 