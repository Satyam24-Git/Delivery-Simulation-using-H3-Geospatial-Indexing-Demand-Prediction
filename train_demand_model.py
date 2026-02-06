"""Training script for XGBoost + LSTM hybrid demand prediction model.

This script trains a hybrid model to predict order demand in H3 cells.
Run this script offline to train the model before using it in the simulation.

Usage:
    python train_demand_model.py [--orders-file data/50k_orders.json] [--output-dir models/]
"""

import argparse
import logging
import sys
from pathlib import Path
import numpy as np
import pickle
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent))

from backend.ml_data_preprocessor import MLDataPreprocessor

# Try to import ML libraries
try:
    import xgboost as xgb
    XGBOOST_AVAILABLE = True
except ImportError:
    print("ERROR: XGBoost not installed. Install with: pip install xgboost")
    sys.exit(1)

try:
    from tensorflow import keras
    from tensorflow.keras.models import Sequential
    from tensorflow.keras.layers import LSTM, Dense, Dropout
    TENSORFLOW_AVAILABLE = True
except ImportError:
    print("WARNING: TensorFlow not available. LSTM model will not be trained.")
    print("Install with: pip install tensorflow")
    TENSORFLOW_AVAILABLE = False

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def build_lstm_model(sequence_length: int = 6) -> keras.Model:
    """Build LSTM model for sequence prediction.
    
    Args:
        sequence_length: Length of input sequences
        
    Returns:
        Compiled Keras LSTM model
    """
    model = Sequential([
        LSTM(64, activation='relu', return_sequences=True, 
             input_shape=(sequence_length, 1)),
        Dropout(0.2),
        LSTM(32, activation='relu', return_sequences=False),
        Dropout(0.2),
        Dense(16, activation='relu'),
        Dense(1, activation='linear')  # Linear for regression
    ])
    
    model.compile(
        optimizer='adam',
        loss='mse',
        metrics=['mae']
    )
    
    return model


def train_xgboost_model(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray
) -> xgb.XGBRegressor:
    """Train XGBoost model.
    
    Args:
        X_train: Training features
        y_train: Training targets
        X_val: Validation features
        y_val: Validation targets
        
    Returns:
        Trained XGBoost model
    """
    logger.info("Training XGBoost model...")
    
    model = xgb.XGBRegressor(
        n_estimators=200,
        max_depth=6,
        learning_rate=0.1,
        subsample=0.8,
        colsample_bytree=0.8,
        random_state=42,
        n_jobs=-1,
        objective='reg:squarederror',
        early_stopping_rounds=20
    )
    
    model.fit(
        X_train, y_train,
        eval_set=[(X_val, y_val)],
        verbose=True
    )
    
    # Evaluate
    train_pred = model.predict(X_train)
    val_pred = model.predict(X_val)
    
    train_mae = mean_absolute_error(y_train, train_pred)
    val_mae = mean_absolute_error(y_val, val_pred)
    train_r2 = r2_score(y_train, train_pred)
    val_r2 = r2_score(y_val, val_pred)
    
    logger.info(f"XGBoost Training MAE: {train_mae:.4f}, R²: {train_r2:.4f}")
    logger.info(f"XGBoost Validation MAE: {val_mae:.4f}, R²: {val_r2:.4f}")
    
    return model


def train_lstm_model(
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    epochs: int = 50,
    batch_size: int = 32
) -> keras.Model:
    """Train LSTM model.
    
    Args:
        X_train: Training sequences (samples, timesteps, features)
        y_train: Training targets
        X_val: Validation sequences
        y_val: Validation targets
        epochs: Number of training epochs
        batch_size: Batch size
        
    Returns:
        Trained LSTM model
    """
    if not TENSORFLOW_AVAILABLE:
        raise ImportError("TensorFlow not available for LSTM training")
    
    logger.info("Training LSTM model...")
    
    model = build_lstm_model(sequence_length=X_train.shape[1])
    
    # Train with early stopping
    early_stopping = keras.callbacks.EarlyStopping(
        monitor='val_loss',
        patience=10,
        restore_best_weights=True
    )
    
    history = model.fit(
        X_train, y_train,
        validation_data=(X_val, y_val),
        epochs=epochs,
        batch_size=batch_size,
        callbacks=[early_stopping],
        verbose=1
    )
    
    # Evaluate
    train_pred = model.predict(X_train, verbose=0)
    val_pred = model.predict(X_val, verbose=0)
    
    train_mae = mean_absolute_error(y_train, train_pred)
    val_mae = mean_absolute_error(y_val, val_pred)
    train_r2 = r2_score(y_train, train_pred)
    val_r2 = r2_score(y_val, val_pred)
    
    logger.info(f"LSTM Training MAE: {train_mae:.4f}, R²: {train_r2:.4f}")
    logger.info(f"LSTM Validation MAE: {val_mae:.4f}, R²: {val_r2:.4f}")
    
    return model


def main():
    """Main training function."""
    parser = argparse.ArgumentParser(
        description='Train XGBoost + LSTM hybrid demand prediction model'
    )
    parser.add_argument(
        '--orders-file',
        type=str,
        default='data/50k_orders.json',
        help='Path to orders JSON file for training'
    )
    parser.add_argument(
        '--output-dir',
        type=str,
        default='models',
        help='Directory to save trained models'
    )
    parser.add_argument(
        '--test-size',
        type=float,
        default=0.2,
        help='Fraction of data to use for validation'
    )
    parser.add_argument(
        '--epochs',
        type=int,
        default=50,
        help='Number of epochs for LSTM training'
    )
    parser.add_argument(
        '--sequence-length',
        type=int,
        default=6,
        help='Sequence length for LSTM (hours)'
    )
    
    args = parser.parse_args()
    
    # Create output directory
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    logger.info(f"Output directory: {output_dir}")
    
    # Load and preprocess data
    orders_file = Path(args.orders_file)
    if not orders_file.exists():
        logger.error(f"Orders file not found: {orders_file}")
        sys.exit(1)
    
    logger.info(f"Loading orders from {orders_file}")
    preprocessor = MLDataPreprocessor()
    orders = preprocessor.load_orders(str(orders_file))
    
    if not orders:
        logger.error("No orders loaded. Exiting.")
        sys.exit(1)
    
    logger.info(f"Creating training data from {len(orders)} orders...")
    lstm_sequences, xgb_features, targets, hex_ids = preprocessor.create_training_data(
        orders,
        sequence_length=args.sequence_length,
        prediction_window_minutes=30
    )
    
    if len(lstm_sequences) == 0:
        logger.error("No training data created. Exiting.")
        sys.exit(1)
    
    logger.info(f"Created {len(lstm_sequences)} training samples")
    logger.info(f"Target statistics: min={targets.min():.2f}, max={targets.max():.2f}, "
                f"mean={targets.mean():.2f}, std={targets.std():.2f}")
    
    # Split data
    logger.info("Splitting data into train/validation sets...")
    indices = np.arange(len(lstm_sequences))
    train_idx, val_idx = train_test_split(
        indices,
        test_size=args.test_size,
        random_state=42,
        shuffle=True
    )
    
    X_lstm_train = lstm_sequences[train_idx]
    X_lstm_val = lstm_sequences[val_idx]
    X_xgb_train = xgb_features[train_idx]
    X_xgb_val = xgb_features[val_idx]
    y_train = targets[train_idx]
    y_val = targets[val_idx]
    
    logger.info(f"Training set: {len(train_idx)} samples")
    logger.info(f"Validation set: {len(val_idx)} samples")
    
    # Scale features for XGBoost
    logger.info("Scaling features...")
    scaler = StandardScaler()
    X_xgb_train_scaled = scaler.fit_transform(X_xgb_train)
    X_xgb_val_scaled = scaler.transform(X_xgb_val)
    
    # Train XGBoost model
    xgb_model = train_xgboost_model(
        X_xgb_train_scaled, y_train,
        X_xgb_val_scaled, y_val
    )
    
    # Save XGBoost model
    xgb_path = output_dir / 'demand_predictor_xgb.pkl'
    with open(xgb_path, 'wb') as f:
        pickle.dump(xgb_model, f)
    logger.info(f"Saved XGBoost model to {xgb_path}")
    
    # Train LSTM model (if TensorFlow available)
    lstm_model = None
    if TENSORFLOW_AVAILABLE:
        lstm_model = train_lstm_model(
            X_lstm_train, y_train,
            X_lstm_val, y_val,
            epochs=args.epochs
        )
        
        # Save LSTM model
        lstm_path = output_dir / 'demand_predictor_lstm.h5'
        lstm_model.save(str(lstm_path))
        logger.info(f"Saved LSTM model to {lstm_path}")
    else:
        logger.warning("Skipping LSTM training (TensorFlow not available)")
    
    # Save feature scaler
    scaler_path = output_dir / 'feature_scaler.pkl'
    with open(scaler_path, 'wb') as f:
        pickle.dump(scaler, f)
    logger.info(f"Saved feature scaler to {scaler_path}")
    
    # Save preprocessor state
    preprocessor_path = output_dir / 'preprocessor_state.pkl'
    preprocessor.save_preprocessor(str(preprocessor_path))
    logger.info(f"Saved preprocessor state to {preprocessor_path}")
    
    # Evaluate ensemble model
    logger.info("\nEvaluating ensemble model...")
    xgb_train_pred = xgb_model.predict(X_xgb_train_scaled)
    xgb_val_pred = xgb_model.predict(X_xgb_val_scaled)
    
    if lstm_model:
        lstm_train_pred = lstm_model.predict(X_lstm_train, verbose=0).flatten()
        lstm_val_pred = lstm_model.predict(X_lstm_val, verbose=0).flatten()
        
        # Ensemble: 60% XGBoost, 40% LSTM
        ensemble_train_pred = 0.6 * xgb_train_pred + 0.4 * lstm_train_pred
        ensemble_val_pred = 0.6 * xgb_val_pred + 0.4 * lstm_val_pred
    else:
        ensemble_train_pred = xgb_train_pred
        ensemble_val_pred = xgb_val_pred
    
    train_mae = mean_absolute_error(y_train, ensemble_train_pred)
    val_mae = mean_absolute_error(y_val, ensemble_val_pred)
    train_r2 = r2_score(y_train, ensemble_train_pred)
    val_r2 = r2_score(y_val, ensemble_val_pred)
    
    logger.info(f"\n=== Final Ensemble Results ===")
    logger.info(f"Training MAE: {train_mae:.4f}, R²: {train_r2:.4f}")
    logger.info(f"Validation MAE: {val_mae:.4f}, R²: {val_r2:.4f}")
    
    logger.info(f"\nTraining complete! Models saved to {output_dir}")


if __name__ == '__main__':
    main()

