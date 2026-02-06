# ML Demand Prediction Models

This directory contains trained ML models for H3 cell demand prediction.

## Model Files

After training, the following files will be created:

- `demand_predictor_xgb.pkl` - Trained XGBoost model
- `demand_predictor_lstm.h5` - Trained LSTM model (TensorFlow/Keras)
- `feature_scaler.pkl` - Feature scaler for normalization
- `preprocessor_state.pkl` - Preprocessor state (hex mappings, etc.)

## Training the Model

To train the model, run:

```bash
python train_demand_model.py --orders-file data/50k_orders.json --output-dir models/
```

### Training Options

- `--orders-file`: Path to orders JSON file (default: `data/50k_orders.json`)
- `--output-dir`: Directory to save models (default: `models`)
- `--test-size`: Fraction of data for validation (default: 0.2)
- `--epochs`: Number of epochs for LSTM training (default: 50)
- `--sequence-length`: Sequence length for LSTM in hours (default: 6)

### Example

```bash
python train_demand_model.py \
    --orders-file data/50k_orders.json \
    --output-dir models/ \
    --epochs 100 \
    --sequence-length 6
```

## Model Usage

The models are automatically loaded by the `MLDemandPredictor` class when the simulation starts. If model files are not found, the system will fall back to the existing probability-based predictions.

## Notes

- Model files are typically large (several MB) and should be added to `.gitignore`
- Training requires significant computational resources and time
- The model uses the same H3 resolution (8) as the existing hotspot system




