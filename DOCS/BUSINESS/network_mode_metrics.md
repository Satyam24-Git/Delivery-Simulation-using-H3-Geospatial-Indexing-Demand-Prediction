# Network Mode Optimization Metrics

## Overview

This document outlines the key metrics we need to track to measure the success of our network mode optimization initiatives. Our primary hypotheses are:

1. **25% reduction in rider count** needed for full order fulfillment
2. **30% reduction in empty miles** per order
3. **20% increase in rider earnings** per hour
4. **Maintained or improved SLA performance** (pickup/delivery times)

All metrics should be tracked at different simulation speeds (1x, 5x, 20x) to confirm speed invariance.

## Core Performance Metrics

### Rider Efficiency Metrics

| Metric | Description | Calculation | Target |
|--------|-------------|-------------|--------|
| Total Rider Count | Number of riders needed to fulfill all orders | Direct count | 25% reduction |
| Rider Utilization Rate | Percentage of time riders are actively handling orders | Active time / Total time × 100% | Increase |
| Orders Per Rider | Average number of orders completed per rider | Total completed orders / Total riders | Increase |
| Rider Time Distribution | Breakdown of rider time spent in different states | % in each state (idle, moving to pickup, waiting, delivering) | Reduce idle time |
| Platform-Specific Rider Count | Number of riders by platform (Zomato, Zepto, etc.) | Direct count per platform | Monitor distribution |

### Distance and Movement Metrics

| Metric | Description | Calculation | Target |
|--------|-------------|-------------|--------|
| Empty Miles Per Order | Distance traveled without an active order | Total empty miles / Total orders | 30% reduction |
| Empty Miles Per Rider | Average empty distance traveled per rider | Total empty miles / Total riders | Decrease |
| First Mile Efficiency | Average distance to pickup point | Total first mile distance / Total orders | Decrease |
| Last Mile Efficiency | Average distance from pickup to dropoff | Total last mile distance / Total orders | Monitor |
| Total Distance Per Order | Average total distance per completed order | Total distance / Total completed orders | Decrease |
| Empty Miles Percentage | Percentage of total distance that is empty miles | Empty miles / Total miles × 100% | Decrease |
| Repositioning Distance | Distance traveled for strategic repositioning | Total repositioning distance | Monitor efficiency |

### Financial Metrics

| Metric | Description | Calculation | Target |
|--------|-------------|-------------|--------|
| Rider Earnings Per Hour | Average earnings per hour per rider | Total rider earnings / Total rider hours | 20% increase |
| Earnings Per Order | Average earnings per order | Total rider earnings / Total completed orders | Monitor |
| Earnings Per Kilometer | Average earnings per kilometer traveled | Total rider earnings / Total kilometers | Increase |
| Cost Efficiency | Earnings per order relative to distance | Earnings per order / Total distance per order | Increase |
| Platform Earnings Comparison | Earnings breakdown by platform | Average earnings per platform | Identify opportunities |

### Service Level Metrics

| Metric | Description | Calculation | Target |
|--------|-------------|-------------|--------|
| Pickup SLA Performance | Percentage of orders picked up within SLA time | Orders within pickup SLA / Total orders × 100% | Maintain or improve |
| Delivery SLA Performance | Percentage of orders delivered within SLA time | Orders within delivery SLA / Total orders × 100% | Maintain or improve |
| Average Pickup Wait Time | Average time restaurant/store waits for rider pickup | Sum of all pickup wait times / Total orders | Decrease |
| Average Delivery Time | Average time from order creation to delivery | Sum of all delivery times / Total orders | Maintain or improve |
| Order Acceptance Rate | Percentage of orders accepted by riders | Orders accepted / Orders assigned × 100% | Maintain or improve |

### Darkstore-Specific Metrics

| Metric | Description | Calculation | Target |
|--------|-------------|-------------|--------|
| Darkstore Coverage | Average number of riders covering each darkstore | Sum of riders at darkstores / Number of darkstores | Optimize |
| Darkstore Queue Length | Average number of riders in queue at darkstores | Sum of queue lengths / Number of darkstores | Optimize |
| Darkstore Wait Time | Average time riders spend waiting at darkstores | Sum of wait times / Number of darkstore visits | Decrease |
| Darkstore Order Fulfillment | Percentage of QC orders fulfilled by riders at darkstores | QC orders fulfilled / Total QC orders × 100% | 100% |

### Prediction Accuracy Metrics

| Metric | Description | Calculation | Target |
|--------|-------------|-------------|--------|
| Hotspot Prediction Accuracy | Accuracy of predicted vs. actual hotspots | Orders within 500m of predicted hotspot / Total orders × 100% | Increase |
| Rider Positioning Efficiency | Effectiveness of rider positioning near demand | Orders with nearby riders / Total orders × 100% | Increase |
| Demand Forecast Accuracy | Accuracy of demand forecasting by time and location | Error between predicted and actual demand | Decrease |

## Comparative Analysis Metrics

### A/B Testing Comparison

| Metric | Description | Calculation | Visualization |
|--------|-------------|-------------|---------------|
| Mode Comparison | Side-by-side comparison of network vs. fleet mode | Direct comparison of all key metrics | Bar charts showing % difference |
| Optimization Phase Impact | Impact of each optimization phase on key metrics | Before vs. after measurements | Line charts showing progression |
| Simulation Speed Invariance | Consistency of metrics across simulation speeds | Standard deviation of metrics across speeds | Heat map of variance |

### Time-Based Comparison

| Metric | Description | Calculation | Visualization |
|--------|-------------|-------------|---------------|
| Peak vs. Off-Peak Performance | Comparison of metrics during different demand periods | Metrics segmented by time of day | Line charts with time on x-axis |
| Day-of-Week Patterns | Performance patterns by day of the week | Metrics segmented by day | Bar charts grouped by day |
| Trend Analysis | Long-term trends in key metrics | Rolling averages of core metrics | Line charts with trend lines |

## Implementation Priorities

1. **Core operational metrics** (rider count, empty miles, earnings per hour)
2. **Movement efficiency metrics** (distance breakdowns, repositioning efficiency)
3. **Service level metrics** (SLA performance, pickup/delivery times)
4. **Darkstore-specific metrics** (coverage, queue optimization)
5. **Prediction accuracy metrics** (hotspot prediction, positioning efficiency)

## Dashboard Views

The metrics should be organized into several dashboard views:

1. **Executive Summary** - Core KPIs and hypothesis verification
2. **Rider Efficiency** - Detailed rider utilization and assignment metrics
3. **Distance & Movement** - Comprehensive breakdown of movement efficiency
4. **Financial Performance** - Earnings and cost metrics
5. **Service Level** - SLA and customer experience metrics
6. **Platform Comparison** - Metrics broken down by platform
7. **Simulation Parameters** - Speed consistency verification and parameters 