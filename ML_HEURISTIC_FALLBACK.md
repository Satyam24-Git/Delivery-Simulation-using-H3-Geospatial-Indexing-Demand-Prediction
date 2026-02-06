# ML to Heuristic Fallback Mechanism

## Overview

The system now includes an automatic fallback mechanism that switches from ML predictions to heuristic-based predictions if the ML model stops updating. This ensures the H3 demand cells continue to update dynamically even if the ML model becomes unresponsive.

## How It Works

### 1. Initial State
- **ML First**: If ML model is available and loaded, the system starts using ML predictions
- **Monitoring Enabled**: The system monitors ML predictions to detect if they're updating

### 2. Monitoring ML Predictions
- **Hash-Based Detection**: Each time ML predictions are made, a hash is calculated from the prediction values
- **Change Detection**: If the hash changes, predictions are updating (good!)
- **Staleness Detection**: If the hash stays the same for a threshold time, predictions are stale

### 3. Automatic Fallback
- **Threshold**: If ML predictions haven't changed for **10 minutes** of simulation time, the system automatically switches to heuristics
- **Warning**: At 7 minutes (70% of threshold), a warning is logged
- **Switch**: At 10 minutes, the system switches to heuristic predictions

### 4. Heuristic Predictions
- **Time-Based Patterns**: Uses historical order patterns based on:
  - Hour of day (e.g., lunch time, dinner time)
  - Day of week (weekday vs weekend)
  - Historical probability distributions from the 50k orders dataset
- **Spatial Patterns**: Uses distance from city center and known hotspot locations
- **Dynamic Updates**: Heuristics also update based on simulation time, so H3 cells will still change

## Configuration

### Parameters (in `hotspot.py`)

```python
self.ml_stale_threshold_minutes = 10  # Switch to heuristics if ML unchanged for 10 minutes
self.ml_fallback_enabled = True  # Enable automatic fallback to heuristics
```

### Manual Control

You can manually reset to ML predictions if needed:

```python
from backend.hotspot import hotspot_manager
hotspot_manager.reset_to_ml_predictions()
```

## Logging

The system logs important events:

1. **ML Monitoring Initialized**: When monitoring starts
   ```
   ML predictions monitoring initialized
   ```

2. **ML Predictions Updated**: When predictions change (debug level)
   ```
   ML predictions updated at 12:00:00
   ```

3. **Approaching Threshold**: Warning at 70% of threshold
   ```
   ML predictions unchanged for 7.0 minutes. Will switch to heuristics if unchanged for 10 minutes.
   ```

4. **Fallback Triggered**: When switching to heuristics
   ```
   ML predictions haven't changed for 10.1 minutes. Switching to heuristic predictions.
   ```

5. **Status in Hotspot Logs**: Shows which method is being used
   ```
   Returning 15 hotspots (using ML, ML enabled, 12 with ML predictions) at simulation time 12:00:00
   Returning 15 hotspots (using heuristics, ML enabled, 0 with ML predictions) at simulation time 12:10:00
   ```

## Why This Is Needed

### ML Model Issues
- Model might not be loaded
- Model might fail during inference
- Model predictions might not change with simulation time (bug)
- Model might be too slow

### Benefits of Fallback
- **Reliability**: System continues working even if ML fails
- **Dynamic Updates**: Heuristics also update with simulation time
- **Transparency**: Logs clearly show which method is being used
- **Automatic Recovery**: Can manually reset to ML if it starts working again

## Heuristic Prediction Details

The heuristic system uses:

1. **Historical Patterns**:
   - Hourly order distributions (e.g., more orders at lunch/dinner)
   - Weekday-specific patterns (e.g., different patterns on weekends)
   - Probability distributions per H3 cell per time window

2. **Spatial Patterns**:
   - Distance from city center
   - Known hotspot locations from historical data

3. **Time-Based Scaling**:
   - Expected order rate per hour
   - Scaled to look-ahead window (30 minutes)
   - Combined with probability distributions

## Testing

To test the fallback mechanism:

1. **Start with ML**: Run simulation with ML model loaded
2. **Monitor Logs**: Watch for "ML predictions monitoring initialized"
3. **Simulate Stale ML**: If ML predictions don't change, wait 10 minutes
4. **Verify Fallback**: Check logs for "Switching to heuristic predictions"
5. **Verify Updates**: Confirm H3 cells still update with simulation time

## Example Flow

```
Time 10:00:00 - ML predictions initialized
Time 10:01:00 - ML predictions updated (hash changed)
Time 10:05:00 - ML predictions updated (hash changed)
Time 10:12:00 - ML predictions unchanged (hash same)
Time 10:19:00 - Warning: ML predictions unchanged for 7.0 minutes
Time 10:22:00 - ML predictions unchanged for 10.0 minutes
Time 10:22:01 - SWITCHED TO HEURISTIC PREDICTIONS
Time 10:25:00 - Using heuristic predictions (updating with simulation time)
Time 10:30:00 - Using heuristic predictions (updating with simulation time)
```

## Summary

- ✅ Starts with ML if available
- ✅ Monitors ML predictions for updates
- ✅ Automatically switches to heuristics if ML becomes stale
- ✅ Heuristics also update dynamically with simulation time
- ✅ Logs clearly show which method is being used
- ✅ Can manually reset to ML if needed

The system is now more robust and will continue to provide dynamic H3 demand cell updates even if the ML model has issues!




