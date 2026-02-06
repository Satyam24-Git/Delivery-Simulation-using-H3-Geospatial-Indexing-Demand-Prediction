# Network Mode Algorithm Technical Overview

## Introduction

The Network Mode Algorithm is an advanced optimization system designed to transform last-mile delivery operations by unifying previously siloed delivery platforms into a cohesive network. This document provides a technical overview of the algorithm's core components, implementation details, and optimization strategies.

## Core Components

The Network Mode Algorithm consists of four primary components working together to create a unified delivery optimization system:

### 1. Enhanced Hotspot Prediction System

This component leverages historical order data to predict future demand patterns with high accuracy:

```
HotspotPrediction = {
    time_of_day: weight_factor(hour_of_day),
    day_of_week: weight_factor(day),
    recency: weight_factor(time_since_event),
    pattern_strength: confidence_weighting(pattern_repetition)
}
```

Key features include:
- 30-minute future prediction window
- Time-of-day pattern recognition
- Day-of-week pattern analysis
- Confidence weighting based on pattern strength
- Hotspot creation with dynamic radius based on density

### 2. Smart Rider Positioning System

This component ensures optimal distribution of riders across the network:

```python
def calculate_optimal_position(rider):
    # Weighted combination of factors
    position_value = (
        w1 * proximity_to_hotspots(rider, predicted_hotspots) +
        w2 * coverage_value(rider, all_riders) +
        w3 * proximity_to_upcoming_orders(rider, upcoming_orders) +
        w4 * darkstore_coverage_value(rider, darkstores)
    )
    return position_value
```

Key capabilities:
- Weighted k-means clustering for rider distribution
- Strategic repositioning based on predicted demand
- Intelligent post-delivery repositioning
- Platform-specific positioning logic (e.g., QC riders return to darkstores)
- Coverage optimization to minimize rider count

### 3. Gravity-Based Assignment System

Rather than simple proximity-based assignment, this component uses a sophisticated scoring system:

```python
def calculate_assignment_score(rider, order):
    # Core distance factor (diminishing impact at extremes)
    distance_factor = normalize_distance(
        calculate_distance(rider.position, order.pickup_location)
    )
    
    # Earnings potential
    earnings_factor = estimate_earnings(rider, order)
    
    # Future opportunity after completion
    future_opportunity = proximity_to_hotspots_after_delivery(
        order.dropoff_location, 
        predicted_hotspots
    )
    
    # Calculate weighted score
    score = (
        w1 * (1 - distance_factor) +  # Inverse of distance
        w2 * earnings_factor +
        w3 * future_opportunity +
        w4 * rider_suitability_for_order(rider, order)
    )
    
    return score
```

Key innovations:
- Multi-factor weighted scoring system
- Consideration of post-delivery positioning
- Earnings optimization for riders
- Order characteristics matching to rider history
- SLA impact assessment

### 4. Adaptive Zone-Based Coverage Optimization

This component dynamically adjusts coverage based on changing demand patterns:

```python
def create_service_zones():
    # Generate heatmap from historical order data
    heatmap = generate_order_density_heatmap(historical_orders)
    
    # Apply spatial clustering to identify natural boundaries
    zones = spatial_clustering(heatmap, min_density_threshold)
    
    # Connect isolated zones based on proximity
    connected_zones = connect_isolated_zones(zones, max_distance)
    
    return connected_zones
```

Key features:
- Dynamic service zone creation based on order density
- Minimum rider requirement calculation per zone
- Zone priority system based on order volume and SLA sensitivity
- Adaptive coverage that changes throughout the day
- Smart balancing between zones to optimize total rider count

## Implementation Architecture

The Network Mode Algorithm is implemented through a layered architecture:

1. **Core Simulation Layer** (SimPy environment)
   - Handles event processing and time management
   - Maintains simulation state and entity relationships
   - Ensures deterministic behavior regardless of simulation speed

2. **Algorithm Layer**
   - Implements the four core components
   - Processes real-time decisions for rider positioning and order assignment
   - Calculates metrics and optimization values

3. **Metrics and Analysis Layer**
   - Tracks comprehensive performance metrics
   - Provides A/B testing capabilities against Fleet Mode
   - Generates visualization data for UI dashboards

## Technical Optimizations

Several technical optimizations ensure the algorithm performs efficiently:

### SimPy Time Synchronization

The algorithm maintains consistent behavior regardless of simulation speed through:
- Exclusive use of SimPy environment time for calculations
- Deterministic event sequencing
- Speed-invariant movement calculations
- Fixed execution intervals for background processes

### Performance Optimization

Computational efficiency is achieved through:
- Spatial indexing for faster proximity calculations
- Caching of hotspot predictions that change infrequently
- Batch processing of rider repositioning
- Progressive computation of assignment scores (early termination)

### Platform-Specific Logic

Special handling ensures proper platform-specific constraints:
- QC (quick commerce) orders are only assigned to riders at darkstores
- Platform type is properly tracked in network mode
- Rider history determines preferred order types
- Hybrid riders can handle multiple platforms but with preference weighting

## Metrics and Validation

The algorithm is validated through comprehensive metrics tracking:

### Rider Efficiency Metrics
- Total rider count
- Rider utilization rate
- Orders per rider
- Rider time distribution

### Distance and Movement Metrics
- Empty miles per order
- First mile/last mile efficiency
- Total distance per order
- Repositioning distance

### Financial Metrics
- Rider earnings per hour
- Earnings per kilometer
- Cost efficiency

### Service Level Metrics
- Pickup/delivery SLA performance
- Average pickup wait time
- Average delivery time
- Order acceptance rate

## Conclusion

The Network Mode Algorithm represents a sophisticated approach to delivery network optimization that transcends traditional platform-specific constraints. By implementing smart rider positioning, gravity-based assignment, and adaptive coverage, the system achieves significant improvements in operational efficiency while maintaining or improving service levels. 