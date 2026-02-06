# Network Mode Metrics Documentation

This document provides a comprehensive overview of all metrics tracked in the Network Mode Dashboard, categorized by type with descriptions and calculation formulas.

## Table of Contents
- [Rider Efficiency Metrics](#rider-efficiency-metrics)
- [Distance and Movement Metrics](#distance-and-movement-metrics)
- [Financial Metrics](#financial-metrics)
- [Service Level Metrics](#service-level-metrics)
- [Darkstore Metrics](#darkstore-metrics)
- [Prediction Metrics](#prediction-metrics)
- [Order Metrics](#order-metrics)
- [Time Metrics](#time-metrics)
- [Distance Metrics](#distance-metrics)
- [Rider Metrics](#rider-metrics)
- [Earnings Metrics](#earnings-metrics)
- [Environmental Metrics](#environmental-metrics)

## Rider Efficiency Metrics

### Total Rider Count
- **Description**: Number of riders needed to fulfill all orders
- **Formula**: Direct count of active riders
- **Target**: 25% reduction

### Rider Utilization Rate
- **Description**: Percentage of time riders are actively handling orders
- **Formula**: `(Active time / Total time) × 100%`
comment: check this (currently showing zero)
- **Target**: Increase

### Orders Per Rider
- **Description**: Average number of orders completed per rider
- **Formula**: `Total completed orders / Total riders`
- **Target**: Increase

### Rider Time Distribution
- **Description**: Breakdown of rider time spent in different states
- **Formula**: Percentage in each state (idle, moving to pickup, waiting, delivering)
comment: check all time calculations, we need to track the phase times: assignment, first mile, pickup wait, last mile, drop wait, after delivery wait time, etc. check @newmetrics.md
- **Target**: Reduce idle time

### Platform Specific Rider Count
- **Description**: Number of riders by platform (Zomato, Zepto, etc.)
- **Formula**: Direct count per platform
- **Target**: Monitor distribution

### Total Riders Created
- **Description**: Total number of riders created during simulation
- **Formula**: Cumulative counter
- **Target**: 25% reduction

## Distance and Movement Metrics

### Empty Miles Per Order
- **Description**: Distance traveled without an active order
- **Formula**: `Total empty miles / Total orders`
comment: remove this 
- **Target**: 30% reduction

### Empty Miles Per Rider
- **Description**: Average empty distance traveled per rider
- **Formula**: `Total empty miles / Total riders`
- **Target**: Decrease

### First Mile Efficiency
- **Description**: Average distance to pickup point
- **Formula**: `Total first mile distance / Total orders`
comment: check showing zero
- **Target**: Decrease

### Last Mile Efficiency
- **Description**: Average distance from pickup to dropoff
- **Formula**: `Total last mile distance / Total orders`
comment: check zero
- **Target**: Monitor

### Total Distance Per Order
- **Description**: Average total distance per completed order
- **Formula**: `Total distance / Total completed orders`
- **Target**: Decrease

### Total Distance Per Rider
- **Description**: Average total kilometers traveled per rider
- **Formula**: `Total distance / Total riders`
- **Target**: Optimize

### Empty Miles Percentage
- **Description**: Average percentage of each rider's distance that is empty miles
- **Formula**: Average of `(Empty miles / Total miles) × 100%` per rider
- **Target**: Decrease

### Repositioning Distance
- **Description**: Distance traveled for strategic repositioning
- **Formula**: Sum of all repositioning movements
- **Target**: Monitor efficiency

## Financial Metrics

### Rider Earnings Per Hour
- **Description**: Average earnings per hour per rider
- **Formula**: `Total rider earnings / Total rider hours`
- **Target**: 20% increase

### Earnings Per Order
- **Description**: Average earnings per order
- **Formula**: `Total rider earnings / Total completed orders`
- **Target**: Monitor

### Earnings Per Kilometer
- **Description**: Average earnings per kilometer traveled
- **Formula**: `Total rider earnings / Total kilometers`
- **Target**: Increase

### Cost Efficiency
- **Description**: Earnings per order relative to distance
- **Formula**: `Earnings per order / Total distance per order`
- **Target**: Increase

### Platform Earnings Comparison
- **Description**: Earnings breakdown by platform
- **Formula**: Average earnings per platform
- **Target**: Identify opportunities

## Service Level Metrics

### Pickup SLA Performance
- **Description**: Percentage of orders picked up within SLA time
- **Formula**: `Orders within pickup SLA / Total orders × 100%`
- **Target**: Maintain or improve

### Delivery SLA Performance
- **Description**: Percentage of orders delivered within SLA time
- **Formula**: `Orders within delivery SLA / Total orders × 100%`
- **Target**: Maintain or improve

### Average Pickup Wait Time
- **Description**: Average time restaurant/store waits for rider pickup
- **Formula**: `Sum of all pickup wait times / Total orders`
- **Target**: Decrease

### Average Delivery Time
- **Description**: Average time from order creation to delivery
- **Formula**: `Sum of all delivery times / Total orders`
- **Target**: Maintain or improve

### Order Acceptance Rate
- **Description**: Percentage of orders accepted by riders
- **Formula**: `Orders accepted / Orders assigned × 100%`
- **Target**: Maintain or improve

## Darkstore Metrics

### Darkstore Coverage
- **Description**: Average number of riders covering each darkstore
- **Formula**: `Sum of riders at darkstores / Number of darkstores`
- **Target**: Optimize

### Darkstore Queue Length
- **Description**: Average number of riders in queue at darkstores
- **Formula**: `Sum of queue lengths / Number of darkstores`
- **Target**: Optimize

### Darkstore Wait Time
- **Description**: Average time riders spend waiting at darkstores
- **Formula**: `Sum of wait times / Number of darkstore visits`
- **Target**: Decrease

### Darkstore Order Fulfillment
- **Description**: Percentage of QC orders fulfilled by riders at darkstores
- **Formula**: `QC orders fulfilled / Total QC orders × 100%`
- **Target**: 100%

## Prediction Metrics

### Hotspot Prediction Accuracy
- **Description**: Accuracy of predicted vs. actual hotspots
- **Formula**: `Orders within 500m of predicted hotspot / Total orders × 100%`
- **Target**: Increase

### Rider Positioning Efficiency
- **Description**: Effectiveness of rider positioning near demand
- **Formula**: `Orders with nearby riders / Total orders × 100%`
- **Target**: Increase

### Demand Forecast Accuracy
- **Description**: Accuracy of demand forecasting by time and location
- **Formula**: Error between predicted and actual demand
- **Target**: Decrease

## Order Metrics

### Order Inflow Rate
- **Description**: Number of orders per hour
- **Formula**: Order count per hour window
- **Target**: Monitor
- **Graph**: Time series data

### Active Orders
- **Description**: Number of active orders in the system
- **Formula**: Count of orders in non-terminal states
- **Target**: Monitor
- **Graph**: Time series data

### Order Density Heatmap
- **Description**: Heatmap of order density
- **Formula**: Spatial distribution of orders
- **Target**: Monitor
- **Visualization**: Heatmap

### Rider Supply Heatmap
- **Description**: Heatmap of rider supply
- **Formula**: Spatial distribution of riders
- **Target**: Optimize distribution
- **Visualization**: Heatmap

## Time Metrics

### Order Creation to Assignment
- **Description**: Time from order creation to rider assignment
- **Formula**: `Assignment timestamp - Creation timestamp`
- **Target**: Decrease
- **Graph**: Time series data

### First Mile Time
- **Description**: Time taken to reach pickup location
- **Formula**: `Pickup timestamp - Assignment timestamp`
- **Target**: Decrease
- **Graph**: Time series data

### Pickup Wait Time
- **Description**: Time spent waiting at pickup location
- **Formula**: `Pickup completed timestamp - Pickup arrival timestamp`
- **Target**: Decrease
- **Graph**: Time series data

### Last Mile Time
- **Description**: Time taken to reach dropoff location
- **Formula**: `Dropoff timestamp - Pickup completed timestamp`
- **Target**: Monitor
- **Graph**: Time series data

### Final Mile Drop Time
- **Description**: Final mile drop time
- **Formula**: `Completion timestamp - Dropoff arrival timestamp`
- **Target**: Decrease
- **Graph**: Time series data

### Wait Until Reposition or Assignment
- **Description**: Wait time until reposition or order assignment
- **Formula**: `Next activity timestamp - Last activity completed timestamp`
- **Target**: Decrease
- **Graph**: Time series data

### Wait Time Between Orders
- **Description**: Average wait time between orders
- **Formula**: `New order assignment timestamp - Previous order completion timestamp`
- **Target**: Decrease
- **Graph**: Time series data

### Average Rider Idle Time
- **Description**: Average total rider idle time (hh:mm)
- **Formula**: `Sum of rider idle times / Total riders`
- **Target**: Decrease
- **Graph**: Time series data

## Distance Metrics

### Distance to Nearest Rider
- **Description**: Distance to nearest rider at pickup
- **Formula**: Minimum distance from pickup to available riders
- **Target**: Decrease
- **Graph**: Time series data

### Duration to Nearest Rider
- **Description**: Duration to nearest rider at pickup
- **Formula**: Travel time for nearest rider to reach pickup
- **Target**: Decrease
- **Graph**: Time series data

### Average Rider First Mile
- **Description**: Average rider total first mile
- **Formula**: `Sum of all rider first miles / Total riders`
- **Target**: Optimize

### Average Rider Last Mile
- **Description**: Average rider total last mile
- **Formula**: `Sum of all rider last miles / Total riders`
- **Target**: Monitor

### Average Rider Empty Mile
- **Description**: Average rider total empty mile
- **Formula**: `Sum of all rider empty miles / Total riders`
- **Target**: Decrease

### Average Rider Total Distance
- **Description**: Average rider total distance
- **Formula**: `Sum of all rider distances / Total riders`
- **Target**: Optimize

## Rider Metrics

### Idle vs Occupied Percentage
- **Description**: Idle vs occupied rider percentage
- **Formula**: `Idle riders / Total riders` vs `Occupied riders / Total riders`
- **Target**: Increase occupancy
- **Graph**: Time series data

### Riders Spawned Per Hour
- **Description**: Number of new riders created per hour
- **Formula**: Count of riders created in each hour window
- **Target**: Optimize
- **Graph**: Time series data

### Riders Logged Off Per Hour
- **Description**: Number of riders logged off in an hour
- **Formula**: Count of riders that became inactive in each hour window
- **Target**: Monitor
- **Graph**: Time series data

### Active Full-Time Riders Per Hour
- **Description**: Active full time riders per hour
- **Formula**: Count of active full-time riders in each hour window
- **Target**: Optimize
- **Graph**: Time series data

### Active Part-Time Riders Per Hour
- **Description**: Active part time riders per hour
- **Formula**: Count of active part-time riders in each hour window
- **Target**: Optimize
- **Graph**: Time series data

### Total Full-Time Riders
- **Description**: Total full time riders created
- **Formula**: Cumulative count of full-time riders
- **Target**: Monitor

### Total Part-Time Riders
- **Description**: Total part time riders created
- **Formula**: Cumulative count of part-time riders
- **Target**: Monitor

## Earnings Metrics

### Earnings Per Hour Per Rider
- **Description**: Average earnings per hour per rider
- **Formula**: `Total rider earnings / Total hours / Total riders`
- **Target**: Increase
- **Graph**: Time series data

### Earnings Per Day Per Rider
- **Description**: Average earnings per day per rider
- **Formula**: `Total rider earnings / Days / Total riders`
- **Target**: Increase

### Earnings Per KM (All)
- **Description**: Average earnings per km (all kilometers)
- **Formula**: `Total rider earnings / Total kilometers`
- **Target**: Increase
- **Graph**: Time series data

### Earnings Per KM (FM+LM)
- **Description**: Average earnings per km (first mile + last mile only)
- **Formula**: `Total rider earnings / (First mile + Last mile kilometers)`
- **Target**: Increase
- **Graph**: Time series data

## Environmental Metrics

### Total CO2 Emissions
- **Description**: Total CO2 emissions in grams
- **Formula**: `Total distance * CO2 per km factor`
- **Target**: Reduce
- **Graph**: Time series data

### CO2 Per Order
- **Description**: CO2 emissions per completed order
- **Formula**: `Total CO2 emissions / Total completed orders`
- **Target**: Reduce
- **Graph**: Time series data 