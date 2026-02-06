# SimPy Speed Invariance Fix Plan

## Problem Statement

When running the simulation at different speeds (1x vs 20x), the number of riders generated is inconsistent:
- At 1x speed: 52 riders
- At 20x speed: 39 riders

This indicates that the simulation behavior depends on the speed setting, which should not be the case in a properly implemented discrete event simulation.

## Root Causes Analysis

Our analysis identified several issues that lead to speed-dependent simulation behavior:

1. **Simulation Speed in Time Calculations**: The simulation speed factor was being incorrectly applied to the internal timing calculations, causing different event timings at different speeds.

2. **Inconsistent Event Processing**: At higher speeds, the simulation would run through time faster, causing some events (particularly rider creation) to be skipped or processed inconsistently.

3. **Non-Deterministic Random Generation**: Random values were being generated in a way that wasn't fully deterministic across different simulation speeds.

4. **Real-Time Dependencies**: Some parts of the code mixed real-world wall clock time with simulation time, leading to inconsistencies.

5. **Race Conditions**: At higher speeds, race conditions could occur where events that should generate riders didn't have enough time to complete before the simulation advanced.

## Implemented Fixes

We've implemented a comprehensive set of fixes to ensure that the simulation produces consistent results regardless of speed setting:

### 1. Safe Rider Creation (backend/simulation.py)

- Added a new `create_rider_safely` function that ensures rider creation is deterministic and properly sequenced within SimPy
- Removed arbitrary timeouts after rider creation (replaced with proper event sequencing)

### 2. Deterministic Random Value Generation (backend/utils.py)

- Created a `DeterministicRandom` class that pre-generates and manages random values consistently
- Replaced existing random functions with deterministic versions
- Added state tracking for random generators to ensure consistent access ordering

### 3. Fixed Rider Movement Timing (backend/rider.py)

- Removed simulation speed factor from movement time calculations
- Simplified rider movement to use SimPy's timeout directly, letting SimPy handle the speed adjustment
- Eliminated intermediate movement steps that could be affected by speed

### 4. Strategic Repositioning Overhaul (backend/rider.py)

- Completely rewrote the strategic repositioning logic to ensure deterministic behavior
- Added sorting of rider lists to ensure consistent processing order
- Implemented deterministic selection of which riders to reposition
- Limited the number of repositions per cycle to ensure consistency

### 5. Deterministic Hotspot Prediction (backend/hotspot.py)

- Added a new `predict_hotspots` method that uses deterministic random values
- Ensured that hotspot sorting and selection is consistent regardless of speed

### 6. Enhanced Diagnostics (backend/simulation.py)

- Added detailed step statistics tracking to monitor performance
- Implemented periodic rider count checks to detect inconsistencies
- Added SimPy event tracing for debugging timing issues
- Enhanced error reporting with simulation parameters 

### 7. Simulation Loop Improvements (backend/simulation.py)

- Modified the main simulation loop to better handle high speeds
- Implemented adaptive pacing for event processing at high speeds
- Added detection of bottlenecks that could affect consistency

## Checklist of Changes

- [x] Created deterministic rider creation method `create_rider_safely`
- [x] Implemented comprehensive `DeterministicRandom` class
- [x] Fixed rider movement to be speed-invariant
- [x] Created simpler, deterministic strategic repositioning
- [x] Added deterministic hotspot prediction
- [x] Enhanced simulation diagnostics
- [x] Improved simulation loop for high speeds
- [x] Added rider count tracking for validation
- [x] Created standalone rider repositioning function
- [x] Fixed timestamp calculation to use proper SimPy time
- [x] Eliminated intermediate timeouts that affected timing

## Expected Outcome

With these fixes, the simulation should now:

1. Generate the **same number of riders** regardless of simulation speed
2. Produce **consistent rider behavior** across different speeds 
3. Have **reproducible random events** that don't depend on timing
4. Maintain **proper event sequencing** even at very high speeds

## Testing Recommendations

To validate the fixes:

1. Run the simulation at 1x speed and record the final rider count
2. Run the simulation at 20x speed and verify it matches the 1x count
3. Check rider positions and distribution patterns for consistency
4. Examine the logs for any timing-related warnings
5. Test with a variety of speed settings (0.5x, 5x, 10x, etc.)

## Technical Insights

The key insight of these fixes is that in a discrete event simulation like SimPy:

1. The simulation speed should only affect how quickly simulation time advances relative to wall-clock time
2. It should not affect the sequence or outcome of events within the simulation
3. All random values must be accessed in a consistent order regardless of speed
4. Complex processes must be broken down into proper yielding SimPy subprocesses

By implementing these principles consistently throughout the codebase, we've created a speed-invariant simulation that should produce identical results regardless of how quickly or slowly it runs.
