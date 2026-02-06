"""
Excel export module for simulation data.

This module provides functionality to export simulation data to Excel files.
"""

import logging
import os
import pandas as pd
from datetime import datetime, timedelta
from io import BytesIO
from .delivery_state import delivery_state
# Import all necessary earnings functions
from .earnings import (
    calculate_actual_order_earnings, 
    get_platform_pricing, 
    check_is_peak_hour,
    check_is_late_night,
    get_surge_amount,
    get_incentives,
    get_payment_rate,
    get_surge_tiers,
    DEFAULT_SURGE_TIERS
)
import numpy as np
# Import DARK_STORES to access darkstore names
from .darkstore import DARK_STORES

# Import platform-specific payment rates
from .earnings import get_payment_rate
HAS_CONFIG_RATES = True

# Check for xlsxwriter, use openpyxl as fallback
EXCEL_ENGINE = 'xlsxwriter'
try:
    import xlsxwriter
except ImportError:
    try:
        import openpyxl
        EXCEL_ENGINE = 'openpyxl'
    except ImportError:
        # If neither xlsxwriter nor openpyxl is available, we'll handle it in generate_excel_export
        pass

logger = logging.getLogger(__name__)

def format_time(minutes_or_seconds, is_seconds=False):
    """
    Format time values to hh:mm:ss format.
    
    Args:
        minutes_or_seconds (float): Time value in minutes or seconds
        is_seconds (bool): True if input is in seconds, False if in minutes
    
    Returns:
        str: Formatted time string in hh:mm:ss format
    """
    if minutes_or_seconds is None:
        return "00:00:00"
    
    try:
        # Ensure we're working with a numeric value
        minutes_or_seconds = float(minutes_or_seconds)
        
        # According to time_model_documentation.md, all simulation time is in seconds
        # So we need to adjust the function to default to assuming seconds, not minutes
        if is_seconds:
            # Input is already in seconds
            seconds = minutes_or_seconds
        else:
            # Convert from minutes to seconds - keeping this for backward compatibility
            # but we should generally be passing is_seconds=True for all SimPy time values
            seconds = minutes_or_seconds * 60
            
        # Apply reasonable bounds for a simulation (max 24 hours)
        MAX_SECONDS_IN_DAY = 86400  # 24 hours * 60 minutes * 60 seconds
        if seconds > MAX_SECONDS_IN_DAY:
            logger.warning(f"Time value exceeds 24 hours: {seconds} seconds. Capping at 24 hours.")
            seconds = MAX_SECONDS_IN_DAY
            
        # Create a timedelta and format it
        td = timedelta(seconds=seconds)
        
        # Format time without days component
        hours, remainder = divmod(int(td.total_seconds()), 3600)
        minutes, seconds = divmod(remainder, 60)
        
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    except (TypeError, ValueError):
        return "00:00:00"

def generate_excel_export():
    """
    Generate an Excel file with simulation data.
    
    Returns:
        BytesIO: Excel file as a bytes buffer
    """
    try:
        # Create a BytesIO buffer to store the Excel file
        excel_buffer = BytesIO()
        
        # Create a pandas ExcelWriter object without float_format parameter
        with pd.ExcelWriter(excel_buffer, engine=EXCEL_ENGINE) as writer:
            # Add sheets to the workbook
            _add_orders_sheet(writer)
            _add_riders_sheet(writer)
            _add_platform_stats_sheet(writer)
            _add_summary_sheet(writer)
            _add_advanced_metrics_sheet(writer)  # Add the advanced metrics sheet
            _add_comparative_sheet(writer)  # New sheet for fleet vs network comparison
            
        # Reset buffer position to the start
        excel_buffer.seek(0)
        
        logger.info("Excel export generated successfully")
        return excel_buffer
    except Exception as e:
        logger.error(f"Error generating Excel export: {e}")
        logger.exception(e)
        # Return an empty buffer in case of error
        return BytesIO()

def _add_orders_sheet(writer):
    """Add orders data sheet to Excel writer."""
    # Convert orders dict to DataFrame
    orders_data = []
    
    for order_id, order in delivery_state.orders.items():
        # Helper function to calculate time difference between two timestamps in minutes
        def calc_time_diff(start_key, end_key, fallback_start=None, fallback_end=None):
            start_time = order.get(start_key)
            if not start_time and fallback_start:
                start_time = order.get(fallback_start)
                
            end_time = order.get(end_key)
            if not end_time and fallback_end:
                end_time = order.get(fallback_end)
                
            if not start_time or not end_time:
                return None
                
            try:
                # Ensure consistent time format
                if isinstance(start_time, str):
                    start_dt = datetime.strptime(start_time, '%Y-%m-%d %H:%M:%S')
                elif isinstance(start_time, datetime):
                    start_dt = start_time
                else:
                    return None
                    
                if isinstance(end_time, str):
                    end_dt = datetime.strptime(end_time, '%Y-%m-%d %H:%M:%S')
                elif isinstance(end_time, datetime):
                    end_dt = end_time
                else:
                    return None
                
                # Calculate time difference in minutes, ensure positive value
                time_diff = (end_dt - start_dt).total_seconds() / 60
                return max(0, time_diff)  # Prevent negative time differences
            except (ValueError, TypeError) as e:
                logger.debug(f"Error calculating time difference for order {order_id} between {start_key} and {end_key}: {e}")
                return None
        
        # Get darkstore name if available
        darkstore_id = order.get('darkstore_id', None)
        darkstore_name = None
        if darkstore_id and darkstore_id in DARK_STORES:
            darkstore_name = DARK_STORES[darkstore_id].get('name', 'Unknown')
        elif darkstore_id:
            darkstore_name = f"Unknown ({darkstore_id})"
        
        # Get more detailed data for each order
        order_data = {
            'order_id': order_id,
            'platform': order.get('platform', 'Unknown'),
            'status': order.get('status', 'Unknown'),
            
            # Order Timeline Events - Complete sequence
            'created_at': order.get('creation_time', order.get('timestamp', 'Unknown')),
            'assigned_at': order.get('assigned_at', None),
            'moving_to_pickup_at': order.get('moving_to_pickup_at', None),
            'arrived_at_pickup_at': order.get('arrived_at_pickup_at', None),
            'pickup_time': order.get('pickup_time', order.get('picked_at', None)),
            'moving_to_dropoff_at': order.get('moving_to_dropoff_at', None),
            'arrived_at_dropoff_at': order.get('arrived_at_dropoff_at', None),
            'delivery_time': order.get('delivery_time', order.get('delivered_at', None)),
            'completion_time': order.get('completion_time', None),
            
            # Order details
            'rider_id': order.get('assigned_to', None),
            'first_mile_distance': order.get('first_mile_distance', 0),
            'last_mile_distance': order.get('last_mile_distance', 0),
            'total_distance': order.get('total_distance', 0),
            'pickup_lat': order.get('pickup', {}).get('lat', 0) if isinstance(order.get('pickup'), dict) else order.get('pickup_lat', 0),
            'pickup_lng': order.get('pickup', {}).get('lng', 0) if isinstance(order.get('pickup'), dict) else order.get('pickup_lng', 0),
            'dropoff_lat': order.get('dropoff', {}).get('lat', 0) if isinstance(order.get('dropoff'), dict) else order.get('dropoff_lat', 0),
            'dropoff_lng': order.get('dropoff', {}).get('lng', 0) if isinstance(order.get('dropoff'), dict) else order.get('dropoff_lng', 0),
            'darkstore_id': darkstore_id,
            'darkstore_name': darkstore_name,
            'qc_mode': order.get('qc_mode', False),
            
            # Order time metrics
            'pickup_wait_time': format_time(order.get('pickup_wait_time', 0), is_seconds=True),
            'time_to_pickup': format_time(order.get('time_to_pickup', 0), is_seconds=True),
            'time_to_delivery': format_time(order.get('time_to_delivery', 0), is_seconds=True),
            'pickup_sla_met': order.get('pickup_sla_met', False),
            'delivery_sla_met': order.get('delivery_sla_met', False),
        }
        
        # Calculate total time
        if order.get('completion_time') and (order.get('creation_time') or order.get('timestamp')):
            try:
                completion_time = datetime.strptime(order.get('completion_time'), '%Y-%m-%d %H:%M:%S')
                creation_time = datetime.strptime(order.get('creation_time', order.get('timestamp')), '%Y-%m-%d %H:%M:%S')
                total_seconds = (completion_time - creation_time).total_seconds()
                order_data['total_time'] = format_time(total_seconds, is_seconds=True)
            except (ValueError, TypeError):
                order_data['total_time'] = "00:00:00"
        else:
            order_data['total_time'] = "00:00:00"
        
        # Order pricing data
        order_data.update({
            'order_value': order.get('order_value', 0),
            'delivery_fee': order.get('delivery_fee', 0),
            'rider_payment': order.get('rider_payment', 0),
        })
        
        # Timeline Interval Metrics (in minutes)
        time_intervals = {
            'creation_to_assignment_mins': calc_time_diff('creation_time', 'assigned_at', 'timestamp'),
            'assignment_to_moving_mins': calc_time_diff('assigned_at', 'moving_to_pickup_at'),
            'first_mile_mins': calc_time_diff('moving_to_pickup_at', 'arrived_at_pickup_at'),
            'pickup_wait_mins': calc_time_diff('arrived_at_pickup_at', 'pickup_time', None, 'picked_at'),
            'last_mile_mins': calc_time_diff('pickup_time', 'arrived_at_dropoff_at', 'picked_at'),
            'delivery_wait_mins': calc_time_diff('arrived_at_dropoff_at', 'delivery_time', None, 'delivered_at'),
            'completion_mins': calc_time_diff('delivery_time', 'completion_time', 'delivered_at'),
        }
        
        # Format all time interval fields
        for key, value in time_intervals.items():
            order_data[key] = format_time(value, is_seconds=True)
        
        # Calculate payment breakdown for the order
        if order.get('status') == 'completed':
            try:
                # Get key parameters for payment calculation
                first_mile = order.get('first_mile_distance', 0)
                last_mile = order.get('last_mile_distance', 0)
                platform = order.get('platform', 'Unknown')
                
                # Use the earnings calculation function to get consistent results
                from .earnings import calculate_actual_order_earnings
                
                # Calculate earnings with platform-specific rates
                earnings_details = calculate_actual_order_earnings(first_mile, last_mile, platform, order=order)
                
                # Handle case where the earnings function returns a dictionary
                if isinstance(earnings_details, dict):
                    first_mile_pay = earnings_details.get('first_mile_pay', 0)
                    base_pay = earnings_details.get('base_pay', 0)
                    last_mile_pay = earnings_details.get('last_mile_pay', 0) + base_pay  # Include base_pay in last_mile_pay
                    surge_incentive = earnings_details.get('surge', 0) + earnings_details.get('incentives', 0) + earnings_details.get('late_night_fee', 0)
                    total_pay = earnings_details.get('total', 0)
                else:
                    # Fallback to manual calculation if the function doesn't return a dictionary
                    # Get platform-specific pricing
                    pricing = get_platform_pricing(platform)
                    
                    # Calculate first mile pay
                    first_mile_pay = 0
                    if pricing and first_mile > 0:
                        if pricing.get('has_first_mile_pay', True):
                            first_mile_pay = pricing.get('first_mile_rate', 15.0) * first_mile
                        else:
                            first_mile_pay = pricing.get('last_mile_rate', 15.0) * first_mile
                    
                    # Calculate base pay and last mile pay
                    base_pay = pricing.get('base_rate', 45.0) if pricing else 0
                    last_mile_pay = 0
                    
                    if pricing and last_mile > 0:
                        minimum_distance = pricing.get('minimum_distance', 3.0)
                        last_mile_rate = pricing.get('last_mile_rate', 15.0)
                        
                        if last_mile <= minimum_distance:
                            # Base pay already included in last_mile_pay
                            last_mile_pay = base_pay
                        else:
                            # Additional distance beyond minimum plus base pay
                            last_mile_pay = base_pay + (last_mile - minimum_distance) * last_mile_rate
                    else:
                        # If no last_mile, base_pay still applies as part of last_mile_pay
                        last_mile_pay = base_pay
                    
                    # Calculate surge amount based on last_mile distance only
                    surge_incentive = 0
                    # Apply surge only if last_mile > 5km regardless of first_mile
                    if last_mile > 5.0:
                        # For consistent behavior with earnings.py, we need to check if it's peak hour
                        is_peak_time = check_is_peak_hour(platform) if 'check_is_peak_hour' in globals() else True
                        
                        if is_peak_time:
                            # Get platform-specific surge tiers
                            surge_tiers = get_surge_tiers(platform) if 'get_surge_tiers' in globals() else DEFAULT_SURGE_TIERS
                            
                            # Find applicable tier for last_mile distance
                            for tier in surge_tiers:
                                if last_mile <= tier['distance_threshold']:
                                    surge_incentive = tier['extra_pay']
                                    break
                            
                            # If no tier matched, use the last tier (for distances above all thresholds)
                            if surge_incentive == 0 and surge_tiers:
                                surge_incentive = surge_tiers[-1]['extra_pay']
                    
                    # Calculate total pay
                    total_pay = first_mile_pay + last_mile_pay + surge_incentive
                
                # Add payment details to the order data
                order_data.update({
                    'first_mile_pay': first_mile_pay,
                    'last_mile_pay': last_mile_pay,  # last_mile_pay already includes base_pay
                    'total_pay': total_pay,
                    'base_pay': base_pay,  # Keep base_pay separate for display
                    'surge_incentive': surge_incentive
                })
                
            except Exception as e:
                logger.error(f"Error calculating payment details for order {order_id}: {e}")
                # Add empty payment details if calculation fails
                order_data.update({
                    'first_mile_pay': 0,
                    'last_mile_pay': 0,
                    'total_pay': order.get('rider_payment', 0),
                    'base_pay': 0,
                    'surge_incentive': 0
                })
        else:
            # Add empty payment details for incomplete orders
            order_data.update({
                'first_mile_pay': 0,
                'last_mile_pay': 0,
                'total_pay': 0,
                'base_pay': 0,
                'surge_incentive': 0
            })
            
        orders_data.append(order_data)
    
    if orders_data:
        df_orders = pd.DataFrame(orders_data)
        
        # Define a logical column order for better UX
        column_order = [
            # Essential order information
            'order_id', 'platform', 'status', 'rider_id', 
            
            # Order performance at a glance
            'pickup_sla_met', 'delivery_sla_met', 'total_time',
            
            # Location information
            'darkstore_name', 'darkstore_id',
            
            # Distance metrics
            'total_distance', 'first_mile_distance', 'last_mile_distance',
            
            # Financial information
            'order_value', 'delivery_fee', 'rider_payment', 'total_pay',
            'base_pay', 'first_mile_pay', 'last_mile_pay', 'surge_incentive',
            
            # Detailed time intervals
            'first_mile_mins', 'pickup_wait_mins', 'last_mile_mins',
            'delivery_wait_mins', 'completion_mins',
            
            # Timeline events
            'created_at', 'assigned_at', 'moving_to_pickup_at', 'arrived_at_pickup_at',
            'pickup_time', 'moving_to_dropoff_at', 'arrived_at_dropoff_at',
            'delivery_time', 'completion_time',
            
            # Coordinates (least frequently accessed)
            'pickup_lat', 'pickup_lng', 'dropoff_lat', 'dropoff_lng',
            
            # Other attributes
            'qc_mode'
        ]
        
        # Ensure all columns exist and keep extra columns at the end
        available_columns = df_orders.columns.tolist()
        ordered_columns = [col for col in column_order if col in available_columns]
        extra_columns = [col for col in available_columns if col not in ordered_columns]
        final_column_order = ordered_columns + extra_columns
        
        # Reorder the columns and write to Excel with float_format
        df_orders = df_orders[final_column_order]
        df_orders.to_excel(writer, sheet_name='Orders', index=False, float_format="%.2f")

def _add_riders_sheet(writer):
    """Add riders data sheet to Excel writer."""
    # Convert riders dict to DataFrame
    riders_data = []
    
    # Determine which metrics data to use based on simulation mode
    current_mode = delivery_state.simulation_mode
    logger.info(f"Current simulation mode: {current_mode}")
    
    # Choose metrics data source based on mode - prioritize mode-specific metrics
    if current_mode == 'fleet' and delivery_state.fleet_food_metrics is not None:
        logger.info(f"Using fleet_food_metrics for riders sheet in fleet mode")
        metrics_data = delivery_state.fleet_food_metrics
    elif current_mode == 'network' and delivery_state.network_food_metrics is not None:
        logger.info(f"Using network_food_metrics for riders sheet in network mode")
        metrics_data = delivery_state.network_food_metrics
    else:
        logger.info(f"Using current metrics data since mode-specific metrics not available")
        metrics_data = delivery_state.metrics
    
    # Log the metrics data structure for debugging
    rider_stats_keys = metrics_data.get('rider_stats', {}).keys()
    logger.info(f"Found {len(rider_stats_keys)} riders in metrics: {list(rider_stats_keys)[:5]}")
    
    # First try to get rider data from the metrics rider_stats
    if metrics_data.get('rider_stats'):
        for rider_id, rider_stats in metrics_data.get('rider_stats', {}).items():
            # Try to get the full rider data if available
            rider = delivery_state.riders.get(rider_id, {})
            if not rider:
                logger.warning(f"Rider {rider_id} found in metrics but not in active riders")
                # Create a minimal rider object with data from rider_stats
                rider = {
                    'platform': rider_stats.get('platform', 'Unknown'),
                    'status': 'completed',  # Assume completed if rider not active
                    'lat': 0,
                    'lng': 0
                }
            
            # Use stored earnings from metrics instead of recalculating
            earnings = rider_stats.get('earnings', 0.0)
            
            # Get distances from metrics
            first_mile = rider_stats.get('first_mile_total', 0)
            last_mile = rider_stats.get('last_mile_total', 0)
            empty_mile = rider_stats.get('empty_mile_total', 0)
            
            # Calculate total distance as sum of components to ensure consistency
            total_distance = first_mile + last_mile + empty_mile
            
            # Calculate trip counts for accurate averages
            trips_completed = rider_stats.get('trips', 0)
            orders_completed = rider_stats.get('orders_completed', 0)
            
            # Calculate average distances per trip
            first_mile_avg = first_mile / max(1, orders_completed) if orders_completed > 0 else 0
            last_mile_avg = last_mile / max(1, orders_completed) if orders_completed > 0 else 0
            empty_mile_avg = empty_mile / max(1, trips_completed) if trips_completed > 0 else 0
            
            # Calculate distance percentages
            first_mile_pct = (first_mile / max(1, total_distance)) * 100 if total_distance > 0 else 0
            last_mile_pct = (last_mile / max(1, total_distance)) * 100 if total_distance > 0 else 0
            empty_mile_pct = (empty_mile / max(1, total_distance)) * 100 if total_distance > 0 else 0
            
            # Get earnings breakdown directly from rider_stats
            first_mile_pay_total = rider_stats.get('first_mile_pay_total', 0.0)
            last_mile_pay_total = rider_stats.get('last_mile_pay_total', 0.0) + rider_stats.get('base_pay_total', 0.0)
            incentive_total = rider_stats.get('surge_total', 0.0) + rider_stats.get('incentives_total', 0.0) + rider_stats.get('late_night_fee_total', 0.0) + rider_stats.get('tips_total', 0.0)
            
            # If we don't have any stored breakdown (legacy data), use proportional distribution
            if first_mile_pay_total == 0 and last_mile_pay_total == 0:
                # Calculate payment breakdown for the rider using the platform-specific rates
                platform = rider.get('platform', 'Unknown')
                pricing = get_platform_pricing(platform) if 'get_platform_pricing' in globals() else None
                
                # Calculate theoretical first mile pay
                theoretical_first_mile_pay = 0
                if pricing and first_mile > 0:
                    if pricing.get('has_first_mile_pay', True):
                        theoretical_first_mile_pay = pricing.get('first_mile_rate', 15.0) * first_mile
                    else:
                        theoretical_first_mile_pay = pricing.get('last_mile_rate', 15.0) * first_mile
                
                # Calculate theoretical last mile pay (approximation)
                theoretical_last_mile_pay = 0
                if pricing and last_mile > 0:
                    last_mile_rate = pricing.get('last_mile_rate', 15.0)
                    theoretical_last_mile_pay = last_mile * last_mile_rate
                
                # Scale the theoretical payments to match actual earnings
                theoretical_total = theoretical_first_mile_pay + theoretical_last_mile_pay
                if theoretical_total > 0:
                    scaling_factor = earnings / theoretical_total
                    first_mile_pay_total = theoretical_first_mile_pay * scaling_factor
                    last_mile_pay_total = theoretical_last_mile_pay * scaling_factor
                    # Ensure rounding doesn't cause discrepancies
                    if abs((first_mile_pay_total + last_mile_pay_total) - earnings) > 0.01:
                        adjustment = earnings - (first_mile_pay_total + last_mile_pay_total)
                        last_mile_pay_total += adjustment
                else:
                    # If no theoretical payment, divide evenly based on distance ratio
                    if total_distance > 0:
                        first_mile_pay_total = earnings * (first_mile / total_distance)
                        last_mile_pay_total = earnings * (last_mile / total_distance)
                    else:
                        # As a fallback, split equally
                        first_mile_pay_total = earnings / 2
                        last_mile_pay_total = earnings / 2
                
                # No incentives in this legacy case
                incentive_total = 0.0
            
            # Calculate average pay per km
            avg_pay_per_km = 0
            paid_distance = first_mile + last_mile  # Only consider paid kilometers
            if paid_distance > 0:
                avg_pay_per_km = earnings / paid_distance
            
            # Get total time and active time in minutes
            total_time_mins = rider_stats.get('total_time', 0)
            active_time_mins = rider_stats.get('active_time', 0)
            
            # Validate time values - cap at 24 hours (86400 seconds) for a 24-hour simulation
            # This prevents unrealistic values from appearing in the export
            MAX_SECONDS_IN_DAY = 86400  # 24 hours * 60 minutes * 60 seconds
            if total_time_mins > MAX_SECONDS_IN_DAY:
                logger.warning(f"Rider {rider_id} total_time exceeds 24 hours: {total_time_mins} seconds. Capping at 24 hours.")
                total_time_mins = MAX_SECONDS_IN_DAY
            
            if active_time_mins > MAX_SECONDS_IN_DAY:
                logger.warning(f"Rider {rider_id} active_time exceeds 24 hours: {active_time_mins} seconds. Capping at 24 hours.")
                active_time_mins = MAX_SECONDS_IN_DAY
            
            # If active time is greater than total time, cap it
            if active_time_mins > total_time_mins:
                logger.warning(f"Rider {rider_id} active_time {active_time_mins} exceeds total_time {total_time_mins}. Setting equal to total_time.")
                active_time_mins = total_time_mins
            
            # Get login and log off times
            login_time = rider.get('login_time', rider_stats.get('login_time', None))
            logoff_time = rider.get('logoff_time', rider_stats.get('logoff_time', None))
            
            # Format login and log off as datetime strings if they exist
            login_time_str = login_time if isinstance(login_time, str) else "N/A"
            logoff_time_str = logoff_time if isinstance(logoff_time, str) else "N/A"
            
            # Basic rider info
            rider_data = {
                'rider_id': rider_id,
                'platform': rider.get('platform', rider_stats.get('platform', 'Unknown')),
                'status': rider.get('status', 'completed'),
                'position_lat': rider.get('lat', 0),
                'position_lng': rider.get('lng', 0),
                'current_order': rider.get('current_order', None),
                'assigned_darkstore': rider.get('assigned_darkstore', None),
                'login_time': login_time_str,
                'log_off_time': logoff_time_str,
                'total_distance': total_distance,
                'total_time': format_time(total_time_mins, is_seconds=True),  # SimPy time is in seconds
                'active_time': format_time(active_time_mins, is_seconds=True),  # SimPy time is in seconds
                'first_mile_total': first_mile,
                'first_mile_avg': first_mile_avg,
                'first_mile_pct': first_mile_pct,
                'last_mile_total': last_mile,
                'last_mile_avg': last_mile_avg,
                'last_mile_pct': last_mile_pct,
                'empty_mile_total': empty_mile,
                'empty_mile_avg': empty_mile_avg,
                'empty_mile_pct': empty_mile_pct,
                'trips': trips_completed,
                'orders_completed': orders_completed,
                'avg_speed': rider_stats.get('avg_speed', 0),
                'max_speed': rider_stats.get('max_speed', 0),  # Add maximum recorded speed
                'earnings': earnings,
                'earnings_per_order': rider_stats.get('earnings_per_order', 0.0),
                'earnings_per_hour': rider_stats.get('earnings_per_hour', 0.0),
                # Add payment breakdown fields
                'first_mile_pay_total': first_mile_pay_total,
                'last_mile_pay_total': last_mile_pay_total,
                'surge_incentive': incentive_total,
                'total_pay': earnings,  # Same as earnings
                'avg_pay_per_km': avg_pay_per_km,
                'avg_trip_earnings': rider_stats.get('earnings_per_order', 0.0),
            }
            
            riders_data.append(rider_data)
    
    # Log rider count for debugging
    logger.info(f"Added {len(riders_data)} riders to Excel export in {current_mode} mode")
    
    if riders_data:
        df_riders = pd.DataFrame(riders_data)
        
        # Define a logical column order for riders sheet
        column_order = [
            # Essential rider information
            'rider_id', 'platform', 'status', 'current_order',
            
            # Key performance indicators
            'orders_completed', 'trips', 'earnings', 'earnings_per_hour', 'earnings_per_order',
            
            # Time metrics
            'login_time', 'log_off_time', 'total_time', 'active_time',
            
            # Distance metrics
            'total_distance', 'avg_speed', 'max_speed',
            
            # Distance breakdown
            'first_mile_total', 'first_mile_avg', 'first_mile_pct',
            'last_mile_total', 'last_mile_avg', 'last_mile_pct',
            'empty_mile_total', 'empty_mile_avg', 'empty_mile_pct',
            
            # Payment breakdown
            'total_pay', 'first_mile_pay_total', 'last_mile_pay_total', 'surge_incentive',
            'avg_pay_per_km', 'avg_trip_earnings',
            
            # Location information
            'assigned_darkstore', 'position_lat', 'position_lng'
        ]
        
        # Ensure all columns exist and keep extra columns at the end
        available_columns = df_riders.columns.tolist()
        ordered_columns = [col for col in column_order if col in available_columns]
        extra_columns = [col for col in available_columns if col not in ordered_columns]
        final_column_order = ordered_columns + extra_columns
        
        # Reorder the columns and write to Excel with float_format
        df_riders = df_riders[final_column_order]
        df_riders.to_excel(writer, sheet_name='Riders', index=False, float_format="%.2f")
    else:
        # Create an empty dataframe with basic columns to avoid errors
        logger.warning("No rider data found for Excel export, creating empty riders sheet")
        empty_df = pd.DataFrame(columns=['rider_id', 'platform', 'status', 'orders_completed', 'earnings'])
        empty_df.to_excel(writer, sheet_name='Riders', index=False)

def _add_platform_stats_sheet(writer):
    """Add platform statistics sheet to Excel writer."""
    # Determine which metrics data to use based on simulation mode
    current_mode = delivery_state.simulation_mode
    
    # Choose metrics data source based on mode - prioritize mode-specific metrics
    if current_mode == 'fleet' and delivery_state.fleet_food_metrics is not None:
        logger.info(f"Using fleet_food_metrics for platform stats sheet in fleet mode")
        metrics_data = delivery_state.fleet_food_metrics
    elif current_mode == 'network' and delivery_state.network_food_metrics is not None:
        logger.info(f"Using network_food_metrics for platform stats sheet in network mode")
        metrics_data = delivery_state.network_food_metrics
    else:
        logger.info(f"Using current metrics data for platform stats since mode-specific metrics not available")
        metrics_data = delivery_state.metrics
    
    # Get platform stats from metrics
    platform_stats = metrics_data.get('platform_stats', {})
    
    platform_data = []
    for platform, stats in platform_stats.items():
        # Format any time-related metrics
        avg_pickup_time = format_time(stats.get('avg_pickup_time', 0), is_seconds=True) if 'avg_pickup_time' in stats else "00:00:00"
        avg_delivery_time = format_time(stats.get('avg_delivery_time', 0), is_seconds=True) if 'avg_delivery_time' in stats else "00:00:00"
        avg_total_time = format_time(stats.get('avg_total_time', 0), is_seconds=True) if 'avg_total_time' in stats else "00:00:00"
        
        platform_data.append({
            'platform': platform,
            'total_orders': stats.get('total_orders', 0),
            'completed_orders': stats.get('completed_orders', 0),
            'completion_rate': stats.get('completion_rate', 0),
            'avg_first_mile': stats.get('avg_first_mile', 0),
            'avg_last_mile': stats.get('avg_last_mile', 0),
            'avg_total_distance': stats.get('avg_total_distance', 0),
            'total_distance': stats.get('total_distance', 0),
            'total_riders': stats.get('total_riders', 0),
            'active_riders': stats.get('active_riders', 0),
            'available_riders': stats.get('available_riders', 0),
            'avg_pickup_time': avg_pickup_time,
            'avg_delivery_time': avg_delivery_time,
            'avg_total_time': avg_total_time,
        })
    
    if platform_data:
        df_platforms = pd.DataFrame(platform_data)
        
        # Define logical column order for platform stats
        column_order = [
            # Platform identifier
            'platform',
            
            # Order metrics
            'total_orders', 'completed_orders', 'completion_rate',
            
            # Rider metrics
            'total_riders', 'active_riders', 'available_riders',
            
            # Time metrics
            'avg_pickup_time', 'avg_delivery_time', 'avg_total_time',
            
            # Distance metrics
            'avg_first_mile', 'avg_last_mile', 'avg_total_distance', 'total_distance'
        ]
        
        # Ensure all columns exist and keep extra columns at the end
        available_columns = df_platforms.columns.tolist()
        ordered_columns = [col for col in column_order if col in available_columns]
        extra_columns = [col for col in available_columns if col not in ordered_columns]
        final_column_order = ordered_columns + extra_columns
        
        # Reorder the columns and write to Excel with float_format
        df_platforms = df_platforms[final_column_order]
        df_platforms.to_excel(writer, sheet_name='Platform Stats', index=False, float_format="%.2f")

def _add_summary_sheet(writer):
    """Add summary statistics sheet to Excel writer."""
    
    # Import the metrics registry to ensure we get the most accurate values
    try:
        from .metrics.registry import get_all_metrics
        registry_metrics = get_all_metrics()
        logger.info(f"Successfully imported all metrics from registry: {len(registry_metrics)} metrics")
    except Exception as e:
        registry_metrics = {}
        logger.error(f"Failed to import metrics from registry: {e}")
    
    # Determine which metrics data to use based on simulation mode
    current_mode = delivery_state.simulation_mode
    
    # Choose metrics data source based on mode - prioritize mode-specific metrics
    if current_mode == 'fleet' and delivery_state.fleet_food_metrics is not None:
        logger.info(f"Using fleet_food_metrics for summary sheet in fleet mode")
        metrics = delivery_state.fleet_food_metrics
    elif current_mode == 'network' and delivery_state.network_food_metrics is not None:
        logger.info(f"Using network_food_metrics for summary sheet in network mode")
        metrics = delivery_state.network_food_metrics
    else:
        logger.info(f"Using current metrics data for summary sheet since mode-specific metrics not available")
        metrics = delivery_state.metrics
    
    # Create a combined metrics dict that prioritizes registry values
    combined_metrics = {**metrics, **registry_metrics}
    
    # Calculate payment breakdown totals
    first_mile_pay_total = 0
    last_mile_pay_total = 0
    surge_incentive_total = 0
    total_payments = combined_metrics.get('total_payments', combined_metrics.get('total_earnings', 0))
    
    # Sum up the individual payment components from rider stats
    for rider_id, rider_stats in metrics.get('rider_stats', {}).items():
        first_mile_pay_total += rider_stats.get('first_mile_pay_total', 0.0)
        last_mile_pay_total += rider_stats.get('last_mile_pay_total', 0.0) + rider_stats.get('base_pay_total', 0.0)
        surge_incentive_total += rider_stats.get('surge_total', 0.0) + rider_stats.get('incentives_total', 0.0) + rider_stats.get('late_night_fee_total', 0.0) + rider_stats.get('tips_total', 0.0)
    
    # Handle legacy case where we don't have stored components
    if first_mile_pay_total == 0 and last_mile_pay_total == 0 and surge_incentive_total == 0 and total_payments > 0:
        # Get total distance metrics
        total_first_mile = combined_metrics.get('total_first_mile', 0)
        total_last_mile = combined_metrics.get('total_last_mile', 0)
        
        for rider_id, rider_stats in metrics.get('rider_stats', {}).items():
            total_first_mile += rider_stats.get('first_mile_total', 0)
            total_last_mile += rider_stats.get('last_mile_total', 0)
        
        # Distribute based on overall distance ratio
        total_distance = total_first_mile + total_last_mile
        if total_distance > 0:
            first_mile_pay_total = total_payments * (total_first_mile / total_distance)
            last_mile_pay_total = total_payments * (total_last_mile / total_distance)
        else:
            # Split 50/50 if no distance data
            first_mile_pay_total = total_payments * 0.5
            last_mile_pay_total = total_payments * 0.5
    
    # Ensure numbers add up to total_payments
    calculated_total = first_mile_pay_total + last_mile_pay_total + surge_incentive_total
    if abs(calculated_total - total_payments) > 0.01 and calculated_total > 0:
        scaling_factor = total_payments / calculated_total
        first_mile_pay_total *= scaling_factor
        last_mile_pay_total *= scaling_factor
        surge_incentive_total *= scaling_factor
    
    # Calculate payment percentages
    first_mile_percentage = 0
    last_mile_percentage = 0
    surge_percentage = 0
    
    if total_payments > 0:
        first_mile_percentage = (first_mile_pay_total / total_payments) * 100
        last_mile_percentage = (last_mile_pay_total / total_payments) * 100
        surge_percentage = (surge_incentive_total / total_payments) * 100
    
    # Basic simulation info
    simulation_info = {
        'Mode': delivery_state.simulation_mode,
        'Total Orders': combined_metrics.get('total_orders', 0),
        'Completed Orders': combined_metrics.get('completed_orders', 0),
        'Completion Rate': combined_metrics.get('completed_orders', 0) / combined_metrics.get('total_orders', 1) * 100 if combined_metrics.get('total_orders', 0) > 0 else 0,
        'Total Riders': len(delivery_state.riders),
        'Total Riders Created': combined_metrics.get('total_riders_created', 0),
        'Active Riders': combined_metrics.get('active_riders', 0),
        'Available Riders': combined_metrics.get('available_riders', 0),
        'Idle Riders': combined_metrics.get('idle_riders', 0),
        
        # Rider efficiency metrics
        'Average Orders Per Rider': combined_metrics.get('avg_orders_per_rider', combined_metrics.get('orders_per_rider', 0)),
        'Rider Utilization Rate': combined_metrics.get('rider_utilization_rate', 0),
        
        # Distance metrics
        'Average First Mile': combined_metrics.get('avg_first_mile', 0),
        'Average Last Mile': combined_metrics.get('avg_last_mile', 0),
        'Average Empty Mile': combined_metrics.get('avg_empty_mile', 0),
        'Empty Miles Per Order': combined_metrics.get('empty_miles_per_order', 0),
        'Empty Miles Percentage': combined_metrics.get('empty_miles_percentage', 0),
        'First Mile Percentage': combined_metrics.get('first_mile_percentage', 0), # New metric
        'Last Mile Percentage': combined_metrics.get('last_mile_percentage', 0),   # New metric
        
        # Financial metrics
        'Average Rider Earnings': combined_metrics.get('avg_rider_earnings', 0),
        'Earnings Per Hour': combined_metrics.get('earnings_per_hour', 0),
        'Total Payments': total_payments,
        'First Mile Pay Total': first_mile_pay_total,
        'Last Mile Pay Total': last_mile_pay_total,
        'Surge/Incentive Pay Total': surge_incentive_total,
        'First Mile Pay Percentage': first_mile_percentage,
        'Last Mile Pay Percentage': last_mile_percentage,
        'Surge Pay Percentage': surge_percentage,
        
        # SLA metrics
        'Pickup SLA Percentage': combined_metrics.get('pickup_sla_percentage', 0),
        'Delivery SLA Percentage': combined_metrics.get('delivery_sla_percentage', 0),
        'Average Pickup Wait Time': format_time(combined_metrics.get('avg_pickup_wait_time', 0), is_seconds=True),
        'Average Delivery Time': format_time(combined_metrics.get('avg_delivery_time', 0), is_seconds=True),
        
        # Advanced time metrics
        'Order Creation To Assignment': format_time(combined_metrics.get('order_creation_to_assignment', 0), is_seconds=True),
        'First Mile Time': format_time(combined_metrics.get('first_mile_time', 0), is_seconds=True),
        'Pickup Wait Time': format_time(combined_metrics.get('pickup_wait_time', 0), is_seconds=True),
        'Last Mile Time': format_time(combined_metrics.get('last_mile_time', 0), is_seconds=True),
        'Final Mile Drop Time': format_time(combined_metrics.get('final_mile_drop_time', 0), is_seconds=True),
        'Average Rider Idle Time': format_time(combined_metrics.get('avg_rider_idle_time', 0), is_seconds=True),
        'Wait Time Between Orders': format_time(combined_metrics.get('wait_time_between_orders', 0), is_seconds=True),
        'Wait Until Reposition Or Assignment': format_time(combined_metrics.get('wait_until_reposition_or_assignment', 0), is_seconds=True),
        
        # Advanced rider metrics
        'Distance To Nearest Rider': combined_metrics.get('distance_to_nearest_rider', 0),
        'Duration To Nearest Rider': combined_metrics.get('duration_to_nearest_rider', 0),
        'Order Inflow Rate': combined_metrics.get('order_inflow_rate', 0),
        'Active Orders': combined_metrics.get('active_orders', 0),
        'Rider Efficiency': combined_metrics.get('rider_efficiency', 0),
        
        # Darkstore metrics
        'Darkstore Coverage': combined_metrics.get('darkstore_coverage', 0),
        'Average Darkstore Queue Length': combined_metrics.get('darkstore_queue_length', 0),
        'Average Darkstore Wait Time': format_time(combined_metrics.get('avg_darkstore_wait_time', 0), is_seconds=True),
        
        'Export Time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    }
    
    # Log important metrics for debugging
    logger.info(f"Summary sheet metrics: Orders={simulation_info['Total Orders']}, "
               f"Completed={simulation_info['Completed Orders']}, "
               f"Empty Miles %={simulation_info['Empty Miles Percentage']:.2f}, "
               f"First Mile %={simulation_info['First Mile Percentage']:.2f}, "
               f"Last Mile %={simulation_info['Last Mile Percentage']:.2f}")
    
    # Add time distribution metrics if available
    time_states = combined_metrics.get('avg_time_per_state', {})
    if time_states:
        for state, value in time_states.items():
            simulation_info[f'Time in {state.capitalize()} State (%)'] = value
    
    # Add any additional metrics from the registry that aren't already included
    for metric_name, metric_value in registry_metrics.items():
        if metric_name not in [k.lower().replace(' ', '_') for k in simulation_info.keys()]:
            # Convert snake_case to Title Case for readability
            display_name = ' '.join(word.capitalize() for word in metric_name.split('_'))
            simulation_info[display_name] = metric_value
    
    # Convert to DataFrame
    df_summary = pd.DataFrame([simulation_info])
    
    # Group metrics by category for better organization
    summary_categories = {
        'Simulation Overview': [
            'Mode', 'Export Time', 'Total Orders', 'Completed Orders', 
            'Completion Rate', 'Total Riders', 'Total Riders Created'
        ],
        'Rider Metrics': [
            'Active Riders', 'Available Riders', 'Idle Riders', 
            'Average Orders Per Rider', 'Rider Utilization Rate', 'Rider Efficiency'
        ],
        'Distance Metrics': [
            'Average First Mile', 'Average Last Mile', 'Average Empty Mile',
            'Empty Miles Per Order', 'Empty Miles Percentage'
        ],
        'Financial Metrics': [
            'Average Rider Earnings', 'Earnings Per Hour', 'Total Payments',
            'First Mile Pay Total', 'Last Mile Pay Total', 'Surge/Incentive Pay Total',
            'First Mile Pay Percentage', 'Last Mile Pay Percentage', 'Surge Pay Percentage'
        ],
        'Time Metrics': [
            'Average Pickup Wait Time', 'Average Delivery Time',
            'Order Creation To Assignment', 'First Mile Time', 'Pickup Wait Time',
            'Last Mile Time', 'Final Mile Drop Time', 'Average Rider Idle Time',
            'Wait Time Between Orders', 'Wait Until Reposition Or Assignment'
        ],
        'SLA Metrics': [
            'Pickup SLA Percentage', 'Delivery SLA Percentage'
        ],
        'Darkstore Metrics': [
            'Darkstore Coverage', 'Average Darkstore Queue Length', 'Average Darkstore Wait Time'
        ]
    }
    
    # Flatten the categories to create a column order
    column_order = []
    for category, metrics in summary_categories.items():
        column_order.extend(metrics)
    
    # Ensure all columns exist and keep extra columns at the end
    available_columns = df_summary.columns.tolist()
    ordered_columns = [col for col in column_order if col in available_columns]
    extra_columns = [col for col in available_columns if col not in ordered_columns]
    final_column_order = ordered_columns + extra_columns
    
    # Reorder the columns and write to Excel with float_format
    df_summary = df_summary[final_column_order]
    df_summary.to_excel(writer, sheet_name='Summary', index=False, float_format="%.2f")

def _add_comparative_sheet(writer):
    """Add a sheet with side-by-side comparison of fleet vs network mode metrics."""
    # Check if we have fleet metrics for comparison
    if not delivery_state.fleet_food_metrics:
        return
    
    fleet_metrics = delivery_state.fleet_food_metrics
    # Use network_food_metrics if available, otherwise fallback to general metrics
    if delivery_state.network_food_metrics is not None:
        logger.info("Using network_food_metrics for comparative sheet")
        network_metrics = delivery_state.network_food_metrics
    else:
        logger.info("Falling back to general metrics for network data in comparative sheet")
        network_metrics = delivery_state.metrics
    
    # Calculate percent changes
    def pct_change(fleet_val, network_val):
        if fleet_val == 0:
            return 0  # Avoid division by zero
        return ((network_val - fleet_val) / fleet_val) * 100
    
    # Define metrics to compare
    comparison_data = []
    metric_pairs = [
        ('Total Orders', 'total_orders'),
        ('Completed Orders', 'completed_orders'),
        ('Total Riders Created', 'total_riders_created'),
        ('Active Riders', 'active_riders'),
        ('Available Riders', 'available_riders'),
        ('Idle Riders', 'idle_riders'),
        ('Average Orders Per Rider', 'avg_orders_per_rider'),
        ('Rider Utilization Rate', 'rider_utilization_rate'),
        ('Average First Mile', 'avg_first_mile'),
        ('Average Last Mile', 'avg_last_mile'),
        ('Average Empty Mile', 'avg_empty_mile'),
        ('Empty Miles Per Order', 'empty_miles_per_order'),
        ('Empty Miles Percentage', 'empty_miles_percentage'),
        ('Average Rider Earnings', 'avg_rider_earnings'),
        ('Earnings Per Hour', 'earnings_per_hour'),
        ('Total Payments', 'total_payments'),
        # Add payment breakdown metrics
        ('First Mile Pay Total', 'first_mile_pay_total'),
        ('Last Mile Pay Total', 'last_mile_pay_total'),
        ('Surge/Incentive Pay Total', 'surge_incentive_total'),
        ('First Mile Pay Percentage', 'first_mile_percentage'),
        ('Last Mile Pay Percentage', 'last_mile_percentage'),
        ('Surge Pay Percentage', 'surge_percentage'),
        # Continue with existing metrics
        ('Pickup SLA Percentage', 'pickup_sla_percentage'),
        ('Delivery SLA Percentage', 'delivery_sla_percentage'),
        ('Average Pickup Wait Time', 'avg_pickup_wait_time'),
        ('Average Delivery Time', 'avg_delivery_time'),
        ('Darkstore Coverage', 'darkstore_coverage'),
        ('Average Darkstore Queue Length', 'darkstore_queue_length'),
        ('Average Darkstore Wait Time', 'avg_darkstore_wait_time'),
    ]
    
    for display_name, metric_key in metric_pairs:
        fleet_value = fleet_metrics.get(metric_key, 0)
        network_value = network_metrics.get(metric_key, 0)
        
        # Format time values if needed
        if any(time_word in metric_key.lower() for time_word in ['time', 'wait', 'duration', 'idle', 'delay', 'interval', 'period', 'latency', 'minute', 'hour', 'second']):
            fleet_value_display = format_time(fleet_value, is_seconds=True)
            network_value_display = format_time(network_value, is_seconds=True)
        else:
            fleet_value_display = fleet_value
            network_value_display = network_value
            
        percent_change = pct_change(fleet_value, network_value)
        
        comparison_data.append({
            'Metric': display_name,
            'Fleet Mode Value': fleet_value_display,
            'Network Mode Value': network_value_display,
            'Change (%)': percent_change,
            'Progress toward Target (%)': _calculate_progress_toward_target(metric_key, percent_change)
        })
    
    # Convert to DataFrame
    df_comparison = pd.DataFrame(comparison_data)
    
    # Reorganize the metrics by category for better display
    metric_categories = [
        ('Overview', ['Total Orders', 'Completed Orders']),
        ('Riders', ['Total Riders Created', 'Active Riders', 'Available Riders', 'Idle Riders',
                   'Average Orders Per Rider', 'Rider Utilization Rate']),
        ('Distance', ['Average First Mile', 'Average Last Mile', 'Average Empty Mile',
                     'Empty Miles Per Order', 'Empty Miles Percentage']),
        ('Earnings', ['Average Rider Earnings', 'Earnings Per Hour', 'Total Payments',
                     'First Mile Pay Total', 'Last Mile Pay Total', 'Surge/Incentive Pay Total',
                     'First Mile Pay Percentage', 'Last Mile Pay Percentage', 'Surge Pay Percentage']),
        ('Performance', ['Pickup SLA Percentage', 'Delivery SLA Percentage',
                        'Average Pickup Wait Time', 'Average Delivery Time']),
        ('Darkstore', ['Darkstore Coverage', 'Average Darkstore Queue Length',
                      'Average Darkstore Wait Time'])
    ]
    
    # Create a new comparison data structure with category info
    organized_comparison_data = []
    for category, metrics in metric_categories:
        # Add a header row for the category
        organized_comparison_data.append({
            'Metric': f"--- {category} ---",
            'Fleet Mode Value': '',
            'Network Mode Value': '',
            'Change (%)': '',
            'Progress toward Target (%)': ''
        })
        
        # Add the metrics for this category
        for metric in metrics:
            # Find the original metric data
            metric_row = next((item for item in comparison_data if item['Metric'] == metric), None)
            if metric_row:
                organized_comparison_data.append(metric_row)
    
    # Convert reorganized data to DataFrame
    if organized_comparison_data:
        df_comparison = pd.DataFrame(organized_comparison_data)
        df_comparison.to_excel(writer, sheet_name='Fleet vs Network', index=False, float_format="%.2f")

def _calculate_progress_toward_target(metric_key, percent_change):
    """Calculate how close we are to the target for a given metric."""
    # Define targets based on our optimization goals
    targets = {
        'total_riders_created': -25,  # 25% reduction
        'empty_miles_per_order': -30,  # 30% reduction
        'earnings_per_hour': 20,       # 20% increase
        'rider_utilization_rate': 20,  # 20% increase
    }
    
    if metric_key not in targets:
        return None  # No target for this metric
    
    target = targets[metric_key]
    
    # Calculate progress (capped at 100%)
    if target < 0:  # Reduction target
        progress = min(100, (percent_change / target) * 100) if target != 0 else 0
    else:  # Increase target
        progress = min(100, (percent_change / target) * 100) if target != 0 else 0
    
    return progress

def _add_advanced_metrics_sheet(writer):
    """Add a sheet with detailed time metrics data."""
    try:
        # Import the metrics registry
        from .metrics.registry import get_all_metrics
        all_metrics = get_all_metrics()
        
        # Determine which metrics data to use based on simulation mode
        current_mode = delivery_state.simulation_mode
        logger.info(f"Current simulation mode for advanced metrics: {current_mode}")
        
        # Choose metrics data source based on mode - prioritize mode-specific metrics
        if current_mode == 'fleet' and delivery_state.fleet_food_metrics is not None:
            logger.info(f"Using fleet_food_metrics for advanced metrics sheet in fleet mode")
            metrics_data = delivery_state.fleet_food_metrics
        elif current_mode == 'network' and delivery_state.network_food_metrics is not None:
            logger.info(f"Using network_food_metrics for advanced metrics sheet in network mode")
            metrics_data = delivery_state.network_food_metrics
        else:
            logger.info(f"Using current metrics data for advanced metrics since mode-specific metrics not available")
            metrics_data = delivery_state.metrics
        
        # Merge registry metrics with current mode metrics
        combined_metrics = {**metrics_data, **all_metrics}
        
        # Organize metrics by category
        time_metrics = {}
        distance_metrics = {}
        efficiency_metrics = {}
        financial_metrics = {}
        
        # Time-related metrics
        time_related_keys = ['time', 'wait', 'duration', 'idle', 'minute', 'hour', 'delay', 'interval', 'period', 'latency', 'second']
        
        # Distance-related keys
        distance_related_keys = ['distance', 'mile', 'km', 'kilometer']
        
        # Efficiency-related keys
        efficiency_related_keys = ['efficiency', 'utilization', 'rate', 'percentage', 'ratio']
        
        # Financial-related keys
        financial_related_keys = ['earning', 'payment', 'cost', 'fee', 'value']
        
        # Categorize metrics
        for metric_name, metric_value in combined_metrics.items():
            if any(key in metric_name for key in time_related_keys):
                time_metrics[metric_name] = metric_value
            elif any(key in metric_name for key in distance_related_keys):
                distance_metrics[metric_name] = metric_value
            elif any(key in metric_name for key in efficiency_related_keys):
                efficiency_metrics[metric_name] = metric_value
            elif any(key in metric_name for key in financial_related_keys):
                financial_metrics[metric_name] = metric_value
        
        # Create a DataFrame for advanced metrics
        metric_rows = []
        
        # Time metrics
        for name, value in time_metrics.items():
            display_name = ' '.join(word.capitalize() for word in name.split('_'))
            metric_rows.append({
                'Category': 'Time',
                'Metric': display_name,
                'Value': value
            })
        
        # Distance metrics
        for name, value in distance_metrics.items():
            display_name = ' '.join(word.capitalize() for word in name.split('_'))
            metric_rows.append({
                'Category': 'Distance',
                'Metric': display_name,
                'Value': value
            })
        
        # Efficiency metrics
        for name, value in efficiency_metrics.items():
            display_name = ' '.join(word.capitalize() for word in name.split('_'))
            metric_rows.append({
                'Category': 'Efficiency',
                'Metric': display_name,
                'Value': value
            })
        
        # Financial metrics
        for name, value in financial_metrics.items():
            display_name = ' '.join(word.capitalize() for word in name.split('_'))
            metric_rows.append({
                'Category': 'Financial',
                'Metric': display_name,
                'Value': value
            })
        
        # Create and add the advanced metrics DataFrame
        if metric_rows:
            df_advanced = pd.DataFrame(metric_rows)
            
            # Sort by Category first, then by Metric name for better organization
            df_advanced = df_advanced.sort_values(['Category', 'Metric'])
            
            # Define the preferred category order
            category_order = ['Time', 'Distance', 'Efficiency', 'Financial']
            
            # Custom sort function to order by our category preference
            def custom_sort(df):
                # Create category priority map
                cat_priority = {cat: idx for idx, cat in enumerate(category_order)}
                
                # Sort first by category priority, then by metric name
                return df.sort_values(
                    by=['Category', 'Metric'], 
                    key=lambda x: x.map(cat_priority) if x.name == 'Category' else x
                )
            
            # Apply the custom sort
            try:
                df_advanced = custom_sort(df_advanced)
            except:
                # Fallback if custom sort fails (for older pandas versions)
                df_advanced = df_advanced.sort_values(['Category', 'Metric'])
            
            df_advanced.to_excel(writer, sheet_name='Advanced Metrics', index=False, float_format="%.2f")
    except Exception as e:
        logger.error(f"Error creating advanced metrics sheet: {e}")
        logger.exception(e) 