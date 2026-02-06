"""ML Demand Predictor for H3 cell demand forecasting.

This module provides inference for the XGBoost + LSTM hybrid model
to predict high-demand H3 cells.
"""

import logging
import os
import pickle
import h3
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple
import json

logger = logging.getLogger(__name__)

# Try to import ML libraries (optional - model may not be trained yet)
try:
    import xgboost as xgb
    XGBOOST_AVAILABLE = True
except ImportError:
    XGBOOST_AVAILABLE = False
    logger.warning("XGBoost not available. ML predictions will be disabled.")

try:
    from tensorflow import keras
    TENSORFLOW_AVAILABLE = True
    PYTORCH_AVAILABLE = False
except ImportError:
    TENSORFLOW_AVAILABLE = False
    try:
        import torch
        PYTORCH_AVAILABLE = True
        logger.warning("TensorFlow not available. PyTorch available but not yet supported for LSTM.")
    except ImportError:
        PYTORCH_AVAILABLE = False
        logger.warning("Neither TensorFlow nor PyTorch available. LSTM predictions will be disabled.")

H3_RESOLUTION = 8  # Match existing system
CITY_CENTER_LAT = 18.5204
CITY_CENTER_LNG = 73.8567
PLATFORMS = ['zomato', 'swiggy', 'zepto', 'blinkit', 'instamart']


class MLDemandPredictor:
    """ML-based demand predictor using XGBoost + LSTM hybrid model."""
    
    def __init__(self, model_dir: Optional[str] = None):
        """Initialize ML demand predictor.
        
        Args:
            model_dir: Directory containing model files. If None, uses default.
        """
        self.model_dir = model_dir or self._get_default_model_dir()
        self.xgb_model = None
        self.lstm_model = None
        self.feature_scaler = None
        self.preprocessor_state = None
        self.model_loaded = False
        self.hex_to_index = {}
        self.index_to_hex = {}
        
    def _get_default_model_dir(self) -> Path:
        """Get default model directory path."""
        project_root = Path(__file__).parent.parent
        return project_root / 'models'
    
    def load_model(self) -> bool:
        """Load trained models from disk.
        
        Returns:
            True if models loaded successfully, False otherwise
        """
        if not XGBOOST_AVAILABLE:
            logger.warning("XGBoost not available. Cannot load ML model.")
            return False
        
        try:
            model_dir = Path(self.model_dir)
            if not model_dir.exists():
                logger.warning(f"Model directory does not exist: {model_dir}")
                return False
            
            # Load XGBoost model
            xgb_path = model_dir / 'demand_predictor_xgb.pkl'
            if xgb_path.exists():
                with open(xgb_path, 'rb') as f:
                    self.xgb_model = pickle.load(f)
                logger.info(f"Loaded XGBoost model from {xgb_path}")
            else:
                logger.warning(f"XGBoost model not found at {xgb_path}")
                return False
            
            # Load LSTM model (if available)
            if TENSORFLOW_AVAILABLE:
                lstm_path = model_dir / 'demand_predictor_lstm.h5'
                if lstm_path.exists():
                    try:
                        # Try loading with compile=False to avoid metric deserialization issues
                        self.lstm_model = keras.models.load_model(
                            str(lstm_path), 
                            compile=False
                        )
                        # Recompile with simple loss/metrics
                        self.lstm_model.compile(
                            optimizer='adam',
                            loss='mse',
                            metrics=['mae']
                        )
                        logger.info(f"Loaded LSTM model from {lstm_path}")
                    except Exception as e:
                        logger.warning(f"Could not load LSTM model: {e}. Continuing with XGBoost only.")
                        self.lstm_model = None
                else:
                    logger.warning(f"LSTM model not found at {lstm_path}")
            
            # Load feature scaler
            scaler_path = model_dir / 'feature_scaler.pkl'
            if scaler_path.exists():
                with open(scaler_path, 'rb') as f:
                    self.feature_scaler = pickle.load(f)
                logger.info(f"Loaded feature scaler from {scaler_path}")
            
            # Load preprocessor state
            preprocessor_path = model_dir / 'preprocessor_state.pkl'
            if preprocessor_path.exists():
                with open(preprocessor_path, 'rb') as f:
                    state = pickle.load(f)
                    self.hex_to_index = state.get('hex_to_index', {})
                    self.index_to_hex = state.get('index_to_hex', {})
                logger.info(f"Loaded preprocessor state from {preprocessor_path}")
            
            self.model_loaded = True
            logger.info("ML demand predictor models loaded successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error loading ML models: {e}")
            import traceback
            logger.error(traceback.format_exc())
            self.model_loaded = False
            return False
    
    def extract_temporal_features(self, order_time: datetime) -> Dict[str, float]:
        """Extract temporal features from timestamp."""
        return {
            'hour': float(order_time.hour),
            'day_of_week': float(order_time.weekday()),
            'day_of_month': float(order_time.day),
            'month': float(order_time.month),
            'is_weekend': 1.0 if order_time.weekday() >= 5 else 0.0,
            'minute': float(order_time.minute),
        }
    
    def extract_spatial_features(
        self, 
        lat: float, 
        lng: float, 
        hex_id: str
    ) -> Dict[str, float]:
        """Extract spatial features from location."""
        def haversine_distance(lat1, lon1, lat2, lon2):
            """Calculate distance between two points in km."""
            R = 6371
            dlat = np.radians(lat2 - lat1)
            dlon = np.radians(lon2 - lon1)
            a = (np.sin(dlat/2)**2 + 
                 np.cos(np.radians(lat1)) * np.cos(np.radians(lat2)) * 
                 np.sin(dlon/2)**2)
            c = 2 * np.arctan2(np.sqrt(a), np.sqrt(1-a))
            return R * c
        
        distance_to_center = haversine_distance(
            lat, lng, CITY_CENTER_LAT, CITY_CENTER_LNG
        )
        
        return {
            'lat': lat,
            'lng': lng,
            'distance_to_center': distance_to_center,
        }
    
    def extract_platform_features(self, platform: str) -> Dict[str, float]:
        """Extract platform one-hot encoded features."""
        platform_lower = platform.lower()
        features = {f'platform_{p}': 0.0 for p in PLATFORMS}
        
        if 'swiggy' in platform_lower and 'instamart' in platform_lower:
            features['platform_instamart'] = 1.0
        elif platform_lower in PLATFORMS:
            features[f'platform_{platform_lower}'] = 1.0
        
        return features
    
    def predict_demand_for_h3_cells(
        self,
        hex_ids: List[str],
        current_time: datetime,
        historical_counts: Optional[Dict[str, List[int]]] = None,
        platform: str = 'all'
    ) -> Dict[str, float]:
        """Predict demand for given H3 cells.
        
        Args:
            hex_ids: List of H3 hex identifiers to predict for
            current_time: Current time for prediction
            historical_counts: Optional dict mapping hex_id to list of 
                              historical order counts (for LSTM sequence)
            platform: Platform filter ('all' or specific platform)
            
        Returns:
            Dictionary mapping hex_id to predicted demand (order count)
        """
        if not self.model_loaded:
            logger.warning("Model not loaded. Returning empty predictions.")
            return {}
        
        if not hex_ids:
            return {}
        
        predictions = {}
        
        try:
            # Prepare features for each hex
            xgb_features_list = []
            lstm_sequences = []
            valid_hex_ids = []
            
            for idx, hex_id in enumerate(hex_ids):
                try:
                    # Get hex center coordinates
                    hex_lat, hex_lng = h3.cell_to_latlng(hex_id)
                    
                    # Extract features using simulation time
                    # This ensures predictions change based on hour of day, day of week, etc.
                    temporal_feat = self.extract_temporal_features(current_time)
                    spatial_feat = self.extract_spatial_features(
                        hex_lat, hex_lng, hex_id
                    )
                    
                    # Log temporal features for debugging (first hex only)
                    if idx == 0:
                        logger.info(f"ML prediction features for time {current_time.strftime('%H:%M:%S')}: hour={temporal_feat['hour']}, weekday={temporal_feat['day_of_week']}, is_weekend={temporal_feat['is_weekend']}")
                    platform_feat = self.extract_platform_features(platform)
                    
                    # Historical features (simplified - use zeros if not provided)
                    historical_feat = {
                        'order_count_3h': 0.0,
                        'order_count_6h': 0.0,
                        'order_count_12h': 0.0,
                    }
                    
                    if historical_counts and hex_id in historical_counts:
                        counts = historical_counts[hex_id]
                        if len(counts) >= 3:
                            historical_feat['order_count_3h'] = float(counts[-3] if len(counts) >= 3 else 0)
                        if len(counts) >= 6:
                            historical_feat['order_count_6h'] = float(counts[-6] if len(counts) >= 6 else 0)
                        if len(counts) >= 12:
                            historical_feat['order_count_12h'] = float(counts[-12] if len(counts) >= 12 else 0)
                    
                    # Combine features
                    xgb_feat = {
                        **temporal_feat,
                        **spatial_feat,
                        **platform_feat,
                        **historical_feat,
                    }
                    
                    xgb_features_list.append(list(xgb_feat.values()))
                    
                    # Prepare LSTM sequence (if available)
                    if self.lstm_model and historical_counts and hex_id in historical_counts:
                        sequence = historical_counts[hex_id][-6:]  # Last 6 time steps
                        if len(sequence) < 6:
                            # Pad with zeros
                            sequence = [0] * (6 - len(sequence)) + sequence
                        lstm_sequences.append(sequence)
                    else:
                        lstm_sequences.append([0] * 6)  # Default zero sequence
                    
                    valid_hex_ids.append(hex_id)
                    
                except Exception as e:
                    logger.debug(f"Error processing hex {hex_id}: {e}")
                    continue
            
            if not xgb_features_list:
                return {}
            
            # Convert to numpy arrays
            xgb_features = np.array(xgb_features_list, dtype=np.float32)
            
            # Scale features if scaler available
            if self.feature_scaler:
                xgb_features = self.feature_scaler.transform(xgb_features)
            
            # Get XGBoost predictions
            xgb_pred = self.xgb_model.predict(xgb_features)
            
            # Get LSTM predictions (if available)
            lstm_pred = None
            if self.lstm_model and lstm_sequences:
                lstm_seq_array = np.array(lstm_sequences, dtype=np.float32)
                lstm_seq_array = lstm_seq_array.reshape(
                    (lstm_seq_array.shape[0], lstm_seq_array.shape[1], 1)
                )
                lstm_pred = self.lstm_model.predict(lstm_seq_array, verbose=0)
                lstm_pred = lstm_pred.flatten()
            
            # Combine predictions (weighted ensemble)
            if lstm_pred is not None:
                # 60% XGBoost, 40% LSTM
                combined_pred = 0.6 * xgb_pred + 0.4 * lstm_pred
            else:
                combined_pred = xgb_pred
            
            # Ensure non-negative predictions
            combined_pred = np.maximum(combined_pred, 0.0)
            
            # Map predictions to hex_ids
            for idx, hex_id in enumerate(valid_hex_ids):
                predictions[hex_id] = float(combined_pred[idx])
            
            logger.debug(
                f"Predicted demand for {len(predictions)} H3 cells. "
                f"Mean prediction: {np.mean(combined_pred):.2f}"
            )
            
        except Exception as e:
            logger.error(f"Error during demand prediction: {e}")
            import traceback
            logger.error(traceback.format_exc())
        
        return predictions
    
    def predict_hotspots(
        self,
        current_time: datetime,
        min_demand_threshold: float = 5.0,
        top_k: Optional[int] = None,
        historical_counts: Optional[Dict[str, List[int]]] = None
    ) -> Dict[str, float]:
        """Predict high-demand hotspots.
        
        Args:
            current_time: Current time for prediction
            min_demand_threshold: Minimum predicted demand to include
            top_k: Return only top K hotspots (None for all above threshold)
            historical_counts: Optional historical order counts per hex
            
        Returns:
            Dictionary mapping hex_id to predicted demand
        """
        if not self.model_loaded:
            return {}
        
        # For now, we need to know which hexes to predict for
        # In practice, this would be all hexes in the city bounds
        # For now, return empty - this will be enhanced when integrated
        # with the hotspot manager that knows active hexes
        
        return {}
    
    def is_available(self) -> bool:
        """Check if ML predictor is available and loaded.
        
        Returns:
            True if model is loaded and ready, False otherwise
        """
        return self.model_loaded


# Global instance (lazy loading)
_ml_predictor_instance = None

def get_ml_predictor() -> MLDemandPredictor:
    """Get or create global ML predictor instance.
    
    Returns:
        MLDemandPredictor instance
    """
    global _ml_predictor_instance
    if _ml_predictor_instance is None:
        _ml_predictor_instance = MLDemandPredictor()
        # Try to load model (will fail gracefully if not available)
        _ml_predictor_instance.load_model()
    return _ml_predictor_instance

