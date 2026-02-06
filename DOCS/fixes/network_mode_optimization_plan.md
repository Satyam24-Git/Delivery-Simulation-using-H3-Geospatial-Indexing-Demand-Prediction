# Network Mode Optimization Plan

## Executive Summary

In network mode, SimPy is currently inefficiently distributing riders, using more riders than necessary and generating excessive empty miles. This optimization plan aims to reduce rider count by at least 25%, decrease empty miles by 30%, and increase rider earnings by 20% through a series of algorithmic improvements to rider positioning, order assignment, and darkstore coverage.

## Current State Analysis

### Issues Identified:

1. **Platform-specific behaviors not fully enforced**: 
   - QC (Zepto, Blinkit, Instamart) orders are being assigned to riders who are not at darkstores
   - Platform type handling issues causing errors in strategic repositioning (NoneType errors)

2. **Inefficient rider positioning**:
   - Riders are not being strategically positioned based on upcoming orders ✓
   - No optimization for darkstore coverage based on platform type ✓
   - No intelligent post-delivery repositioning ✓

3. **Suboptimal assignment algorithm**:
   - Simple distance-based assignment misses opportunities to reduce empty miles
   - No consideration of future opportunities when making assignments
   - Lost efficiency from excessive back-and-forth travel

4. **Lack of dynamic coverage optimization**:
   - Static rider distribution that doesn't adapt to changing demand patterns
   - No zone-based coverage optimization to maintain minimum service levels
   - Inefficient distribution leading to coverage gaps and rider surplus areas

5. **Darkstore allocation inefficiency**:
   - No optimal queue balancing across darkstores
   - Missed opportunities in QC order handling

6. **SimPy Time Synchronization Issues**:
   - Simulation behavior depends on speed setting, causing inconsistent rider counts
   - Rider movement calculations incorrectly incorporate simulation speed factor
   - Non-deterministic behavior across different simulation speeds
   - Random value generation not consistently sequenced

## Implementation Strategy

To address these issues, we'll implement a 5-phase optimization plan with careful attention to simulation speed invariance throughout:

### Phase 1: Smart Rider Positioning (Current Phase) ✓

**Objective**: Improve rider distribution based on predicted demand patterns and ensure platform-specific constraints are enforced.

#### Enhanced Hotspot Prediction System ✓

- Extend `HotspotManager` class to analyze historical orders
- Create `get_predicted_hotspots()` method to forecast demand up to 30 minutes
- Implement time-of-day and day-of-week pattern recognition
- Add confidence weighting for predictions based on recency and pattern strength

#### Optimal Rider Distribution Algorithm ✓

- Create methods to convert hotspots to weighted points on the map
- Implement algorithmic positioning system based on weighted k-means
- Ensure riders are positioned near high-probability order appearance locations

#### Strategic Repositioning Process ✓

- Create strategic repositioning methods that run periodically
- Implement intelligent calculations for optimal rider positions
- Balance maintaining adequate coverage with minimizing empty miles

#### Platform-Specific Requirements ✓

- Update `find_nearest_rider` function to enforce QC platform requirements
- Create wrapper function with order parameter for platform-specific logic
- Only assign QC orders to riders physically at the darkstore (within 100m)
- Fix platform type handling to avoid None.lower() errors in network mode
- Implement tracking of last completed order platform for each rider
- Use order history to determine rider type in network mode

#### Smart Darkstore Coverage Optimization ✓

- Implement intelligent post-delivery rider repositioning
- Return QC riders to darkstores after completing deliveries in network mode
- Enhance strategic repositioning to prioritize darkstore coverage based on platform type

#### Predictive Order-Based Positioning ✓

- Create function to get upcoming orders in simulation mode
- Utilize upcoming order information for more accurate rider positioning
- Combine predicted hotspots with known upcoming orders
- Adjust darkstore queue sizes based on upcoming order volume
- Weight upcoming orders heavily when calculating positioning value

### Phase 2: Dynamic "Gravity-Based" Assignment System

**Objective**: Replace simple distance-based assignment with a weighted system that considers multiple factors to optimize overall fleet efficiency.

#### SimPy Time Considerations for Phase 2

- Implement all assignment calculations to be independent of simulation speed
- Ensure deterministic rider scoring regardless of how fast the simulation runs
- Use proper SimPy event sequencing for all assignment decisions
- Apply lessons from speed invariance fixes to new algorithms

#### Gravity-Based Assignment Algorithm

- Extend rider assignment function to calculate a weighted score
- Use normalized distance as the core factor with diminishing impact at distance extremes
- Add estimated earnings factor weighted by rider preference/history
- Include estimated delivery time impact on SLAs

#### Future Opportunity Scoring

- Add factor considering position after order completion
- Calculate proximity to historical demand density hotspots
- Evaluate alignment with predicted future hotspots

#### Order Earnings Estimation

- Create models to estimate earnings by platform and order type
- Include distance-based components and time-based components
- Adjust by historical platform-specific incentive patterns

#### Delivery Time Estimation

- Enhance travel time estimation with traffic factors
- Include time-of-day adjustments to estimates
- Factor in pickup and dropoff location historical efficiency

### Phase 3: Adaptive Zone-Based Coverage Optimization

**Objective**: Implement dynamic service zones with adaptive minimum coverage requirements.

#### SimPy Time Considerations for Phase 3

- Make all zone calculations time-invariant and consistent at different speeds
- Use deterministic zone prioritization algorithms
- Ensure rider zone transitions are properly sequenced in SimPy
- Implement proper time handling for minimum rider calculations

#### Dynamic Service Zone Creation

- Create algorithm to analyze order density heatmaps
- Develop spatial clustering to identify natural boundaries
- Implement connected zone detection and optimization

#### Minimum Rider Requirement Calculator

- Calculate minimum riders needed per zone based on:
  - Average order volume and patterns
  - Zone size and geography
  - Order handling time estimations
  - Platform-specific buffer requirements (extra for QC)

#### Zone Prioritization System

- Create system to prioritize zones when rider supply is limited
- Consider average order value, SLA criticality, and strategic importance
- Implement priority-based rider allocation across zones

#### Rider Zone Assignment

- Assign riders to zones optimally
- Position riders within zones based on micropatterns
- Handle zone transitions smoothly

### Phase 4: "Momentum-Aware" Rider Flow Management

**Objective**: Identify and maintain efficient rider flow patterns to minimize directional changes and backtracking.

#### SimPy Time Considerations for Phase 4

- Implement flow calculations to be deterministic regardless of simulation speed
- Use SimPy-driven timing for all rider flow decisions
- Ensure rider movement visualizations update at appropriate intervals
- Apply proper event prioritization for maintaining rider momentum

#### Order Flow Route Identification

- Analyze historical order data to identify common flows
- Use coordinate clustering to define high-value corridors
- Calculate flow strength and persistence patterns

#### Rider Flow Optimization

- Match riders to compatible flow routes
- Calculate minimum distance to align with flow routes
- Evaluate rider heading and maintain momentum where efficient

#### Strategic Position Calculation

- Position riders optimally along flow routes
- Balance distribution to ensure coverage
- Maximize opportunity density exposure

#### Flow-Based Assignment Boost

- Add flow maintenance factor to gravity-based assignment
- Boost score for orders that maintain rider along valuable flows
- Reduce score for orders causing significant direction changes

### Phase 5: Dynamic Darkstore Allocation & Rider Zoning

**Objective**: Optimize darkstore coverage and rider allocation specifically for platform-specific requirements.

#### SimPy Time Considerations for Phase 5

- Ensure all darkstore queue management is speed-invariant
- Implement deterministic allocation algorithms consistent at all speeds
- Use proper SimPy event sequencing for rider zoning
- Apply speed invariance principles to all dynamic allocation decisions

#### Darkstore Demand Prediction

- Analyze historical patterns by darkstore location
- Predict order volume by time-of-day and day-of-week
- Adjust for trends and special events

#### Optimal Darkstore Allocation

- Calculate ideal rider allocation per darkstore
- Define minimum coverage requirements
- Prioritize darkstores by order volume and strategic importance

#### Coverage Zone Definition

- Define optimal coverage zones around darkstores
- Adjust zones based on order volume patterns
- Handle geographical constraints and overlaps

#### Rider Zone Assignment

- Assign riders to darkstore zones optimally
- Position riders within zones based on order patterns
- Handle cross-zone movement efficiently

#### Dynamic Queue Adjustment

- Optimize darkstore queue length based on predicted volume
- Balance queues across darkstores in same region
- Implement dynamic rebalancing with changing conditions

## Measurement & Validation

For each phase, we'll measure:

1. **Rider count**: Number of riders needed to fulfill all orders
2. **Empty miles per order**: Average distance traveled without an active order
3. **Rider earnings per hour**: Average earnings calculated from order completions
4. **SLA performance**: Percentage of orders meeting pickup and delivery time targets
5. **Speed invariance**: Consistency of results at different simulation speeds (1x, 5x, 20x)

Success criteria:
- 25% reduction in rider count in Network Mode
- 30% reduction in empty miles
- 20% increase in rider earnings per hour
- Maintained or improved SLA performance
- Identical results regardless of simulation speed setting

## Implementation Progress

### Phase 1: Smart Rider Positioning ✓

- Implemented Enhanced Hotspot Prediction System ✓
- Created Optimal Rider Distribution Algorithm ✓
- Implemented Strategic Repositioning Process ✓
- Fixed platform-specific assignment issues:
  - Updated `find_nearest_rider` to enforce QC requirements ✓
  - Fixed platform type handling to avoid None.lower() errors ✓
  - Implemented tracking of rider order history for platform determination ✓
- Added Smart Darkstore Coverage Optimization:
  - Implemented post-delivery rider repositioning ✓
  - Enhanced strategic repositioning for darkstore coverage ✓
- Implemented Predictive Order-Based Positioning:
  - Created function to get upcoming orders in simulation mode ✓
  - Enhanced rider positioning based on known upcoming orders ✓
  - Prioritized darkstore coverage based on upcoming order volume ✓
  - Combined predicted hotspots with upcoming orders for placement decisions ✓

### SimPy Speed Invariance Fixes ✓

- Fixed time synchronization issues causing different rider counts at different speeds ✓
- Implemented `DeterministicRandom` class for consistent random value generation ✓
- Removed simulation speed from time calculations, letting SimPy handle timing ✓
- Ensured proper event sequencing for all rider creation and movement ✓
- Added diagnostics to track simulation performance at different speeds ✓
- Fixed smooth rider movement while maintaining speed invariance ✓

### Results:
- Initial rider count inconsistency: 52 riders at 1x speed vs 39 at 20x speed
- After fixes: Consistent rider count at all speeds
- After platform-specific enforcement: 75 (increase due to QC rider constraints)
- Expected after darkstore optimization and predictive positioning: TBD (should decrease significantly)

## Next Steps

1. Complete any remaining elements of Phase 1
2. Test the implemented changes to ensure they're working as expected
3. Measure the impact of Phase 1 optimizations on key metrics
4. Validate speed invariance across all simulation speeds
5. Begin design work for Phase 2 (Gravity-Based Assignment) 