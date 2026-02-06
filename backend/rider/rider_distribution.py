"""
Rider Distribution Module for Network Mode Optimization

This module implements the optimal rider distribution algorithm for the Network Mode.
It calculates optimal positioning of riders based on predicted hotspots and
implements weighted k-means clustering for rider assignment.
"""

import logging
import math
import numpy as np
import h3
from collections import defaultdict
from typing import List, Dict, Tuple, Any

# Import from backend modules using absolute imports
from ..delivery_state import delivery_state
from ..osrm import calculate_distance

logger = logging.getLogger(__name__)

def calculate_optimal_distribution(predicted_hotspots, available_riders):
    """Calculate optimal distribution of riders across hotspots.
    
    Args:
        predicted_hotspots: Dictionary of hex_id -> predicted order count
        available_riders: List of available rider ids
        
    Returns:
        Dictionary of rider_id -> optimal position (lat, lng)
    """
    if not predicted_hotspots or not available_riders:
        logger.info("No hotspots or available riders for distribution calculation")
        return {}
    
    # Get current positions of all riders
    current_positions = current_rider_positions(available_riders)
    if not current_positions:
        logger.warning("No rider positions available for distribution")
        return {}
    
    return find_nearby_optimal_positions(predicted_hotspots, available_riders, current_positions)

def find_nearby_optimal_positions(predicted_hotspots, available_riders, current_positions):
    """Find optimal positions for riders prioritizing nearby high-demand areas.
    
    This function prioritizes finding good hotspots near each rider's current position
    rather than optimizing globally, to reduce empty miles.
    
    Args:
        predicted_hotspots: Dictionary of hex_id -> predicted order count
        available_riders: List of available rider ids
        current_positions: Dictionary of rider_id -> current position (lat, lng)
        
    Returns:
        Dictionary of rider_id -> optimal position (lat, lng)
    """
    try:
        # Reduce maximum search radius to prevent long empty miles
        MAX_SEARCH_RADIUS = 2.8  # km - reduced from 3.5km to reduce empty miles
        result = {}
        
        if not predicted_hotspots or not available_riders or not current_positions:
            logger.warning("Missing data for finding nearby optimal positions")
            return {}
        
        # Convert hotspots to points with demand and position
        hotspot_points = []
        for hex_id, demand in predicted_hotspots.items():
            try:
                lat, lng = h3.cell_to_latlng(hex_id)
                hotspot_points.append({
                    'hex_id': hex_id,
                    'position': (lat, lng),
                    'demand': demand
                })
            except Exception as e:
                logger.error(f"Error processing hotspot {hex_id}: {e}")
                continue
        
        if not hotspot_points:
            logger.warning("No valid hotspot points found")
            return {}
        
        # Sort hotspots by demand (highest first) for better selection
        hotspot_points.sort(key=lambda x: x['demand'], reverse=True)
        
        # Process each rider individually
        for rider_id in available_riders:
            if rider_id not in current_positions:
                logger.warning(f"No position found for rider {rider_id}")
                continue
            
            current_pos = current_positions[rider_id]
            
            # Get rider object to check empty miles percentage
            rider = None
            try:
                rider = delivery_state.get_rider(rider_id)
            except Exception:
                pass
            
            # Get rider's current empty mile percentage
            empty_mile_pct = 0
            if rider:
                empty_mile_pct = rider.get('empty_mile_percentage', 0)
            
            # Find nearby hotspots within search radius
            nearby_hotspots = []
            for hotspot in hotspot_points:
                distance = calculate_distance(
                    current_pos[0], current_pos[1],
                    hotspot['position'][0], hotspot['position'][1]
                )
                
                # Adjust maximum distance based on empty mile percentage
                # Riders with higher empty mile percentages should move less to reduce empty miles
                adjusted_max_distance = MAX_SEARCH_RADIUS
                if empty_mile_pct > 40:  # If empty miles are already high
                    adjusted_max_distance = MAX_SEARCH_RADIUS * 0.7  # Reduce search radius by 30%
                elif empty_mile_pct > 30:
                    adjusted_max_distance = MAX_SEARCH_RADIUS * 0.8  # Reduce search radius by 20%
                
                if distance <= adjusted_max_distance:
                    # Enhanced scoring function that heavily penalizes distance
                    # Lower distance and higher demand = better score
                    
                    # Distance factor calculation - exponential penalty for distance
                    # This creates a stronger preference for nearby hotspots
                    distance_factor = 1.0 - (distance / adjusted_max_distance)  # 1.0 (closest) to 0.0 (farthest)
                    distance_factor = distance_factor ** 2  # Square to emphasize proximity
                    
                    # If distance is very small (< 500m), give it a boost
                    if distance < 0.5:
                        distance_factor *= 1.2  # 20% boost for very close hotspots
                    
                    # Demand scaling - higher demand gets higher score
                    demand_factor = min(1.0, hotspot['demand'] / 5.0)  # Cap at 5.0 demand
                    
                    # Final score formula prioritizing proximity to minimize empty miles
                    score = (demand_factor * 0.4) + (distance_factor * 0.6)
                    
                    nearby_hotspots.append({
                        'position': hotspot['position'],
                        'distance': distance,
                        'demand': hotspot['demand'],
                        'score': score,
                        'hex_id': hotspot['hex_id']
                    })
            
            # If no nearby hotspots found, continue to next rider
            if not nearby_hotspots:
                logger.info(f"No nearby hotspots found for rider {rider_id}")
                continue
            
            # Sort by score (highest first)
            nearby_hotspots.sort(key=lambda x: x['score'], reverse=True)
            
            # Get the best hotspot
            best_hotspot = nearby_hotspots[0]
            
            # Only reposition if there's meaningful potential benefit
            # The threshold is adjusted based on distance to avoid unnecessary repositioning
            threshold_distance = 1.0  # Base distance threshold of 1km
            min_demand_threshold = 0.5  # Base demand threshold
            
            if best_hotspot['distance'] > threshold_distance:
                # For longer distances, require higher demand to justify the empty miles
                min_demand_threshold = 0.5 + ((best_hotspot['distance'] - threshold_distance) * 0.3)
            
            # Only assign if distance and demand criteria are met
            if best_hotspot['demand'] > min_demand_threshold:
                result[rider_id] = best_hotspot['position']
                logger.info(f"Assigned rider {rider_id} to nearby hotspot at distance {best_hotspot['distance']:.2f}km " +
                           f"with demand {best_hotspot['demand']:.2f} and score {best_hotspot['score']:.2f}")
            else:
                logger.info(f"No significant benefit for rider {rider_id} to move to hotspot with demand {best_hotspot['demand']:.2f} " +
                           f"at distance {best_hotspot['distance']:.2f}km. Staying in place to avoid empty miles.")
        
        return result
    except Exception as e:
        logger.error(f"Error in find_nearby_optimal_positions: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return {}

def distribute_riders_proportionally(weighted_points, available_riders):
    """Distribute riders proportionally across weighted points.
    
    When we have more riders than hotspots, assign multiple riders to hotspots
    based on their weight.
    
    Args:
        weighted_points: List of dictionaries with 'position' and 'weight' keys
        available_riders: List of available rider ids
        
    Returns:
        Dictionary of rider_id -> optimal position (lat, lng)
    """
    total_weight = sum(point['weight'] for point in weighted_points)
    result = {}
    
    if total_weight <= 0:
        logger.warning("Total weight is zero or negative, can't distribute riders")
        # Fallback: distribute riders evenly across points
        points_per_rider = len(weighted_points) / len(available_riders)
        for i, rider_id in enumerate(available_riders):
            point_index = min(int(i * points_per_rider), len(weighted_points) - 1)
            result[rider_id] = weighted_points[point_index]['position']
        return result
    
    # Sort points by weight (highest first)
    sorted_points = sorted(weighted_points, key=lambda x: x['weight'], reverse=True)
    
    # Calculate rider allocation per point
    allocations = []
    remaining_riders = len(available_riders)
    
    for point in sorted_points:
        # Proportion of total weight
        proportion = point['weight'] / total_weight
        
        # Calculate rider allocation, ensuring at least 1 rider per hotspot
        allocation = max(1, math.floor(proportion * len(available_riders)))
        
        # Don't allocate more riders than we have left
        allocation = min(allocation, remaining_riders)
        
        allocations.append({
            'position': point['position'],
            'riders': allocation
        })
        
        remaining_riders -= allocation
        
        if remaining_riders <= 0:
            break
    
    # If we have remaining riders, allocate them to the highest-weighted points
    while remaining_riders > 0:
        for i in range(min(remaining_riders, len(allocations))):
            allocations[i]['riders'] += 1
            remaining_riders -= 1
            
            if remaining_riders <= 0:
                break
    
    # Assign riders to positions
    rider_index = 0
    for allocation in allocations:
        position = allocation['position']
        for _ in range(allocation['riders']):
            if rider_index < len(available_riders):
                result[available_riders[rider_index]] = position
                rider_index += 1
    
    return result

def weighted_kmeans(weighted_points, available_riders, max_iterations=100):
    """Implement weighted k-means clustering for rider positioning.
    
    Args:
        weighted_points: List of dictionaries with 'position' and 'weight' keys
        available_riders: List of available rider ids
        max_iterations: Maximum number of iterations for convergence
        
    Returns:
        Dictionary of rider_id -> optimal position (lat, lng)
    """
    k = len(available_riders)
    
    if k == 0:
        logger.warning("No available riders for weighted k-means")
        return {}
    
    if len(weighted_points) == 0:
        logger.warning("No weighted points for weighted k-means")
        return {}
    
    if len(weighted_points) <= k:
        # If we have fewer or equal points than riders, assign directly
        return assign_riders_directly(weighted_points, available_riders)
    
    # Extract positions and weights
    positions = np.array([point['position'] for point in weighted_points])
    weights = np.array([point['weight'] for point in weighted_points])
    
    # Initialize centroids randomly by selecting k random points
    indices = np.random.choice(len(positions), k, replace=False)
    centroids = positions[indices]
    
    # Run k-means algorithm
    for _ in range(max_iterations):
        # Calculate distances from each point to each centroid
        distances = np.zeros((len(positions), k))
        for i in range(k):
            for j in range(len(positions)):
                distances[j, i] = calculate_distance(
                    positions[j][0], positions[j][1],
                    centroids[i][0], centroids[i][1]
                )
        
        # Assign points to closest centroid
        labels = np.argmin(distances, axis=1)
        
        # Calculate new centroids based on weighted mean of assigned points
        new_centroids = np.zeros_like(centroids)
        for i in range(k):
            mask = (labels == i)
            if np.any(mask):
                # Weighted mean of points assigned to this centroid
                weighted_sum = np.sum(positions[mask] * weights[mask][:, np.newaxis], axis=0)
                total_weight = np.sum(weights[mask])
                if total_weight > 0:
                    new_centroids[i] = weighted_sum / total_weight
                else:
                    new_centroids[i] = centroids[i]  # Keep the old centroid
            else:
                new_centroids[i] = centroids[i]  # Keep the old centroid
        
        # Check for convergence
        if np.allclose(centroids, new_centroids):
            break
            
        centroids = new_centroids
    
    # Assign riders to centroids
    result = {}
    for i, rider_id in enumerate(available_riders):
        if i < len(centroids):
            result[rider_id] = (centroids[i][0], centroids[i][1])
    
    return result

def assign_riders_directly(weighted_points, available_riders):
    """Assign riders directly to points when we have fewer or equal points than riders.
    
    Args:
        weighted_points: List of dictionaries with 'position' and 'weight' keys
        available_riders: List of available rider ids
        
    Returns:
        Dictionary of rider_id -> optimal position (lat, lng)
    """
    result = {}
    
    # Sort points by weight (highest first)
    sorted_points = sorted(weighted_points, key=lambda x: x['weight'], reverse=True)
    
    # Assign one rider to each point, starting with highest weight
    for i, point in enumerate(sorted_points):
        if i < len(available_riders):
            result[available_riders[i]] = point['position']
    
    # If we have remaining riders, loop through points again for additional assignments
    for i in range(len(sorted_points), len(available_riders)):
        index = i % len(sorted_points)
        result[available_riders[i]] = sorted_points[index]['position']
    
    return result

def current_rider_positions(rider_ids=None):
    """Get current positions of available riders.
    
    Args:
        rider_ids: Optional list of rider IDs to filter by. If None, returns all available riders.
    
    Returns:
        Dictionary of rider_id -> (lat, lng)
    """
    positions = {}
    for rider_id, rider in delivery_state.riders.items():
        # If rider_ids is provided, only include riders in that list
        if rider_ids is not None and rider_id not in rider_ids:
            continue
            
        if rider.get('status') == 'available':
            positions[rider_id] = (rider['current_lat'], rider['current_lon'])
    return positions

def calculate_reposition_value(current_positions, target_positions, predicted_demand):
    """Calculate the value of repositioning riders.
    
    Determines whether the benefit of repositioning outweighs the cost
    of empty miles traveled.
    
    Args:
        current_positions: Dictionary of rider_id -> current position (lat, lng)
        target_positions: Dictionary of rider_id -> target position (lat, lng)
        predicted_demand: Dictionary of hex_id -> predicted order count
        
    Returns:
        Dictionary of rider_id -> target position (lat, lng) for riders that should reposition
    """
    # Parameters to tune repositioning behavior
    MAX_REPOSITION_DISTANCE_QC = 9.0  # Keep original distance for QC riders
    MAX_REPOSITION_DISTANCE_FOOD = 3.5  # Stricter limit for food delivery riders
    DEMAND_VALUE_FACTOR = 1.5      # Increased from 1.2 to 1.5 to value demand proximity more
    MIN_BENEFIT_THRESHOLD = 0.05   # Decreased from 0.1 to 0.05 to more easily trigger repositioning
    
    repositioning_decisions = {}
    
    for rider_id, current_pos in current_positions.items():
        if rider_id not in target_positions:
            continue
            
        target_pos = target_positions[rider_id]
        
        # Calculate distance to target position
        distance = calculate_distance(
            current_pos[0], current_pos[1],
            target_pos[0], target_pos[1]
        )
        
        # Determine if this is a food rider or QC rider
        rider = delivery_state.get_rider(rider_id)
        is_qc_rider = rider and (rider.get('is_qc_rider', False) or 
                                (rider.get('platform', '').lower() in ['zepto', 'blinkit', 'instamart']))
        
        # Use appropriate distance limit based on rider type
        max_distance = MAX_REPOSITION_DISTANCE_QC if is_qc_rider else MAX_REPOSITION_DISTANCE_FOOD
        
        # Skip if distance is too large for repositioning
        if distance > max_distance:
            logger.info(f"Rider {rider_id} repositioning rejected: distance {distance:.2f}km exceeds limit of {max_distance:.2f}km")
            continue
        
        # Calculate cost (empty miles)
        cost = distance
        
        # Calculate benefit (proximity to demand)
        benefit = 0
        current_demand_proximity = 0
        target_demand_proximity = 0
        
        # Calculate demand proximity from current and target positions
        for hex_id, demand in predicted_demand.items():
            hex_lat, hex_lng = h3.cell_to_latlng(hex_id)
            
            # Current position proximity to demand
            current_dist = calculate_distance(
                current_pos[0], current_pos[1],
                hex_lat, hex_lng
            )
            if current_dist < 2.0:  # Increased from 1km to 2km for wider coverage
                current_demand_proximity += (2.0 - current_dist) * demand
            
            # Target position proximity to demand
            target_dist = calculate_distance(
                target_pos[0], target_pos[1],
                hex_lat, hex_lng
            )
            if target_dist < 2.0:  # Increased from 1km to 2km for wider coverage
                target_demand_proximity += (2.0 - target_dist) * demand
        
        # Check if rider is in a "dead zone" (remote area with very little demand)
        is_in_dead_zone = current_demand_proximity < 0.5
        
        # Benefit is improvement in demand proximity
        benefit = max(0, target_demand_proximity - current_demand_proximity) * DEMAND_VALUE_FACTOR
        
        # Additional benefit for moving riders out of dead zones
        if is_in_dead_zone:
            benefit += distance * 0.5  # Add extra benefit proportional to distance
        
        # Decide whether to reposition based on benefit/cost ratio
        if cost > 0 and (benefit / cost > MIN_BENEFIT_THRESHOLD or is_in_dead_zone):
            repositioning_decisions[rider_id] = target_pos
            logger.info(
                f"Rider {rider_id} repositioning approved: "
                f"cost={cost:.2f}, benefit={benefit:.2f}, ratio={benefit/cost:.2f}, dead_zone={is_in_dead_zone}"
            )
        else:
            logger.info(
                f"Rider {rider_id} repositioning rejected: "
                f"cost={cost:.2f}, benefit={benefit:.2f}, ratio={benefit/cost if cost > 0 else 0:.2f}, dead_zone={is_in_dead_zone}"
            )
    
    return repositioning_decisions 