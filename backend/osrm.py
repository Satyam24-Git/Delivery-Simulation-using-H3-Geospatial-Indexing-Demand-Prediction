# osrm.py

import logging
import json
import requests
import h3
import math
from .utils import radians, sin, cos, sqrt, atan2
from .delivery_state import delivery_state
from .darkstore import DARK_STORES
import traceback
import sys
from .earnings import estimate_order_earnings  # Import from the new module

logger = logging.getLogger(__name__)

def check_osrm_server():
    """Check if OSRM server is running."""
    try:
        response = requests.get(
            'http://localhost:5000/route/v1/driving/73.856744,18.516726;73.856744,18.516726',
            timeout=0.5
        )
        return response.status_code == 200
    except Exception as e:
        logger.error(f"Error checking OSRM server: {e}")
        return False

def get_route(start_lat, start_lng, end_lat, end_lng):
    """Get route between two points using OSRM."""
    try:
        url = (f"http://localhost:5000/route/v1/driving/"
               f"{start_lng},{start_lat};{end_lng},{end_lat}?geometries=geojson")
        response = requests.get(url)
        if response.status_code == 200:
            data = response.json()
            if data.get('code') == 'Ok' and data.get('routes'):
                route = data['routes'][0]
                coordinates = [[coord[1], coord[0]] for coord in route['geometry']['coordinates']]
                
                # Get the raw duration from OSRM
                raw_duration = route.get('duration', 0)
                
                # Apply Pune-specific OSRM_SPEED_CORRECTION to the duration
                # This accounts for Pune traffic patterns being different from OSRM's default model
                from .utils import OSRM_SPEED_CORRECTION
                adjusted_duration = raw_duration / OSRM_SPEED_CORRECTION
                
                logger.debug(f"OSRM route: raw_duration={raw_duration}s, adjusted_duration={adjusted_duration}s, " 
                             f"distance={route.get('distance', 0)/1000:.2f}km, correction_factor={OSRM_SPEED_CORRECTION}")
                
                return {
                    'coordinates': coordinates,
                    'duration': adjusted_duration,  # Pune-specific adjusted duration
                    'distance': route.get('distance', 0)
                }
        return None
    except Exception as e:
        logger.error(f"Error getting route: {e}")
        return None

def get_osrm_table(origins, destination):
    """Get travel durations and distances from multiple origins to a single destination using OSRM table."""
    try:
        coords = [f"{lon},{lat}" for (lat, lon) in origins]
        coords.append(f"{destination[1]},{destination[0]}")
        # Add annotations=duration,distance to get both durations and distances
        url = f"http://localhost:5000/table/v1/driving/{';'.join(coords)}?annotations=duration,distance"
        response = requests.get(url)
        if response.status_code == 200:
            data = response.json()
            if data.get('code') == 'Ok':
                return {
                    'durations': data.get('durations', []),
                    'distances': data.get('distances', [])
                }
        return None
    except Exception as e:
        logger.error(f"Error getting OSRM table: {e}")
        return None

def find_nearest_rider(pickup_lat, pickup_lon,
                       max_distance=9.0, min_distance=0.0,
                       order_platform=None, platform_limited=True):
    """Find the nearest available rider using H3 grid and OSRM table."""
    from .utils import calculate_distance
    
    # Enhanced debugging: Detect environment
    is_headless = 'run_headless_simulation' in sys.argv[0] if len(sys.argv) > 0 else False
    env_type = "HEADLESS" if is_headless else "FRONTEND"
    
    try:
        pickup_lat = float(pickup_lat)
        pickup_lon = float(pickup_lon)
        max_distance = float(max_distance)
        min_distance = float(min_distance)

        # Normalize platform name if it's swiggyinstamart
        if order_platform and order_platform.lower() == 'swiggyinstamart':
            order_platform = 'instamart'

        is_network_mode = delivery_state.simulation_mode == "network"
        is_quick_commerce = order_platform and order_platform.lower() in ['zepto', 'blinkit', 'instamart', 'swiggyinstamart', 'quick_commerce']

        # In network mode, ignore platform restrictions
        if is_network_mode:
            platform_limited = False
            
        # Log search parameters for debugging
        search_params = {
            'env_type': env_type,
            'pickup_lat': pickup_lat,
            'pickup_lon': pickup_lon,
            'max_distance': max_distance,
            'min_distance': min_distance,
            'order_platform': order_platform,
            'platform_limited': platform_limited,
            'is_network_mode': is_network_mode,
            'is_quick_commerce': is_quick_commerce,
            'sim_time': delivery_state.env.now if delivery_state.env else 0,
            'rider_count': len(delivery_state.riders)
        }
        logger.debug(f"BASE_RIDER_SEARCH: {json.dumps(search_params)}")

        pickup_hex = h3.latlng_to_cell(pickup_lat, pickup_lon, 8)
        # Get neighbor hexes - increasing to k-ring of 2 for network mode (was 1)
        k_distance = 2 if is_network_mode else 1
        neighbor_hexes = h3.grid_disk(pickup_hex, k_distance)

        # Use a first pass to find pre-eligible riders with straight-line distance
        # This reduces the number of OSRM API calls needed
        pre_eligible_riders = []
        
        # Set first pass max distance higher for network mode to consider more riders
        # Increased to 5.0km to reduce rider creation and improve utilization
        first_pass_max_distance = 5.0 if is_network_mode else 2.0  # km
        
        # Additional distance limit for QC orders
        if is_quick_commerce:
            if is_network_mode:
                # For network mode QC, we need a larger catchment area 
                # Increased to 3.6km (20% increase from 3.0km) to reduce rider creation
                first_pass_max_distance = 3.6  # Increased from 3.0
            else:
                # For fleet mode QC, use a tighter limit
                first_pass_max_distance = 1.0
        
        for rid, r in delivery_state.riders.items():
            if r['status'] not in ['available', 'waiting']:
                continue
                
            if platform_limited and r.get('platform') != order_platform:
                continue

            # Special handling for fleet mode quick commerce
            if not is_network_mode and is_quick_commerce:
                if not r.get('is_qc_rider') or not r.get('locked_darkstore'):
                    continue
                    
            d = calculate_distance(r['current_lat'], r['current_lon'], pickup_lat, pickup_lon)
            if d <= first_pass_max_distance:
                pre_eligible_riders.append((rid, r, d))
        
        # If we have eligible riders in the first pass, use OSRM table to get actual road distances
        eligible_riders = []
        
        # For quick commerce in network mode, first try to find riders very close to store
        if is_network_mode and is_quick_commerce:
            # First attempt very close riders (within 0.5km)
            very_close_riders = []
            for rid, r, d in pre_eligible_riders:
                if d <= 0.5:  # 500m
                    # Calculate score with very high weight on distance
                    final_score = 1.0 - (d / 0.5)  # Normalize to 0-1
                    very_close_riders.append((rid, r, d, final_score))
                    
            if very_close_riders:
                # Sort by score and return the best rider
                very_close_riders.sort(key=lambda x: x[3], reverse=True)
                best_rider = very_close_riders[0]
                logger.info(f"Selected very close rider {best_rider[0]} with score {best_rider[3]:.2f} at distance {best_rider[2]:.2f}km")
                return best_rider[0], best_rider[2]
        
        # If we didn't find any very close riders, proceed with normal selection
        if len(pre_eligible_riders) > 0:
            # For network mode with non-QC orders, put much higher emphasis on distance 
            # to reduce empty miles
            if is_network_mode and not is_quick_commerce:
                # Calculate score primarily based on distance
                for rid, r, d in pre_eligible_riders:
                    # Normalize distance to score (0-1 range, higher is better)
                    distance_score = 1.0 - (d / first_pass_max_distance)
                    
                    # Factor in rider's current empty mile percentage
                    empty_mile_pct = r.get('empty_mile_percentage', 0)
                    
                    # Calculate experience score (0-1)
                    orders_completed = 0
                    if rid in delivery_state.metrics['rider_stats']:
                        orders_completed = delivery_state.metrics['rider_stats'][rid].get('orders_completed', 0)
                    experience_score = min(1.0, orders_completed / 20.0)  # Cap at 20 orders
                    
                    # Calculate final score with very high weight on distance
                    # and some penalty for riders with high empty mile percentage
                    # This helps reduce overall empty miles by selecting riders with better utilization
                    empty_mile_factor = 1.0 - (empty_mile_pct / 100.0) if empty_mile_pct > 0 else 1.0
                    
                    # Final score formula optimized to reduce empty miles:
                    # - 75% weight on distance (closer = better)
                    # - 10% weight on experience (more experienced = better)
                    # - 15% weight on empty mile factor (lower empty mile % = better) - increased to reduce empty miles
                    final_score = (distance_score * 0.75) + (experience_score * 0.10) + (empty_mile_factor * 0.15)
                    
                    eligible_riders.append((rid, r, d, final_score))
            
            # For network mode QC orders, prioritize darkstore riders but with distance consideration
            elif is_network_mode and is_quick_commerce:
                # Get darkstore ID if this is a darkstore order
                darkstore_id = None
                for store_id, store in DARK_STORES.items():
                    if (abs(store['lat'] - pickup_lat) < 0.001 and 
                        abs(store['lng'] - pickup_lon) < 0.001):
                        darkstore_id = store_id
                        break
                
                for rid, r, d in pre_eligible_riders:
                    # Normalize distance to score (0-1 range, higher is better)
                    distance_score = 1.0 - (d / first_pass_max_distance)
                    
                    # Calculate experience score
                    orders_completed = 0
                    if rid in delivery_state.metrics['rider_stats']:
                        orders_completed = delivery_state.metrics['rider_stats'][rid].get('orders_completed', 0)
                    experience_score = min(1.0, orders_completed / 20.0)
                    
                    # Check if rider is at the darkstore
                    is_at_darkstore = False
                    darkstore_distance = 99999
                    
                    if darkstore_id:
                        # Check if rider is locked to this darkstore
                        is_at_darkstore = (r.get('locked_darkstore') == darkstore_id)
                        
                        # Calculate distance to darkstore
                        if darkstore_id in DARK_STORES:
                            store = DARK_STORES[darkstore_id]
                            darkstore_distance = calculate_distance(
                                r['current_lat'], r['current_lon'],
                                store['lat'], store['lng']
                            )
                    
                    # Network mode specific scoring
                    if is_at_darkstore:
                        distance_score *= 1.5  # Bonus for darkstore proximity
                    elif darkstore_distance > 0.5:  # More than 500m from darkstore
                        distance_score *= 0.7  # Penalty for being far from darkstore
                    
                    # Prefer riders who haven't had orders recently
                    idle_bonus = 0.2 if not r.get('last_order_time') else 0
                    
                    # Factor in rider's current empty mile percentage to reduce empty miles
                    empty_mile_pct = r.get('empty_mile_percentage', 0)
                    empty_mile_factor = 1.0 - (empty_mile_pct / 100.0) if empty_mile_pct > 0 else 1.0
                    
                    # Calculate final score optimized to reduce empty miles:
                    # - 70% weight on distance (closer = better)
                    # - 10% weight on experience (more experienced = better)
                    # - 10% weight on empty mile factor (lower empty mile % = better)
                    # - 10% weight on idle bonus (idle riders = better)
                    final_score = (distance_score * 0.70) + (experience_score * 0.10) + (empty_mile_factor * 0.10) + (idle_bonus * 0.10)
                    
                    eligible_riders.append((rid, r, d, final_score))
            
            else:
                # Standard scoring for fleet mode
                for rid, r, d in pre_eligible_riders:
                    # Normalize distance to score (0-1 range, higher is better)
                    distance_score = 1.0 - (d / first_pass_max_distance)
                    
                    # Calculate experience score
                    orders_completed = 0
                    if rid in delivery_state.metrics['rider_stats']:
                        orders_completed = delivery_state.metrics['rider_stats'][rid].get('orders_completed', 0)
                    experience_score = min(1.0, orders_completed / 20.0)
                    
                    # Calculate final score with balanced weights
                    final_score = (distance_score * 0.7) + (experience_score * 0.3)
                    
                    eligible_riders.append((rid, r, d, final_score))

        # Sort eligible riders by score (highest score first)
        eligible_riders.sort(key=lambda x: x[3], reverse=True)
        
        if eligible_riders:
            best_rider = eligible_riders[0]
            logger.info(f"Selected rider {best_rider[0]} with score {best_rider[3]:.2f} at distance {best_rider[2]:.2f}km")
            
            # Log the final selection result
            result = {
                'env_type': env_type,
                'pickup_lat': pickup_lat,
                'pickup_lon': pickup_lon,
                'rider_id': best_rider[0],
                'score': best_rider[3],
                'distance': best_rider[2],
                'platform': best_rider[1].get('platform'),
                'order_platform': order_platform,
                'num_eligible': len(eligible_riders),
                'sim_time': delivery_state.env.now if delivery_state.env else 0
            }
            logger.debug(f"BASE_RIDER_SELECTED: {json.dumps(result)}")
            
            return best_rider[0], best_rider[2]

        return None, None

    except Exception as e:
        logger.error(f"Error finding nearest rider: {e}")
        logger.error(traceback.format_exc())
        return None, None

def calculate_distance(lat1, lon1, lat2, lon2):
    """Haversine distance in kilometers."""
    from .utils import calculate_distance as cdist
    return cdist(lat1, lon1, lat2, lon2)

# ============= GRAVITY-BASED ASSIGNMENT SYSTEM =============

def gravity_based_assignment(pickup_lat, pickup_lon, dropoff_lat, dropoff_lon, 
                            order_id, order_platform=None, platform_limited=True):
    """
    Gravity-based assignment algorithm that considers multiple factors beyond distance.
    
    Args:
        pickup_lat: Pickup latitude
        pickup_lon: Pickup longitude
        dropoff_lat: Dropoff latitude
        dropoff_lon: Dropoff longitude
        order_id: Order ID
        order_platform: Platform of the order (e.g., 'quick_commerce', 'food')
        platform_limited: Whether to limit riders by platform
        
    Returns:
        Tuple of (rider_id, distance) or (None, None) if no suitable rider found
    """
    try:
        pickup_lat = float(pickup_lat)
        pickup_lon = float(pickup_lon)
        dropoff_lat = float(dropoff_lat)
        dropoff_lon = float(dropoff_lon)
        
        # Normalize platform name if it's swiggyinstamart
        if order_platform and order_platform.lower() == 'swiggyinstamart':
            order_platform = 'instamart'
            
        is_network_mode = delivery_state.simulation_mode == "network"
        is_quick_commerce = order_platform and order_platform.lower() in ['zepto', 'blinkit', 'instamart', 'swiggyinstamart', 'quick_commerce']
        
        # In network mode, ignore platform restrictions
        if is_network_mode:
            platform_limited = False
            
        # Set max distance based on order type - OPTIMIZED FOR RIDER REDUCTION AND EMPTY MILES
        if is_quick_commerce:
            if is_network_mode:
                max_distance = 2.4  # Increased by 20% from 2.0km to 2.4km to reduce rider creation
            else:
                max_distance = 0.2  # Maintained at 0.2km for fleet mode QC
        else:
            # Increased by 20% from 5.0km to 6.0km to reduce rider creation and improve utilization
            max_distance = 6.0  # Increased limit at 6.0km for non-QC orders
            # Log the max distance being used
            logger.info(f"Setting max_distance={max_distance}km for food order {order_id} in {delivery_state.simulation_mode} mode")
            
        # First pass: collect all eligible riders with a slightly expanded radius to account for road distance
        # No multiplier to ensure strict straight-line filtering
        first_pass_multiplier = 1.0
        first_pass_max_distance = max_distance * first_pass_multiplier
        
        pre_eligible_riders = []
        total_available_riders = 0
        
        for rid, r in delivery_state.riders.items():
            if r['status'] not in ['available', 'waiting']:
                continue
                
            # Count total available riders before filtering
            total_available_riders += 1
                
            if platform_limited and r.get('platform') != order_platform:
                continue
                
            # Special handling for fleet mode quick commerce
            if not is_network_mode and is_quick_commerce:
                if not r.get('is_qc_rider') or not r.get('locked_darkstore'):
                    continue
                    
            # Calculate distance to pickup
            distance_to_pickup = calculate_distance(
                r['current_lat'], r['current_lon'], 
                pickup_lat, pickup_lon
            )
            
            # First pass filter - strictly enforce the distance limit
            if distance_to_pickup <= first_pass_max_distance:
                pre_eligible_riders.append((rid, r, distance_to_pickup))
            else:
                # Only log riders that are outside the range
                logger.debug(f"Excluded rider {rid} at distance {distance_to_pickup:.2f}km > {first_pass_max_distance:.2f}km for order {order_id}")
                
        # Log rider availability information
        logger.info(f"Found {len(pre_eligible_riders)} pre-eligible riders out of {total_available_riders} available riders within {first_pass_max_distance:.2f}km")
        
        # Second pass: apply OSRM distance check for food orders in network mode
        eligible_riders = []
        if pre_eligible_riders and not is_quick_commerce and is_network_mode:
            # Check if OSRM server is available
            use_osrm = check_osrm_server()
            
            if use_osrm:
                logger.info(f"Using OSRM table for gravity assignment - verifying road distances for {len(pre_eligible_riders)} pre-eligible riders")
                
                # Prepare origin coordinates for OSRM table
                origins = [(r[1]['current_lat'], r[1]['current_lon']) for r in pre_eligible_riders]
                destination = (pickup_lat, pickup_lon)
                
                # Get durations AND distances from OSRM
                result = get_osrm_table(origins, destination)
                
                # ENHANCED DEBUGGING: Log the entire OSRM response structure
                if result:
                    logger.debug(f"OSRM response received with {len(result.get('distances', []))} distances")
                
                if result and 'distances' in result and len(result['distances']) > 0:
                    # Track excluded riders
                    road_distance_excluded = 0
                    
                    # Process OSRM results using ACTUAL distances instead of estimated ones
                    for i, (rid, r, straight_line_dist) in enumerate(pre_eligible_riders):
                        if i < len(result['distances']) and len(result['distances'][i]) > 1:
                            # Get actual road distance from the distance matrix
                            road_distance_m = result['distances'][i][1]
                            
                            # Convert to kilometers
                            road_distance_km = road_distance_m / 1000.0
                            
                            # STRICT ENFORCEMENT: Skip if road distance exceeds max_distance
                            if road_distance_km + 0.01 >= max_distance:
                                road_distance_excluded += 1
                                continue
                                
                            # Use the actual road distance for calculations
                            eligible_riders.append((rid, r, road_distance_km))
                        else:
                            logger.debug(f"Skipping rider {rid} due to missing OSRM data")
                    
                    # Log exclusion statistics
                    if road_distance_excluded > 0:
                        logger.debug(f"Excluded {road_distance_excluded} riders due to road distance > {max_distance}km limit")
                else:
                    logger.warning("OSRM table returned no distance data for gravity assignment, falling back to straight-line distance")
                    # Fall back to straight-line distance if OSRM fails
                    for rid, r, d in pre_eligible_riders:
                        if d <= max_distance:  # Apply stricter limit when falling back
                            eligible_riders.append((rid, r, d))
            else:
                logger.warning("OSRM server not available for gravity assignment, using straight-line distance")
                # If OSRM is unavailable, use straight-line distance with stricter limit
                for rid, r, d in pre_eligible_riders:
                    if d <= max_distance:  # Apply stricter limit when OSRM is unavailable
                        eligible_riders.append((rid, r, d))
        else:
            # For quick commerce or non-network mode, continue using the existing approach
            for rid, r, d in pre_eligible_riders:
                if d <= max_distance:
                    # Check darkstore proximity for all orders (not just QC)
                    is_at_darkstore = False
                    is_within_200m = False  # New flag for very close proximity
                    darkstore_distance = float('inf')
                    nearest_darkstore = None
                    
                    for store_id, store in DARK_STORES.items():
                        store_dist = calculate_distance(
                            r['current_lat'], r['current_lon'], 
                            store['lat'], store['lng']
                        )
                        if store_dist < darkstore_distance:
                            darkstore_distance = store_dist
                            nearest_darkstore = store_id
                        if store_dist <= 0.1:  # Within 100m of darkstore
                            is_at_darkstore = True
                            is_within_200m = True
                            break
                        elif store_dist <= 0.2:  # Within 200m of darkstore
                            is_within_200m = True
                    
                    # QC riders in fleet mode must be at their assigned darkstore
                    if not is_network_mode and is_quick_commerce and r.get('locked_darkstore') != nearest_darkstore:
                        continue
                        
                    # QC orders in network mode favor riders within 500m of a darkstore
                    if is_network_mode and is_quick_commerce and darkstore_distance > 0.5:
                        continue
                    
                    eligible_riders.append((rid, r, d))
        
        # Calculate scores for all eligible riders considering multiple factors
        scored_riders = []
        for rid, r, distance_to_pickup in eligible_riders:
            try:
                # FACTOR 1: Distance to pickup (0-1 score, higher is better)
                distance_factor = calculate_distance_factor(distance_to_pickup, max_distance)
                
                # FACTOR 2: Estimated pickup time (0-1 score, higher is better)
                # Calculate using average rider speed
                avg_speed = r.get('avg_speed', 15.0)  # Default 15 km/h if not set
                if avg_speed <= 0:
                    avg_speed = 15.0  # Fallback if invalid
                    
                est_pickup_time_minutes = (distance_to_pickup / avg_speed) * 60
                pickup_time_factor = 1.0 / (1.0 + est_pickup_time_minutes/15.0)  # 15 min normalization
                
                # FACTOR 3: Dropoff location quality (based on predicted future orders)
                # Only calculate if we have both current location and dropoff
                future_opportunity_score = score_future_opportunities(
                    dropoff_lat, dropoff_lon, r['current_lat'], r['current_lon']
                )
                
                # FACTOR 4: Potential earnings from this order
                # Estimate the total earnings
                pickup_distance = distance_to_pickup
                delivery_distance = calculate_distance(pickup_lat, pickup_lon, dropoff_lat, dropoff_lon)
                earnings_estimate = estimate_order_earnings(
                    pickup_distance, delivery_distance, order_platform
                )
                
                # Normalize earnings (0-1)
                earnings_factor = min(earnings_estimate / 100.0, 1.0)
                
                # FACTOR 5: Rider experience level (orders completed)
                # Get from rider stats
                rider_stats = delivery_state.metrics['rider_stats'].get(rid, {})
                orders_completed = rider_stats.get('orders_completed', 0)
                experience_factor = min(orders_completed / 10.0, 1.0)  # Cap at 10 orders
                
                # FACTOR 6: Historical order density at dropoff
                historical_density = get_historical_density(dropoff_lat, dropoff_lon, radius_km=1.0)
                
                # FACTOR 7: Whether rider is at a darkstore (for QC orders)
                darkstore_factor = 0.0
                if is_quick_commerce:
                    if is_at_darkstore:
                        darkstore_factor = 0.8  # Strong bonus for being at darkstore
                    elif is_within_200m:
                        darkstore_factor = 0.5  # Medium bonus for being near darkstore
                        
                # Calculate final score with component weights
                # These weights have been fine-tuned through experimentation
                if is_quick_commerce:
                    # For QC orders, prioritize proximity to darkstore and quick pickup
                    final_score = (
                        (distance_factor * 0.30) +          # Distance to pickup - reduced from 0.35
                        (pickup_time_factor * 0.25) +       # Estimated pickup time - reduced from 0.30
                        (darkstore_factor * 0.20) +         # Darkstore proximity - maintained
                        (future_opportunity_score * 0.05) + # Reduced from 0.10
                        (earnings_factor * 0.10) +          # Earnings potential - maintained 
                        (experience_factor * 0.05) +        # Rider experience - reduced from 0.10
                        (historical_density * 0.05)         # Historical density - maintained
                    )
                else:
                    # For food delivery, prioritize experience and pickup time
                    final_score = (
                        (distance_factor * 0.35) +          # Distance to pickup - increased to 0.35
                        (pickup_time_factor * 0.25) +       # Estimated pickup time - maintained
                        (future_opportunity_score * 0.10) + # Future opportunities - maintained
                        (earnings_factor * 0.10) +          # Earnings potential - maintained
                        (experience_factor * 0.15) +        # Rider experience - increased to 0.15
                        (historical_density * 0.05)         # Historical density - maintained
                    )
                
                # Add to scored riders list
                scored_riders.append((rid, distance_to_pickup, final_score))
                
            except Exception as e:
                logger.error(f"Error calculating score for rider {rid}: {e}")
                # Skip this rider due to error
                continue
                
        # Sort by score (highest first)
        scored_riders.sort(key=lambda x: x[2], reverse=True)
        
        # Select the highest scoring rider
        if scored_riders:
            best_rider = scored_riders[0]
            rider_id = best_rider[0]
            distance = best_rider[1]
            score = best_rider[2]
            
            logger.info(f"Gravity assignment selected rider {rider_id} with score {score:.3f} at distance {distance:.2f}km")
            return rider_id, distance
            
        return None, None
        
    except Exception as e:
        logger.error(f"Error in gravity-based assignment: {e}")
        logger.error(traceback.format_exc())
        return None, None

def calculate_distance_factor(distance, max_distance):
    """
    Calculate distance factor with diminishing returns at distance extremes.
    """
    if distance <= 0:
        return 1.0
        
    if distance >= max_distance:
        return 0.0
        
    # Normalize distance to 0-1 range (inverted so closer is better)
    normalized = 1.0 - (distance / max_distance)
    
    # Apply sigmoid-like curve with flatter middle section to allow more distant riders
    factor = 1.0 / (1.0 + math.exp(-8 * (normalized - 0.5)))  # Decreased from -14 to -8 for flatter curve
    
    return factor

def estimate_delivery_time_factor(pickup_distance, delivery_distance, platform, order=None):
    """
    Estimate delivery time and its impact on SLA.
    """
    # Base speed estimates (km/min)
    base_speed = 0.5  # 30 km/h = 0.5 km/min
    
    # Time of day adjustments (simplified)
    current_time = delivery_state.env.now
    hour_of_day = (current_time / 60) % 24
    
    # Enhanced rush hour penalties
    if 8 <= hour_of_day <= 10 or 17 <= hour_of_day <= 19:
        speed_multiplier = 0.65  # Further reduced for more conservative rush hour handling
    else:
        speed_multiplier = 1.0
        
    # Platform-specific time requirements with relaxed SLAs for rider reduction
    sla_targets = {
        'zepto': 15,     # Increased from 10 to 15 to allow further distances
        'blinkit': 15,   # Increased from 10 to 15 to allow further distances
        'instamart': 18, # Increased from 12 to 18 to allow further distances
        'quick_commerce': 15,  # Increased from 10 to 15 to allow further distances
        'swiggy': 30,    # Increased from 22 to 30 to allow further distances
        'zomato': 30,    # Increased from 22 to 30 to allow further distances
        'food': 30       # Increased from 22 to 30 to allow further distances
    }
    
    # Get the appropriate SLA target, default to 30 minutes
    if platform and isinstance(platform, str):
        platform_lower = platform.lower()
        sla_target = sla_targets.get(platform_lower, 30)
    else:
        sla_target = 30
    
    # Calculate estimated pickup time with traffic consideration
    pickup_time = (pickup_distance / base_speed) * (1 / speed_multiplier)
    
    # Reduced pickup processing time for all platforms
    pickup_processing = 1.5 if platform and platform.lower() in ['zepto', 'blinkit', 'instamart'] else 2
    
    # Calculate estimated delivery time with traffic consideration
    delivery_time = (delivery_distance / base_speed) * (1 / speed_multiplier)
    
    # Reduced dropoff time for all platforms
    dropoff_time = 1.0 if platform and platform.lower() in ['zepto', 'blinkit', 'instamart'] else 1.5
    
    # Total estimated time
    total_time = pickup_time + pickup_processing + delivery_time + dropoff_time
    
    # Calculate SLA factor with relaxed buffer for rider reduction
    sla_buffer = 0.9  # Increased from 0.8 to 0.9 to allow more flexibility
    sla_factor = 1.0 - (total_time / (sla_target * sla_buffer))
    sla_factor = max(0.0, min(sla_factor, 1.0))
    
    # Apply gentler penalty curve for exceeding SLA to allow more assignments
    if sla_factor < 0.5:
        sla_factor = sla_factor ** 1.5  # Reduced from cubic (3) to power of 1.5
    
    return sla_factor

def score_future_opportunities(dropoff_lat, dropoff_lon, current_lat, current_lon):
    """
    Score future opportunities based on dropoff location.
    """
    try:
        from .hotspot import hotspot_manager
        
        # Get predicted hotspots
        predicted_hotspots = hotspot_manager.get_predicted_hotspots()
        
        if not predicted_hotspots:
            return 0.5
            
        # Convert dropoff location to H3 hex
        dropoff_hex = h3.latlng_to_cell(dropoff_lat, dropoff_lon, 8)
        
        # Check if dropoff is directly in a hotspot
        if dropoff_hex in predicted_hotspots:
            direct_hotspot_score = predicted_hotspots[dropoff_hex] / 5.0  # Maintained
            direct_hotspot_score = min(direct_hotspot_score, 1.0)
            return direct_hotspot_score
            
        # Calculate proximity to nearby hotspots
        proximity_score = 0.0
        total_weight = 0.0
        
        # Get neighboring hexes with wider radius
        neighbors = h3.grid_disk(dropoff_hex, 5)  # Maintained
        
        for neighbor in neighbors:
            if neighbor in predicted_hotspots:
                # Calculate distance to this hotspot
                neighbor_lat, neighbor_lon = h3.cell_to_latlng(neighbor)
                distance = calculate_distance(dropoff_lat, dropoff_lon, neighbor_lat, neighbor_lon)
                
                # Skip if too far - increased for wider consideration
                if distance > 4.0:  # Maintained
                    continue
                    
                # Weight by inverse distance and hotspot strength
                weight = (1.0 / (distance + 0.02)) * predicted_hotspots[neighbor]  # Maintained
                proximity_score += weight
                total_weight += weight
                
        # Normalize proximity score
        if total_weight > 0:
            proximity_score = proximity_score / (total_weight * 1.0)  # Maintained
            proximity_score = min(proximity_score, 0.8)  # Maintained
        else:
            proximity_score = 0.0
            
        # Calculate direction alignment score with stronger impact
        if current_lat is not None and current_lon is not None:
            current_to_dropoff = calculate_distance(current_lat, current_lon, dropoff_lat, dropoff_lon)
            
            if current_to_dropoff > 0.5:
                direction_score = 0.6  # Maintained
            else:
                direction_score = 0.3  # Maintained
        else:
            direction_score = 0.4  # Maintained
            
        # Add darkstore proximity consideration to future opportunity scoring with stronger emphasis on 200m
        darkstore_opportunity_score = 0.0
        
        # Calculate proximity to nearby darkstores with strong emphasis on close proximity
        for store_id, store in DARK_STORES.items():
            store_distance = calculate_distance(dropoff_lat, dropoff_lon, store['lat'], store['lng'])
            
            # Extremely strong incentive for dropoffs that position riders within 200m of darkstores
            if store_distance <= 0.2:  # Within 200m - new tighter threshold
                darkstore_opportunity_score = 0.7  # Reduced from 1.0 to 0.7 for less aggressive positioning
                break
            elif store_distance <= 0.3:  # Within 300m
                darkstore_opportunity_score = max(darkstore_opportunity_score, 0.5)  # Reduced from 0.8 to 0.5
            elif store_distance <= 0.7:  # Within 700m
                darkstore_opportunity_score = max(darkstore_opportunity_score, 0.3)  # Reduced from 0.5 to 0.3
            elif store_distance <= 1.5:  # Within 1.5km
                darkstore_opportunity_score = max(darkstore_opportunity_score, 0.2)  # Reduced from 0.3 to 0.2
            elif store_distance <= 3.0:  # Within 3km
                darkstore_opportunity_score = max(darkstore_opportunity_score, 0.05)  # Reduced from 0.1 to 0.05
        
        # Combine scores with adjusted weights to less strongly favor darkstore proximity
        final_score = (proximity_score * 0.6) + (direction_score * 0.2) + (darkstore_opportunity_score * 0.2)  # Changed weights from (0.4, 0.1, 0.5) to (0.6, 0.2, 0.2)
        final_score = min(final_score, 1.0)
        
        return final_score
        
    except Exception as e:
        logger.error(f"Error calculating future opportunities: {e}")
        logger.error(traceback.format_exc())
        return 0.5

def get_historical_density(lat, lon, radius_km=1.0):
    """
    Get historical order density around a location.
    
    Args:
        lat: Latitude
        lon: Longitude
        radius_km: Radius in kilometers
        
    Returns:
        Density score (0-1)
    """
    try:
        # This would ideally use historical data from a database
        # For now, we'll use the hotspot manager as a proxy
        from .hotspot import hotspot_manager
        
        # Get current hotspots (which are based on historical patterns)
        current_hotspots = hotspot_manager.get_active_hotspots()
        
        if not current_hotspots:
            return 0.5  # Neutral score if no hotspot data
            
        # Convert location to H3 hex
        location_hex = h3.latlng_to_cell(lat, lon, 8)
        
        # Check if location is directly in a hotspot
        if location_hex in current_hotspots:
            direct_score = current_hotspots[location_hex] / 10.0  # Normalize
            direct_score = min(direct_score, 1.0)  # Cap at 1.0
            return direct_score
            
        # Calculate proximity to nearby hotspots
        proximity_score = 0.0
        total_weight = 0.0
        
        # Get neighboring hexes within radius
        k_ring = max(1, int(radius_km / 0.5))  # Approximate hex size to radius
        neighbors = h3.grid_disk(location_hex, k_ring)
        
        for neighbor in neighbors:
            if neighbor in current_hotspots:
                # Calculate distance to this hotspot
                neighbor_lat, neighbor_lon = h3.cell_to_latlng(neighbor)
                distance = calculate_distance(lat, lon, neighbor_lat, neighbor_lon)
                
                # Skip if outside radius
                if distance > radius_km:
                    continue
                    
                # Weight by inverse distance and hotspot strength
                weight = (1.0 / (distance + 0.1)) * current_hotspots[neighbor]
                proximity_score += weight
                total_weight += weight
                
        # Normalize proximity score
        if total_weight > 0:
            proximity_score = proximity_score / total_weight
            proximity_score = min(proximity_score, 1.0)  # Cap at 1.0
        else:
            proximity_score = 0.0
            
        return proximity_score
        
    except Exception as e:
        logger.error(f"Error calculating historical density: {e}")
        logger.error(traceback.format_exc())
        return 0.5  # Neutral score on error