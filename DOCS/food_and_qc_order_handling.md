# Food and Quick Commerce Order Handling in SimPy Simulation

This document provides a comprehensive analysis of how food and quick commerce orders are handled in the simulation system, comparing both Network Mode and Fleet Mode from order generation through rider post-delivery operations.

## Table of Contents

1. [Overview of Simulation Modes](#overview-of-simulation-modes)
2. [Order Generation and Initialization](#order-generation-and-initialization)
3. [Darkstore Operations for Quick Commerce](#darkstore-operations-for-quick-commerce)
4. [Order Assignment Process](#order-assignment-process)
5. [Fleet Mode Specifics](#fleet-mode-specifics)
6. [Network Mode Specifics](#network-mode-specifics)
7. [Rider Operations](#rider-operations)
8. [Delivery Process](#delivery-process)
9. [Post-Delivery Operations](#post-delivery-operations)
10. [Performance Metrics and Analysis](#performance-metrics-and-analysis)

## Overview of Simulation Modes

The simulation supports two primary operational modes:

### Fleet Mode
- Riders are restricted to their specific platform (e.g., Zepto, Blinkit, Zomato, Swiggy)
- QC (Quick Commerce) riders are locked to specific darkstores
- Platforms manage their own fleets independently
- Reflects the current real-world operational model in many markets

### Network Mode
- Any rider can be assigned to any order regardless of platform
- No platform-specific restrictions
- No darkstore locking for riders
- Represents a potential future model with unified rider networks
- Optimizes for overall system efficiency rather than platform-specific efficiency

## Order Generation and Initialization

Both food delivery and quick commerce orders follow a similar generation process:

1. **Order Loading**: Orders are loaded from JSON files using `load_orders()` in `order.py`
2. **Chronological Sorting**: Orders are sorted by timestamp to ensure proper sequencing
3. **Order Initialization**:
   - Each order is assigned a unique ID (O1, O2, etc.)
   - Status is set to 'active'
   - Creation time is set based on SimPy simulation time
   - Platform information is preserved (important for Fleet Mode)
   - Order type (food or QC) is determined by attributes

```python
# Order initialization process
order_id = f"O{i+1}"
order['id'] = order_id
order['status'] = 'active'
order['assigned_to'] = None
order['creation_time'] = get_simpy_now_formatted()
```

4. **Hotspot Tracking**: Orders are tracked for hotspot analysis to optimize future rider positioning
5. **Order Emission**: Order is emitted to the frontend via Socket.IO for visualization

## Darkstore Operations for Quick Commerce

Quick Commerce orders involve darkstores (micro-warehouses) which have specific operational logic:

1. **Darkstore Creation**:
   - Darkstores are created on-demand based on order pickup locations
   - Each darkstore is platform-specific (in Fleet Mode)
   - Initial queue length is calculated based on historical order analysis
   
   ```python
   def get_or_create_darkstore(pickup_lat, pickup_lng, platform):
       # Check if darkstore exists within 0.1km
       # If not, create a new darkstore
       # Initialize queue management
       # Emit darkstore creation event
   ```

2. **Queue Management System**:
   - Each darkstore has a dynamic queue of waiting riders
   - Queue length is adjusted based on demand forecasting
   - Implementation in `DarkstoreQueue` class includes:
     - Rider addition/removal
     - Queue optimization
     - Demand forecasting
     - Utilization calculation

3. **Rider Assignment for QC Orders**:
   - In Fleet Mode, QC riders can be locked to specific darkstores
   - Riders are managed through a queue system
   - Queue position is determined by arrival time and other factors

## Order Assignment Process

The process for assigning orders to riders differs between food delivery and quick commerce, and between Network and Fleet modes:

1. **Order Broadcast**:
   - New order is added to `delivery_state.orders`
   - Order event is emitted via Socket.IO

2. **Rider Finding**:
   - For food delivery: Find geographically nearest available rider
   - For QC in Fleet Mode: Get next available rider from darkstore queue
   - For QC in Network Mode: Find nearest rider regardless of platform

3. **Assignment Logic**:
   ```python
   # Simplified assignment logic
   nearest_rider = find_nearest_rider(order)
   if nearest_rider:
       # Assign order to rider
       order['assigned_to'] = nearest_rider['id']
       # Start rider delivery process
       env.process(rider_process(env, nearest_rider['id'], order))
   ```

## Fleet Mode Specifics

In Fleet Mode, the simulation enforces platform-specific constraints:

1. **Platform Restriction**:
   - Riders can only accept orders from their assigned platform
   - Implementation in rider selection logic:
   ```python
   # In Fleet Mode, riders can only be assigned to orders from their platform
   if delivery_state.simulation_mode == "fleet" and rider['platform'] != order['platform']:
       continue  # Skip this rider
   ```

2. **Darkstore Locking**:
   - QC riders can be locked to specific darkstores
   - When locked, riders are managed through the darkstore queue system
   - Riders temporarily unlock during delivery and relock after completion

3. **Platform-specific Metrics**:
   - Performance metrics are tracked separately for each platform
   - Allows comparison of platform efficiency

## Network Mode Specifics

Network Mode removes platform restrictions and optimizes for system-wide efficiency:

1. **Universal Rider Pool**:
   - All riders can accept any order regardless of platform
   - No platform-specific attributes are considered
   ```python
   # In Network Mode, platform is irrelevant
   if delivery_state.simulation_mode == "network":
       platform = None
       is_qc_rider = False
       locked_darkstore = None
   ```

2. **No Darkstore Locking**:
   - Riders aren't locked to specific darkstores
   - Assignment based purely on geographical proximity and availability

3. **Global Optimization**:
   - Focus on minimizing overall delivery times and costs
   - Metrics evaluate system-wide performance

## Rider Operations

Riders have complex state management throughout the order lifecycle:

1. **Rider State Management**:
   - Riders exist in various states: 'available', 'busy', 'offline'
   - Additional phase tracking: 'moving_to_pickup', 'picking_up', 'moving_to_dropoff', etc.
   - Location updates are continuously emitted

2. **Movement Simulation**:
   - Rider movement uses OSRM routing or direct path calculation
   - Speed varies based on rider-specific and environmental factors
   - Movement is simulated with appropriate time delays

3. **Mode-specific Behavior**:
   - Fleet Mode riders maintain platform loyalty and darkstore relationships
   - Network Mode riders focus on geographical efficiency

## Delivery Process

The delivery process follows a standard flow regardless of order type, but with specific tracking:

1. **First Mile** (Rider → Pickup):
   - Rider status set to 'moving_to_pickup'
   - Distance and time metrics tracked
   - Simulated movement time based on routing and speed

2. **Pickup Process**:
   - Fixed PICKUP_TIME delay simulation (60 seconds default)
   - Status tracking and timestamp updates
   ```python
   # Pickup process
   rider['status'] = 'picking_up'
   yield env.timeout(PICKUP_TIME)
   order['pickup_time'] = get_simpy_now_formatted()
   ```

3. **Last Mile** (Pickup → Dropoff):
   - Rider status set to 'moving_to_dropoff'
   - Route simulation using OSRM or direct path
   - Delay based on distance, speed, and traffic factors

4. **Dropoff Process**:
   - Fixed DROPOFF_TIME delay simulation
   - Order completion tracking
   - Updates to metrics and statistics

## Post-Delivery Operations

After order completion, several operations occur:

1. **Order Status Update**:
   - Order status set to 'completed'
   - Completion time recorded
   - Order statistics updated

2. **Rider State Reset**:
   - Rider status set back to 'available'
   - For Fleet Mode QC riders:
     - Rider may be re-locked to darkstore
     - Rider may be added back to darkstore queue

3. **Metrics Update**:
   - Order-specific metrics logged
   - Rider performance metrics updated
   - Platform-specific statistics calculated

4. **Rider Repositioning**:
   - Riders may be directed to hotspots or high-demand areas
   - In Fleet Mode, QC riders return to darkstore vicinity

## Performance Metrics and Analysis

The simulation tracks comprehensive metrics to evaluate performance:

1. **Delivery Time Metrics**:
   - Average delivery time
   - First mile time vs Last mile time
   - Time spent at pickup/dropoff

2. **Efficiency Metrics**:
   - Rider utilization rate
   - Empty miles vs delivery miles
   - Platform-specific efficiency in Fleet Mode
   - System-wide efficiency in Network Mode

3. **Comparative Analysis**:
   - Fleet Mode vs Network Mode efficiency
   - Cost implications of different operational models
   - Scalability and peak handling capabilities

The metrics allow for detailed comparison between the operational modes, providing insights into how centralizing the rider network (Network Mode) compares to platform-specific operations (Fleet Mode) in terms of efficiency, delivery time, and resource utilization.

---

This document represents a comprehensive analysis of the simulation's handling of food and quick commerce orders across both operational modes. The simulation provides valuable insights into the efficiency gains and operational challenges of different logistical approaches to food and quick commerce delivery services. 