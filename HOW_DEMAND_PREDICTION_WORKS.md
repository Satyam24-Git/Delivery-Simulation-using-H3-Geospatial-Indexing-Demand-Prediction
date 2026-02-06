# How ML and Heuristic Demand Prediction Works

## Overview

The system uses a **hybrid approach** combining ML (Machine Learning) predictions with heuristic (rule-based) predictions. It starts with ML if available, and automatically falls back to heuristics if ML becomes unresponsive.

---

## 1. Heuristic Predictions (Rule-Based)

### How It Works

Heuristic predictions are based on **historical patterns** learned from the 50k orders dataset.

#### Step 1: Data Loading
- Loads the full 50k orders dataset at startup
- Processes all orders to build probability distributions
- Creates two types of patterns:
  - **Hourly patterns**: Orders per hour (0-23)
  - **Weekday-hourly patterns**: Orders per hour for each weekday (Monday=0, Sunday=6)

#### Step 2: Pattern Building
```python
# Example: For hour 12 (noon) on Monday
hourly_hex_probabilities[12] = {
    'hex_abc123': 0.15,  # 15% of orders at noon go to this hex
    'hex_def456': 0.12,  # 12% go to this hex
    ...
}

# More specific: For Monday at hour 12
weekday_hourly_hex_probabilities[0][12] = {
    'hex_abc123': 0.18,  # 18% of Monday noon orders
    ...
}
```

#### Step 3: Prediction Calculation

When predicting for a specific time (e.g., 12:30 PM on Monday):

1. **Calculate Target Time**: `target_time = current_time + 30 minutes` (lookahead window)

2. **Get Historical Patterns**:
   - Look up hourly pattern for hour 12
   - Look up weekday-hourly pattern for Monday at hour 12

3. **Calculate Expected Orders**:
   ```python
   # For weekday-hourly (more specific, 60% weight)
   total_orders_monday_noon = 500  # From historical data
   expected_order_rate = 500 / 60  # Orders per minute
   expected_orders = expected_order_rate * 30  # For 30-minute window
   
   # For each hex
   expected_hex_orders = expected_orders * probability * 0.6 * time_multiplier
   ```

4. **Apply Time Multiplier**:
   - Adjusts predictions within the hour based on meal times
   - **Lunch (11-13)**: Peaks around 12:30 (multiplier: 1.0-1.3)
   - **Dinner (18-20)**: Peaks around 19:00 (multiplier: 1.0-1.3)
   - **Breakfast (7-9)**: Peaks around 8:30 (multiplier: 1.0-1.2)

5. **Combine Predictions**:
   - Weekday-hourly: 60% weight (more specific)
   - Hourly: 40% weight (less specific)
   - Final prediction = weighted combination

#### Example Calculation

```
Time: Monday 12:30 PM
Target: Monday 1:00 PM (30 min lookahead)

Historical data:
- Monday 1 PM: 500 orders total
- Hex 'abc123': 15% probability

Calculation:
- Expected orders in 30 min: (500/60) * 30 = 250 orders
- Time multiplier (lunch peak): 1.2
- Hex prediction: 250 * 0.15 * 0.6 * 1.2 = 27 orders
```

### Advantages
- ✅ Fast (no model inference)
- ✅ Based on real historical data
- ✅ Updates with simulation time
- ✅ Always available (no dependencies)

### Limitations
- ❌ Can't learn complex patterns
- ❌ Limited to historical patterns
- ❌ Less accurate for unusual situations

---

## 2. ML Predictions (Machine Learning)

### How It Works

ML predictions use a **hybrid XGBoost + LSTM model** trained on historical order data.

#### Model Architecture

1. **XGBoost** (Gradient Boosting):
   - Handles tabular features (temporal, spatial, platform)
   - Fast inference
   - Good for non-linear patterns

2. **LSTM** (Long Short-Term Memory):
   - Handles time series sequences
   - Learns temporal dependencies
   - Good for sequential patterns

3. **Ensemble**:
   - Combines both predictions
   - 60% XGBoost + 40% LSTM

#### Step 1: Feature Extraction

For each H3 cell, extract features:

**Temporal Features** (from simulation time):
```python
{
    'hour': 12,              # Hour of day (0-23)
    'day_of_week': 0,        # Monday=0, Sunday=6
    'day_of_month': 15,      # Day of month (1-31)
    'month': 1,              # Month (1-12)
    'is_weekend': 0,         # 0=weekday, 1=weekend
    'minute': 30             # Minute of hour (0-59)
}
```

**Spatial Features**:
```python
{
    'lat': 18.5204,          # Latitude
    'lng': 73.8567,          # Longitude
    'distance_to_center': 2.5  # Distance to city center (km)
}
```

**Historical Features** (if available):
```python
{
    'order_count_3h': 5.0,   # Orders in last 3 hours
    'order_count_6h': 12.0,  # Orders in last 6 hours
    'order_count_12h': 25.0  # Orders in last 12 hours
}
```

#### Step 2: Model Inference

1. **XGBoost Prediction**:
   - Input: All features (temporal + spatial + platform + historical)
   - Output: Predicted order count for this hex

2. **LSTM Prediction** (if available):
   - Input: Sequence of last 6 time steps (order counts)
   - Output: Predicted order count based on temporal patterns

3. **Combine**:
   ```python
   final_prediction = 0.6 * xgb_prediction + 0.4 * lstm_prediction
   ```

#### Example

```
Time: Monday 12:30 PM
Hex: 'abc123'

Features:
- hour=12, weekday=0, is_weekend=0
- lat=18.52, lng=73.85, distance=2.5km
- platform=zomato

XGBoost: 25 orders
LSTM: 22 orders

Final: 0.6 * 25 + 0.4 * 22 = 23.8 orders
```

### Advantages
- ✅ Learns complex patterns
- ✅ Can generalize to new situations
- ✅ More accurate for complex scenarios
- ✅ Handles multiple features simultaneously

### Limitations
- ❌ Requires trained model
- ❌ Slower inference
- ❌ May fail if model not loaded
- ❌ Needs monitoring for staleness

---

## 3. Combining ML and Heuristics

### How They Work Together

The system uses a **weighted combination** approach:

```python
# Step 1: Get heuristic predictions
heuristic_predictions = predict_hotspots_for_time(current_time)

# Step 2: Get ML predictions (if available)
if ml_enabled and use_ml_predictions:
    ml_predictions = ml_predictor.predict_demand_for_h3_cells(...)
    
    # Step 3: Combine (60% ML, 40% Heuristic)
    for hex_id in all_hexes:
        final_prediction = (
            ml_predictions[hex_id] * 0.6 + 
            heuristic_predictions[hex_id] * 0.4
        )
else:
    # Use only heuristics
    final_prediction = heuristic_predictions[hex_id]
```

### Flow Diagram

```
┌─────────────────────────────────────┐
│  Request Hotspots                   │
│  (current simulation time)          │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│  1. Get Heuristic Predictions       │
│     - Historical patterns           │
│     - Time-based multipliers        │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│  2. Check ML Availability           │
│     - Model loaded?                 │
│     - ML enabled?                   │
│     - Using ML?                     │
└──────────────┬──────────────────────┘
               │
        ┌──────┴──────┐
        │             │
        ▼             ▼
   ┌────────┐   ┌──────────┐
   │  YES   │   │   NO     │
   └───┬────┘   └────┬─────┘
       │             │
       ▼             │
┌─────────────────┐  │
│ 3. Get ML       │  │
│    Predictions  │  │
│    - XGBoost    │  │
│    - LSTM       │  │
│    - Combine    │  │
└─────┬───────────┘  │
      │              │
      ▼              ▼
┌─────────────────────────────────────┐
│  4. Combine Predictions             │
│     - 60% ML + 40% Heuristic        │
│     OR                              │
│     - 100% Heuristic                │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│  5. Monitor ML Predictions          │
│     - Hash predictions              │
│     - Detect changes                │
│     - Switch to heuristics if stale │
└──────────────┬──────────────────────┘
               │
               ▼
┌─────────────────────────────────────┐
│  6. Return to Frontend              │
│     - Format hotspots               │
│     - Include metadata              │
└─────────────────────────────────────┘
```

---

## 4. Fallback Mechanism

### Monitoring ML Predictions

The system monitors ML predictions to detect if they're updating:

1. **Hash-Based Detection**:
   ```python
   # Create hash of predictions
   prediction_hash = md5(sorted_predictions)
   
   # Compare with last hash
   if prediction_hash != last_hash:
       # Predictions changed - good!
       reset_timer()
   else:
       # Predictions unchanged - check time
       if time_since_last_change > 10 minutes:
           # Switch to heuristics
           use_ml_predictions = False
   ```

2. **Automatic Fallback**:
   - If ML predictions unchanged for **10 minutes** → switch to heuristics
   - Warning at **7 minutes** (70% threshold)
   - Logs clearly show which method is being used

### Why Fallback is Needed

- ML model might not be loaded
- ML inference might fail
- ML predictions might not update with time (bug)
- ML might be too slow

---

## 5. Time-Based Updates

### How Predictions Change with Time

Both ML and heuristics update based on **simulation time**:

#### Heuristics:
- Different hours → different hourly patterns
- Different weekdays → different weekday patterns
- Time multiplier varies within hour (meal times)

#### ML:
- Temporal features extracted from simulation time
- Hour changes → different hour feature → different prediction
- Weekday changes → different weekday feature → different prediction

### Example Timeline

```
10:00 AM → Hour=10 → Breakfast patterns → Low demand
11:00 AM → Hour=11 → Approaching lunch → Increasing demand
12:00 PM → Hour=12 → Lunch peak → High demand
12:30 PM → Hour=12, multiplier=1.3 → Peak lunch → Very high demand
1:00 PM → Hour=13 → Post-lunch → Decreasing demand
...
6:00 PM → Hour=18 → Approaching dinner → Increasing demand
7:00 PM → Hour=19 → Dinner peak → High demand
```

---

## 6. Summary

### Heuristic Predictions
- ✅ Based on historical patterns from 50k orders
- ✅ Fast, always available
- ✅ Updates with simulation time
- ✅ Uses time multipliers for meal times

### ML Predictions
- ✅ Hybrid XGBoost + LSTM model
- ✅ Learns complex patterns
- ✅ More accurate for complex scenarios
- ✅ Requires trained model

### Combined System
- ✅ Starts with ML if available
- ✅ Falls back to heuristics if ML fails
- ✅ Monitors ML for staleness
- ✅ Always provides predictions
- ✅ Updates dynamically with simulation time

### Key Features
- **Automatic fallback**: Switches to heuristics if ML becomes unresponsive
- **Time-based updates**: Both methods update with simulation time
- **Weighted combination**: 60% ML + 40% Heuristic when both available
- **Monitoring**: Tracks ML predictions for staleness detection
- **Logging**: Clear logs show which method is being used

---

## 7. Configuration

### Parameters

```python
# In hotspot.py
self.ml_weight = 0.6  # 60% ML, 40% Heuristic
self.ml_stale_threshold_minutes = 10  # Switch after 10 min
self.ml_fallback_enabled = True  # Enable fallback
self.use_ml_predictions = True  # Start with ML if available
```

### Manual Control

```python
# Reset to ML predictions
from backend.hotspot import hotspot_manager
hotspot_manager.reset_to_ml_predictions()
```

---

This hybrid approach ensures the system always provides dynamic, time-based demand predictions while leveraging ML when available and falling back to reliable heuristics when needed.




