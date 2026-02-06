import logging
import h3
from collections import defaultdict
from datetime import datetime, timedelta
import json
import os
import numpy as np
from .delivery_state import delivery_state
from .osrm import calculate_distance, get_route
from .socket_manager import socketio
from .utils import get_simpy_now_formatted, simpy_now_to_datetime
import math
from pathlib import Path

logger = logging.getLogger(__name__)

# Configuration
IDLE_TIMEOUT = 180  # 3 minutes in seconds
H3_RESOLUTION = 8   # H3 resolution for hotspot tracking
MIN_ORDERS_FOR_HOTSPOT = 10  # Minimum orders to consider a hex as hotspot
FUTURE_WINDOW = 3600  # 1 hour window for future order prediction
MAX_HOTSPOT_DISTANCE = 2.0  # Maximum distance in km for hotspot repositioning
FULL_DATASET_PATH = os.path.join('data', '50k_orders.json')  # Path to full 50k dataset

class SpatiotemporalHotspotManager:
    def __init__(self):
        self.future_hotspots = defaultdict(int)  # hex -> future order count
        self.last_update = datetime.now()
        self.rider_idle_times = {}  # rider_id -> last active timestamp
        self.cached_hotspots = None  # Cache for active hotspots
        self.last_hotspot_calc = None  # Timestamp of last calculation
        self.cache_window = 10  # Cache window in seconds
        
        # Spatiotemporal prediction data structures
        self.hourly_hex_probabilities = {}  # hour -> hex -> probability
        self.weekday_hourly_hex_probabilities = {}  # weekday -> hour -> hex -> probability
        self.full_dataset_loaded = False
        self.total_orders_by_hour = defaultdict(int)  # hour -> count
        self.total_orders_by_weekday_hour = defaultdict(lambda: defaultdict(int))  # weekday -> hour -> count
        
        # ML prediction integration (optional)
        self.ml_predictor = None
        self.ml_enabled = False
        self.ml_weight = 0.6  # Weight for ML predictions (60%)
        self._init_ml_predictor()
        
        # ML fallback monitoring
        self.use_ml_predictions = self.ml_enabled  # Start with ML if available
        self.last_ml_prediction_hash = None  # Hash of last ML predictions to detect changes
        self.last_ml_prediction_time = None  # When ML predictions last changed
        self.ml_stale_threshold_minutes = 10  # Switch to heuristics if ML unchanged for 10 minutes
        self.ml_fallback_enabled = True  # Enable automatic fallback to heuristics
        
        # Simulation time tracking for cache invalidation
        self.last_simulation_time_for_cache = None
        self.last_hotspot_emission_time = None  # Track when hotspots were last emitted
        
        # Try to load and process the full dataset
        self.load_full_dataset()
    
    def _init_ml_predictor(self):
        """Initialize ML predictor if available."""
        try:
            from .ml_demand_predictor import get_ml_predictor
            self.ml_predictor = get_ml_predictor()
            if self.ml_predictor.is_available():
                self.ml_enabled = True
                logger.info("ML demand predictor initialized and enabled")
            else:
                logger.info("ML demand predictor not available (model not trained)")
        except Exception as e:
            logger.debug(f"ML predictor not available: {e}")
            self.ml_enabled = False
        
    def load_full_dataset(self):
        """Load and process the full 50k orders dataset for spatiotemporal prediction."""
        try:
            project_root = Path(__file__).parent.parent
            full_dataset_path = project_root / 'data' / '50k_orders.json'
            
            if not os.path.exists(full_dataset_path):
                full_dataset_path = project_root / 'data' / '50korderset_orders.json'
                if not os.path.exists(full_dataset_path):
                    logger.error(f"Full dataset file not found at {full_dataset_path}")
                    return False
            
            logger.info(f"Loading full 50k orders dataset from {full_dataset_path}")
            
            with open(full_dataset_path, 'r') as f:
                full_orders = json.load(f)
            
            logger.info(f"Loaded {len(full_orders)} orders from full dataset")
            
            # Process orders to build spatiotemporal probability distributions
            self._build_spatiotemporal_model(full_orders)
            self.full_dataset_loaded = True
            
            return True
            
        except Exception as e:
            logger.error(f"Error loading full orders dataset: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return False
    
    def _build_spatiotemporal_model(self, orders):
        """Build a spatiotemporal prediction model from the full order dataset.
        
        This creates probability distributions of orders by:
        1. Hour of day (0-23)
        2. Weekday (0-6) and hour of day
        
        For each time bucket, it calculates the probability of orders appearing
        in each H3 hexagon.
        """
        # Count orders by hour
        hourly_hex_counts = defaultdict(lambda: defaultdict(int))  # hour -> hex -> count
        weekday_hourly_hex_counts = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))  # weekday -> hour -> hex -> count
        
        try:
            for order in orders:
                try:
                    # Get timestamp and convert to datetime
                    timestamp = order.get('timestamp')
                    if not timestamp:
                        continue
                    
                    order_time = datetime.strptime(timestamp, '%Y-%m-%d %H:%M:%S')
                    hour = order_time.hour
                    weekday = order_time.weekday()  # 0-6 (Monday to Sunday)
                    
                    # Get pickup coordinates
                    pickup_lat = order.get('pickup_lat')
                    pickup_lng = order.get('pickup_lng')
                    
                    if not pickup_lat or not pickup_lng:
                        continue
                    
                    # Convert to H3 hex
                    hex_id = h3.latlng_to_cell(pickup_lat, pickup_lng, H3_RESOLUTION)
                    
                    # Increment counts
                    hourly_hex_counts[hour][hex_id] += 1
                    self.total_orders_by_hour[hour] += 1
                    
                    weekday_hourly_hex_counts[weekday][hour][hex_id] += 1
                    self.total_orders_by_weekday_hour[weekday][hour] += 1
                    
                except Exception as inner_e:
                    logger.error(f"Error processing order for spatiotemporal model: {inner_e}")
                    continue
            
            # Convert counts to probabilities
            for hour, hex_counts in hourly_hex_counts.items():
                total_for_hour = self.total_orders_by_hour[hour]
                if total_for_hour > 0:
                    self.hourly_hex_probabilities[hour] = {
                        hex_id: count / total_for_hour
                        for hex_id, count in hex_counts.items()
                    }
            
            for weekday, hours in weekday_hourly_hex_counts.items():
                if weekday not in self.weekday_hourly_hex_probabilities:
                    self.weekday_hourly_hex_probabilities[weekday] = {}
                    
                for hour, hex_counts in hours.items():
                    total_for_weekday_hour = self.total_orders_by_weekday_hour[weekday][hour]
                    if total_for_weekday_hour > 0:
                        self.weekday_hourly_hex_probabilities[weekday][hour] = {
                            hex_id: count / total_for_weekday_hour
                            for hex_id, count in hex_counts.items()
                        }
            
            logger.info(f"Built spatiotemporal model from {len(orders)} orders")
            logger.info(f"Model covers {len(self.hourly_hex_probabilities)} hours and {len(self.weekday_hourly_hex_probabilities)} weekdays")
            
        except Exception as e:
            logger.error(f"Error building spatiotemporal model: {e}")
            import traceback
            logger.error(traceback.format_exc())
    
    def track_order(self, order):
        """Track an order's pickup location for hotspot analysis."""
        try:
            # Get H3 hex for pickup location
            hex_id = h3.latlng_to_cell(
                order['pickup_lat'],
                order['pickup_lng'],
                H3_RESOLUTION
            )
            
            # Only track future orders
            order_time = datetime.strptime(order['timestamp'], '%Y-%m-%d %H:%M:%S')
            
            # Use SimPy time if available, otherwise fall back to current_simulation_time
            current_time = None
            if delivery_state.env:
                current_time = simpy_now_to_datetime(delivery_state.env.now)
            else:
                current_time = delivery_state.current_simulation_time
                
            if current_time is None:
                current_time = datetime.now()  # Ultimate fallback
            
            # If order is in the future window, track it
            if order_time > current_time:
                time_diff = (order_time - current_time).total_seconds()
                if time_diff <= FUTURE_WINDOW:
                    self.future_hotspots[hex_id] += 1
                    logger.info(f"Tracked future order in hex {hex_id} for time {order_time}")
            
            # Clean up old data periodically
            self._cleanup_old_data()
            
        except Exception as e:
            logger.error(f"Error tracking order for hotspot: {e}")

    def _cleanup_old_data(self):
        """Clean up hotspot data older than FUTURE_WINDOW."""
        # Use SimPy time if available
        current_time = None
        if delivery_state.env:
            current_time = simpy_now_to_datetime(delivery_state.env.now)
        else:
            current_time = datetime.now()
            
        if (current_time - self.last_update).total_seconds() > FUTURE_WINDOW:
            self.future_hotspots.clear()
            self.last_update = current_time

    def get_active_hotspots(self):
        """Get currently active hotspots based on future orders and spatiotemporal prediction."""
        # Use SimPy time if available
        current_time = None
        if delivery_state.env:
            current_time = simpy_now_to_datetime(delivery_state.env.now)
        else:
            current_time = datetime.now()
        
        # Invalidate cache if simulation time has changed (even by 1 minute for more responsive updates)
        should_invalidate_cache = False
        if self.last_simulation_time_for_cache is not None:
            time_diff_minutes = (current_time - self.last_simulation_time_for_cache).total_seconds() / 60
            if time_diff_minutes >= 1:  # Invalidate if 1+ minutes of simulation time passed
                should_invalidate_cache = True
                logger.info(f"Invalidating hotspot cache: {time_diff_minutes:.1f} minutes of simulation time passed (current: {current_time.strftime('%H:%M:%S')})")
        
        # Return cached results ONLY if simulation time hasn't changed
        # This ensures predictions update as simulation time progresses
        if (not should_invalidate_cache and
            self.cached_hotspots is not None and 
            self.last_hotspot_calc is not None and
            (current_time - self.last_hotspot_calc).total_seconds() < self.cache_window):
            logger.debug(f"Returning cached hotspots (time unchanged: {current_time.strftime('%H:%M:%S')})")
            return self.cached_hotspots
        
        # Update simulation time tracking
        self.last_simulation_time_for_cache = current_time

        # Get active hotspots from known future orders
        active_hotspots = {}
        for hex_id, count in self.future_hotspots.items():
            if count >= MIN_ORDERS_FOR_HOTSPOT:
                lat, lng = h3.cell_to_latlng(hex_id)
                active_hotspots[hex_id] = {
                    'count': count,
                    'lat': lat,
                    'lng': lng,
                    'source': 'known_future_orders',
                    'weight': count  # Base weight from known future orders
                }
        
        # Enhance with spatiotemporal predictions
        predicted_hotspots = self.predict_hotspots_for_time(current_time, lookahead_minutes=30)
        
        # Merge predictions with active hotspots
        for hex_id, data in predicted_hotspots.items():
            if hex_id in active_hotspots:
                # If already in active hotspots, increase weight by adding prediction
                active_hotspots[hex_id]['weight'] += data['weight'] * 0.8  # 80% weight for predictions
            else:
                # Otherwise add with reduced weight (predictions alone are less certain)
                if data['weight'] >= MIN_ORDERS_FOR_HOTSPOT * 0.8:  # Lower threshold for predictions
                    active_hotspots[hex_id] = {
                        'count': 0,  # No actual future orders
                        'lat': data['lat'],
                        'lng': data['lng'],
                        'source': 'prediction',
                        'weight': data['weight'] * 0.8  # 80% weight for predictions
                    }
        
        # Enhance with ML predictions if available
        ml_predictions = {}
        if self.ml_enabled and self.ml_predictor:
            try:
                # Get hex IDs from active hotspots and predicted hotspots
                all_hex_ids = list(set(list(active_hotspots.keys()) + list(predicted_hotspots.keys())))
                
                if all_hex_ids:
                    ml_predictions = self.ml_predictor.predict_demand_for_h3_cells(
                        hex_ids=all_hex_ids,
                        current_time=current_time
                    )
                    
                    # Merge ML predictions (60% ML, 40% existing)
                    for hex_id, ml_demand in ml_predictions.items():
                        ml_weight = ml_demand * self.ml_weight
                        existing_weight = (1.0 - self.ml_weight)
                        
                        if hex_id in active_hotspots:
                            # Combine: 60% ML + 40% existing
                            existing_w = active_hotspots[hex_id]['weight']
                            active_hotspots[hex_id]['weight'] = (
                                ml_weight + existing_w * existing_weight
                            )
                            active_hotspots[hex_id]['ml_prediction'] = ml_demand
                            active_hotspots[hex_id]['source'] = 'ml_enhanced'
                        elif ml_demand >= MIN_ORDERS_FOR_HOTSPOT * 0.7:
                            # Add new hotspot from ML prediction
                            lat, lng = h3.cell_to_latlng(hex_id)
                            active_hotspots[hex_id] = {
                                'count': 0,
                                'lat': lat,
                                'lng': lng,
                                'source': 'ml_prediction',
                                'weight': ml_weight,
                                'ml_prediction': ml_demand
                            }
            except Exception as e:
                logger.warning(f"Error getting ML predictions: {e}")
        
        # Log hotspot information
        ml_count = len(ml_predictions) if ml_predictions else 0
        logger.info(
            f"Found {len(active_hotspots)} active hotspots "
            f"({len(self.future_hotspots)} from known orders, "
            f"{len(predicted_hotspots)} from predictions, "
            f"{ml_count} from ML)"
        )
        
        # For compatibility with code expecting numeric values, convert the dict to a special dict
        # that returns weight when treated as a numeric value
        class WeightedHotspotDict(dict):
            def __init__(self, data):
                super().__init__(data)
                
            def __truediv__(self, other):
                if isinstance(other, (int, float)):
                    return self.get('weight', 0) / other
                return super().__truediv__(other)
                
            def __mul__(self, other):
                if isinstance(other, (int, float)):
                    return self.get('weight', 0) * other
                return super().__mul__(other)
                
            def __rmul__(self, other):
                if isinstance(other, (int, float)):
                    return other * self.get('weight', 0)
                return super().__rmul__(other)
                
            def __add__(self, other):
                if isinstance(other, (int, float)):
                    return self.get('weight', 0) + other
                return super().__add__(other)
                
            def __radd__(self, other):
                if isinstance(other, (int, float)):
                    return other + self.get('weight', 0)
                return super().__radd__(other)
                
            def __float__(self):
                return float(self.get('weight', 0))
                
            def __int__(self):
                return int(self.get('weight', 0))
                
        # Convert all values to WeightedHotspotDict
        for hex_id in active_hotspots:
            active_hotspots[hex_id] = WeightedHotspotDict(active_hotspots[hex_id])
        
        self.cached_hotspots = active_hotspots
        self.last_hotspot_calc = current_time
        return active_hotspots

    def update_rider_activity(self, rider_id):
        """Update last active timestamp for a rider."""
        # Only update if the rider isn't already moving to a hotspot
        rider = delivery_state.riders.get(rider_id)
        if rider and not rider.get('moving_to_hotspot'):
            # Use SimPy time if available
            if delivery_state.env:
                self.rider_idle_times[rider_id] = simpy_now_to_datetime(delivery_state.env.now)
            else:
                self.rider_idle_times[rider_id] = datetime.now()

    def check_idle_riders(self):
        """Check for idle riders and move them to hotspots if needed.
        
        This is a SimPy generator function that yields control back to the environment.
        """
        # Get current simulation time
        current_time = delivery_state.current_simulation_time
        if not current_time:
            # If simulation time is not set, yield and return
            yield delivery_state.env.timeout(0)
            return
            
        # Get active hotspots
        hotspots_dict = self.get_active_hotspots()
        if not hotspots_dict:
            # No hotspots, nothing to do
            yield delivery_state.env.timeout(0)
            return
        
        # Convert to list format for compatibility with existing code
        hotspots = []
        for hex_id, data in hotspots_dict.items():
            hotspots.append({
                'lat': data['lat'],
                'lng': data['lng'],
                'weight': data['weight']
            })
            
        # Check for idle riders
        idle_riders = []
        for rider_id, rider in delivery_state.riders.items():
            if rider['status'] == 'available':
                # Check if rider has been idle for too long
                last_active = self.rider_idle_times.get(rider_id)
                if last_active:
                    idle_time = (current_time - last_active).total_seconds()
                    if idle_time > IDLE_TIMEOUT:
                        idle_riders.append(rider_id)
                        
        # Process idle riders in batches to avoid blocking
        batch_size = 5
        for i in range(0, len(idle_riders), batch_size):
            batch = idle_riders[i:i+batch_size]
            for rider_id in batch:
                # Find nearest hotspot for this rider
                rider = delivery_state.riders.get(rider_id)
                if not rider:
                    continue
                    
                # Find best hotspot
                best_hotspot = None
                best_score = float('-inf')
                for hotspot in hotspots:
                    dist = calculate_distance(
                        rider['current_lat'],
                        rider['current_lon'],
                        hotspot['lat'],
                        hotspot['lng']
                    )
                    if dist <= MAX_HOTSPOT_DISTANCE:
                        # Score combines distance and weight (predicted order count)
                        distance_factor = 1.0 - (dist / MAX_HOTSPOT_DISTANCE)  # 1.0 (closest) to 0.0 (farthest)
                        score = hotspot['weight'] * (distance_factor ** 2)  # Square to emphasize proximity
                        
                        if score > best_score:
                            best_score = score
                            best_hotspot = hotspot
                
                # If found a suitable hotspot, move rider there
                if best_hotspot:
                    logger.info(f"Moving idle rider {rider_id} to hotspot at {best_hotspot['lat']}, {best_hotspot['lng']}")
                    # This would be implemented in a real system
                    # For now, just log it
                    
            # Yield control back to SimPy after each batch
            yield delivery_state.env.timeout(0.1)
            
        # Final yield to ensure we don't block
        yield delivery_state.env.timeout(0)

    def predict_hotspots_for_time(self, reference_time, lookahead_minutes=30):
        """Predict hotspots for a specific time based on the spatiotemporal model.
        
        Args:
            reference_time: Datetime to predict hotspots for
            lookahead_minutes: Minutes to look ahead from reference time
            
        Returns:
            Dictionary of hex_id -> predicted hotspot data
        """
        if not self.full_dataset_loaded:
            logger.warning("Full dataset not loaded, cannot make spatiotemporal predictions")
            return {}
        
        # Calculate target time
        target_time = reference_time + timedelta(minutes=lookahead_minutes)
        target_hour = target_time.hour
        target_weekday = target_time.weekday()
        target_minute = target_time.minute
        
        # Scale predictions based on time within hour (more demand at meal times)
        # This adds variation even within the same hour, making predictions change more frequently
        hour_progress = target_minute / 60.0  # 0.0 to 1.0
        time_multiplier = 1.0
        
        # Adjust multiplier based on time of day patterns
        if target_hour in [11, 12, 13]:  # Lunch time
            # Peak around 12:30
            time_multiplier = 1.0 + 0.3 * (1.0 - abs(hour_progress - 0.5) * 2)
        elif target_hour in [18, 19, 20]:  # Dinner time
            # Peak around 19:00
            if target_hour == 18:
                time_multiplier = 1.0 + 0.3 * (1.0 - abs(hour_progress - 1.0) * 2)
            elif target_hour == 19:
                time_multiplier = 1.3
            else:
                time_multiplier = 1.0 + 0.2 * (1.0 - hour_progress)
        elif target_hour in [7, 8, 9]:  # Breakfast time
            # Peak around 8:30
            time_multiplier = 1.0 + 0.2 * (1.0 - abs(hour_progress - 0.5) * 2)
        
        logger.debug(f"Predicting hotspots for time {target_time.strftime('%H:%M:%S')} (hour={target_hour}, weekday={target_weekday}, multiplier={time_multiplier:.2f})")
        
        # Get probability distributions
        hourly_probs = self.hourly_hex_probabilities.get(target_hour, {})
        weekday_hourly_probs = {}
        if target_weekday in self.weekday_hourly_hex_probabilities:
            weekday_hourly_probs = self.weekday_hourly_hex_probabilities[target_weekday].get(target_hour, {})
        
        # Combine predictions with weights
        HOURLY_WEIGHT = 0.4
        WEEKDAY_HOURLY_WEIGHT = 0.6
        
        predicted_hotspots = {}
        
        # First add weekday-hour specific predictions (more specific, higher weight)
        if weekday_hourly_probs:
            total_orders_for_weekday_hour = self.total_orders_by_weekday_hour[target_weekday][target_hour]
            expected_order_rate = total_orders_for_weekday_hour / 60  # Orders per minute in this hour historically
            expected_orders = expected_order_rate * lookahead_minutes  # Expected orders in lookahead window
            
            for hex_id, probability in weekday_hourly_probs.items():
                expected_hex_orders = expected_orders * probability * WEEKDAY_HOURLY_WEIGHT * time_multiplier
                if hex_id not in predicted_hotspots and expected_hex_orders >= MIN_ORDERS_FOR_HOTSPOT * 0.5:
                    lat, lng = h3.cell_to_latlng(hex_id)
                    predicted_hotspots[hex_id] = {
                        'lat': lat,
                        'lng': lng,
                        'probability': probability,
                        'weight': expected_hex_orders
                    }
                elif hex_id in predicted_hotspots:
                    predicted_hotspots[hex_id]['weight'] += expected_hex_orders
        
        # Then add hour-specific predictions (less specific, lower weight)
        if hourly_probs:
            total_orders_for_hour = self.total_orders_by_hour[target_hour]
            expected_order_rate = total_orders_for_hour / 60  # Orders per minute in this hour historically
            expected_orders = expected_order_rate * lookahead_minutes  # Expected orders in lookahead window
            
            for hex_id, probability in hourly_probs.items():
                expected_hex_orders = expected_orders * probability * HOURLY_WEIGHT * time_multiplier
                if hex_id not in predicted_hotspots and expected_hex_orders >= MIN_ORDERS_FOR_HOTSPOT * 0.5:
                    lat, lng = h3.cell_to_latlng(hex_id)
                    predicted_hotspots[hex_id] = {
                        'lat': lat,
                        'lng': lng,
                        'probability': probability,
                        'weight': expected_hex_orders
                    }
                elif hex_id in predicted_hotspots:
                    predicted_hotspots[hex_id]['weight'] += expected_hex_orders
        
        logger.info(f"Predicted {len(predicted_hotspots)} hotspots for {target_time} (in {lookahead_minutes} minutes)")
        return predicted_hotspots

    def predict_hotspots(self):
        """Compatibility method for strategic_repositioning function.
        
        Returns:
            Dictionary of hex_id -> predicted demand (weight)
        """
        # Get current time
        current_time = None
        if delivery_state.env:
            current_time = simpy_now_to_datetime(delivery_state.env.now)
        else:
            current_time = datetime.now()
        
        # Get spatiotemporal predictions
        predicted_hotspots = self.predict_hotspots_for_time(current_time, lookahead_minutes=30)
        
        # Convert to format expected by strategic_repositioning
        result = {}
        for hex_id, data in predicted_hotspots.items():
            result[hex_id] = data['weight']
            
        # Also include known future orders with high weight
        for hex_id, count in self.future_hotspots.items():
            if count >= MIN_ORDERS_FOR_HOTSPOT:
                if hex_id in result:
                    result[hex_id] += count * 1.2  # Known orders get 120% weight
                else:
                    result[hex_id] = count * 1.2
        
        return result

    def get_predicted_hotspots(self, look_ahead_minutes=30):
        """Compatibility method for osrm.py - get_predicted_hotspots.
        
        Args:
            look_ahead_minutes: Minutes to look ahead for predictions
            
        Returns:
            Dictionary of hex_id -> predicted order count (numeric value)
        """
        # Get current time 
        current_time = None
        if delivery_state.env:
            current_time = simpy_now_to_datetime(delivery_state.env.now)
        else:
            current_time = datetime.now()
            
        # Get spatiotemporal predictions
        predicted_hotspots = self.predict_hotspots_for_time(current_time, lookahead_minutes=look_ahead_minutes)
        
        # Convert to simple hex_id -> numeric value format for compatibility
        result = {}
        for hex_id, data in predicted_hotspots.items():
            result[hex_id] = data['weight']
            
        # Include known future orders
        for hex_id, count in self.future_hotspots.items():
            if count >= MIN_ORDERS_FOR_HOTSPOT:
                if hex_id in result:
                    result[hex_id] += count
                else:
                    result[hex_id] = count
        
        # Enhance with ML predictions if available and ML is being used
        if self.use_ml_predictions and self.ml_enabled and self.ml_predictor:
            try:
                all_hex_ids = list(result.keys())
                if all_hex_ids:
                    ml_predictions = self.ml_predictor.predict_demand_for_h3_cells(
                        hex_ids=all_hex_ids,
                        current_time=current_time
                    )
                    
                    # Monitor ML predictions for fallback
                    if self.ml_fallback_enabled:
                        self._monitor_ml_predictions(ml_predictions, current_time)
                    
                    # Combine ML predictions with existing (60% ML, 40% existing)
                    for hex_id, ml_demand in ml_predictions.items():
                        if hex_id in result:
                            result[hex_id] = (
                                ml_demand * self.ml_weight + 
                                result[hex_id] * (1.0 - self.ml_weight)
                            )
                        else:
                            result[hex_id] = ml_demand
            except Exception as e:
                logger.warning(f"Error enhancing with ML predictions: {e}")
                # If ML fails, switch to heuristics
                if self.ml_fallback_enabled:
                    logger.info("ML prediction failed, switching to heuristic predictions")
                    self.use_ml_predictions = False
                    
        return result
    
    def _monitor_ml_predictions(self, ml_predictions: dict, current_time: datetime):
        """Monitor ML predictions to detect if they're updating.
        
        If predictions haven't changed for a threshold time, switch to heuristics.
        
        Args:
            ml_predictions: Dictionary of ML predictions
            current_time: Current simulation time
        """
        import hashlib
        import json
        
        try:
            # Create a hash of the predictions to detect changes
            # Sort by hex_id for consistent hashing
            sorted_predictions = sorted(ml_predictions.items())
            predictions_str = json.dumps(sorted_predictions, sort_keys=True)
            prediction_hash = hashlib.md5(predictions_str.encode()).hexdigest()
            
            # Check if predictions have changed
            if self.last_ml_prediction_hash is None:
                # First time - initialize
                self.last_ml_prediction_hash = prediction_hash
                self.last_ml_prediction_time = current_time
                logger.info("ML predictions monitoring initialized")
            elif prediction_hash != self.last_ml_prediction_hash:
                # Predictions changed - reset timer
                self.last_ml_prediction_hash = prediction_hash
                self.last_ml_prediction_time = current_time
                logger.debug(f"ML predictions updated at {current_time.strftime('%H:%M:%S')}")
            else:
                # Predictions haven't changed - check if we should switch to heuristics
                if self.last_ml_prediction_time:
                    time_since_last_change = (current_time - self.last_ml_prediction_time).total_seconds() / 60
                    
                    if time_since_last_change >= self.ml_stale_threshold_minutes:
                        if self.use_ml_predictions:
                            logger.warning(
                                f"ML predictions haven't changed for {time_since_last_change:.1f} minutes. "
                                f"Switching to heuristic predictions."
                            )
                            self.use_ml_predictions = False
                    elif time_since_last_change >= self.ml_stale_threshold_minutes * 0.7:
                        # Warn when approaching threshold
                        logger.info(
                            f"ML predictions unchanged for {time_since_last_change:.1f} minutes. "
                            f"Will switch to heuristics if unchanged for {self.ml_stale_threshold_minutes} minutes."
                        )
        except Exception as e:
            logger.debug(f"Error monitoring ML predictions: {e}")
    
    def reset_to_ml_predictions(self):
        """Manually reset to use ML predictions (if available).
        
        This can be called to switch back to ML predictions after falling back to heuristics.
        """
        if self.ml_enabled and self.ml_predictor:
            self.use_ml_predictions = True
            self.last_ml_prediction_hash = None  # Reset monitoring
            self.last_ml_prediction_time = None
            logger.info("Reset to ML predictions")
        else:
            logger.warning("Cannot reset to ML predictions: ML not available")
    
    def get_ml_enhanced_hotspots(self, look_ahead_minutes=30):
        """Get ML-enhanced hotspot predictions for visualization.
        
        Args:
            look_ahead_minutes: Minutes to look ahead for predictions
            
        Returns:
            List of hotspot data dictionaries with ML predictions
        """
        # Force cache invalidation to ensure we get fresh predictions with current simulation time
        # This is important because predictions should change based on simulation time
        current_time = None
        if delivery_state.env:
            current_time = simpy_now_to_datetime(delivery_state.env.now)
        else:
            current_time = datetime.now()
        
        # ALWAYS invalidate cache for ML hotspots to ensure fresh predictions
        # This ensures predictions update with simulation time
        logger.info(f"Getting ML hotspots at simulation time: {current_time.strftime('%H:%M:%S')}")
        self.cached_hotspots = None
        self.last_hotspot_calc = None
        
        # Get active hotspots (already includes ML if enabled)
        # This will recalculate with current simulation time if cache was invalidated
        active_hotspots = self.get_active_hotspots()
        
        # If no active hotspots, try to get predictions anyway
        # Use ML if enabled and being used, otherwise use heuristics
        if not active_hotspots:
            # Get spatiotemporal predictions to have hex_ids
            current_time = None
            if delivery_state.env:
                current_time = simpy_now_to_datetime(delivery_state.env.now)
            else:
                current_time = datetime.now()
            
            predicted_hotspots = self.predict_hotspots_for_time(current_time, lookahead_minutes=look_ahead_minutes)
            
            # Get hex_ids from predictions
            hex_ids = list(predicted_hotspots.keys())
            
            if hex_ids and self.use_ml_predictions and self.ml_enabled and self.ml_predictor:
                # Try ML predictions first
                try:
                    ml_predictions = self.ml_predictor.predict_demand_for_h3_cells(
                        hex_ids=hex_ids,
                        current_time=current_time
                    )
                    
                    # Monitor ML predictions
                    if self.ml_fallback_enabled:
                        self._monitor_ml_predictions(ml_predictions, current_time)
                    
                    # Create hotspots from ML predictions
                    for hex_id, ml_demand in ml_predictions.items():
                        if ml_demand >= MIN_ORDERS_FOR_HOTSPOT * 0.5:  # Lower threshold for display
                            lat, lng = h3.cell_to_latlng(hex_id)
                            active_hotspots[hex_id] = {
                                'lat': lat,
                                'lng': lng,
                                'count': 0,
                                'weight': ml_demand,
                                'source': 'ml_prediction',
                                'ml_prediction': ml_demand
                            }
                except Exception as e:
                    logger.warning(f"Error getting ML predictions for empty hotspots: {e}")
                    # Switch to heuristics on error
                    if self.ml_fallback_enabled:
                        logger.info("ML prediction failed, using heuristic predictions")
                        self.use_ml_predictions = False
            
            # If ML not used or failed, use heuristic predictions
            if not active_hotspots and predicted_hotspots:
                logger.info(f"Using heuristic predictions ({len(predicted_hotspots)} hotspots)")
                for hex_id, data in predicted_hotspots.items():
                    active_hotspots[hex_id] = {
                        'lat': data['lat'],
                        'lng': data['lng'],
                        'count': 0,
                        'weight': data['weight'],
                        'source': 'heuristic_prediction',
                        'ml_prediction': None
                    }
        
        # Format for frontend
        formatted_hotspots = []
        for hex_id, data in active_hotspots.items():
            formatted_hotspots.append({
                'hex_id': hex_id,
                'lat': data['lat'],
                'lng': data['lng'],
                'predicted_orders': float(data['weight']),
                'source': data.get('source', 'unknown'),
                'ml_prediction': data.get('ml_prediction', None),
                'confidence': 0.8 if data.get('ml_prediction') else 0.6
            })
        
        # Get current simulation time for logging
        current_sim_time = None
        if delivery_state.env:
            current_sim_time = simpy_now_to_datetime(delivery_state.env.now)
        else:
            current_sim_time = datetime.now()
        
        # Log ML status and prediction details
        ml_status = "enabled" if self.ml_enabled else "disabled"
        ml_using = "using ML" if self.use_ml_predictions else "using heuristics"
        ml_predictions_count = sum(1 for h in formatted_hotspots if h.get('ml_prediction') is not None)
        logger.info(
            f"Returning {len(formatted_hotspots)} hotspots ({ml_using}, ML {ml_status}, "
            f"{ml_predictions_count} with ML predictions) at simulation time {current_sim_time.strftime('%H:%M:%S')}"
        )
        
        if formatted_hotspots:
            # Log sample predictions to verify they're changing
            sample = formatted_hotspots[0]
            source = sample.get('source', 'unknown')
            logger.info(
                f"Sample hotspot: hex={sample['hex_id'][:12]}..., orders={sample['predicted_orders']:.2f}, "
                f"ml_pred={sample.get('ml_prediction', 'N/A')}, source={source}"
            )
        
        return formatted_hotspots

    def get_nearest_hotspots(self, near_lat, near_lng, max_count=1, max_distance=5.0):
        """Get the nearest hotspots to a specific location.
        
        Args:
            near_lat: Latitude of the reference point
            near_lng: Longitude of the reference point
            max_count: Maximum number of hotspots to return
            max_distance: Maximum distance in km to consider
            
        Returns:
            List of nearest hotspots with their locations and scores
        """
        try:
            # Get active hotspots
            all_hotspots = self.get_active_hotspots()
            if not all_hotspots:
                logger.info(f"No active hotspots found to search near ({near_lat}, {near_lng})")
                return []
                
            # Calculate distance to each hotspot
            hotspots_with_distance = []
            for hex_id, data in all_hotspots.items():
                try:
                    # Extract data
                    lat = data['lat']
                    lng = data['lng']
                    weight = data['weight']
                    
                    # Calculate distance
                    distance = calculate_distance(near_lat, near_lng, lat, lng)
                    
                    # If within max distance, add to candidates
                    if distance <= max_distance:
                        hotspots_with_distance.append({
                            'hex_id': hex_id,
                            'lat': lat,
                            'lng': lng,
                            'score': weight,
                            'distance': distance
                        })
                except Exception as e:
                    logger.error(f"Error processing hotspot {hex_id}: {e}")
                    continue
                    
            # Sort by distance (closest first)
            hotspots_with_distance.sort(key=lambda x: x['distance'])
            
            # Return at most max_count hotspots
            result = hotspots_with_distance[:max_count]
            
            logger.info(f"Found {len(result)} hotspots near ({near_lat}, {near_lng}) within {max_distance}km")
            return result
        except Exception as e:
            logger.error(f"Error in get_nearest_hotspots: {e}")
            return []

# Global instance
hotspot_manager = SpatiotemporalHotspotManager() 