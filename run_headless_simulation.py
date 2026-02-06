#!/usr/bin/env python3

import logging
import time
import threading
import sys
from datetime import datetime, timedelta
from tqdm import tqdm
from dotenv import load_dotenv
import os
import signal

# Load environment variables from .env file
load_dotenv()

# Set up minimal logging (disable file logging)
logger = logging.getLogger()
logger.setLevel(logging.INFO)  # Keep the base level

# Create console handler with ERROR level only
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.ERROR)
console_handler.setFormatter(logging.Formatter('%(levelname)s - %(message)s'))

# Add handlers to the logger
logger.addHandler(console_handler)

# IMPORTANT: Use the real socket implementation instead of mocking it
# This ensures the same code path is used in both headless and frontend modes
from flask import Flask
from backend.socket_manager import socketio

# Create a minimal Flask app that won't actually serve HTTP
app = Flask(__name__)
app.config['SERVER_NAME'] = 'dummy-server'  # Prevent actual HTTP server from starting
socketio.init_app(app, async_mode="threading")

# Import the necessary modules after socket setup
from backend.simulation import run_simulation, simulation_thread
from backend.delivery_state import delivery_state

# Global progress bar
progress_bar = None

def log_metrics_thread():
    """Thread that periodically logs simulation metrics."""
    global progress_bar
    last_rider_count = 0
    last_order_count = (0, 0)  # (completed, total)
    last_print_time = None  # Last simulation time we printed metrics
    sim_start_time = None
    
    # Wait until simulation is properly initialized
    while delivery_state.is_running and (delivery_state.simulation_start_reference is None or 
                                         delivery_state.end_time is None):
        time.sleep(0.1)
    
    # Create progress bar if simulation started properly
    if delivery_state.is_running and delivery_state.simulation_start_reference and delivery_state.end_time:
        sim_total_seconds = (delivery_state.end_time - delivery_state.simulation_start_reference).total_seconds()
        progress_bar = tqdm(total=sim_total_seconds, desc="Simulation Progress", 
                           unit="sim-sec", bar_format="{desc}: {percentage:3.0f}%|{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}]")
    
    while delivery_state.is_running:
        # Get current simulation time
        sim_time = None
        if delivery_state.current_simulation_time:
            sim_time = delivery_state.current_simulation_time
            
            # Initialize start time
            if sim_start_time is None:
                sim_start_time = sim_time
            
            # Update progress bar
            if progress_bar is not None:
                current_seconds = (sim_time - delivery_state.simulation_start_reference).total_seconds()
                # Update to current position (avoid stepping backwards if simulation time jumps)
                progress_bar.update(max(0, current_seconds - progress_bar.n))
            
        # Check if we should print metrics (every minute in simulation time)
        should_print = False
        
        if sim_time:
            # Initialize last_print_time if this is our first iteration
            if last_print_time is None:
                last_print_time = sim_time
                should_print = True
            
            # Check if a minute has passed in simulation time
            sim_minutes_passed = (sim_time - last_print_time).total_seconds() / 60
            if sim_minutes_passed >= 1:
                should_print = True
                last_print_time = sim_time
        
        if should_print:
            # Get the current count of riders
            current_rider_count = len(delivery_state.riders)
            total_created = delivery_state.total_riders_created
            
            # Format time for display
            time_str = sim_time.strftime('%Y-%m-%d %H:%M:%S') if sim_time else "Unknown"
            
            # Get all available metrics
            metrics = {}
            if hasattr(delivery_state, 'metrics'):
                metrics = delivery_state.metrics
                
                # Core metrics
                completed = metrics.get('completed_orders', 0)
                total = metrics.get('total_orders', 0)
            else:
                completed = 0
                total = 0
            
            # Temporarily pause the progress bar before printing
            if progress_bar is not None:
                progress_bar.clear()
            
            # Print a timestamp header to separate entries
            print("\n" + "="*80)
            print(f"METRICS SNAPSHOT AT SIMULATION TIME: {time_str}")
            print("="*80)
            
            # Print rider metrics
            print(f"RIDERS:")
            print(f"  Active riders: {current_rider_count}")
            print(f"  Total created: {total_created}")
            print(f"  Available riders: {metrics.get('available_riders', 0)}")
            print(f"  Idle riders: {metrics.get('idle_riders', 0)}")
            
            # Print order metrics
            print(f"\nORDERS:")
            print(f"  Completed: {completed}/{total}")
            if total > 0:
                print(f"  Completion rate: {(completed/total)*100:.1f}%")
            
            # Print distance metrics
            print(f"\nDISTANCE METRICS:")
            for key in ['total_distance', 'total_first_mile', 'total_last_mile', 
                       'total_empty_miles', 'avg_first_mile', 'avg_last_mile', 
                       'avg_empty_mile', 'empty_miles_percentage', 'empty_miles_per_order']:
                if key in metrics:
                    # Format value with appropriate units
                    value = metrics[key]
                    unit = " km" if "mile" in key or "distance" in key else ""
                    unit = "%" if "percentage" in key else unit
                    print(f"  {key}: {value:.2f}{unit}")
            
            # Print time metrics
            print(f"\nTIME METRICS:")
            for key in ['total_time', 'active_time', 'idle_time', 'moving_to_pickup_time',
                      'waiting_time', 'delivering_time', 'avg_pickup_time', 'avg_delivery_time',
                      'rider_utilization_rate']:
                if key in metrics:
                    value = metrics[key]
                    unit = " seconds" if "time" in key and not "utilization" in key else ""
                    unit = "%" if "rate" in key else unit
                    print(f"  {key}: {value:.2f}{unit}")
            
            # Print earnings metrics
            print(f"\nEARNINGS METRICS:")
            for key in ['total_earnings', 'avg_rider_earnings', 'earnings_per_hour', 'earnings_per_km']:
                if key in metrics:
                    print(f"  {key}: {metrics[key]:.2f}")
            
            # Print SLA metrics
            print(f"\nSLA METRICS:")
            if 'sla_compliance' in metrics:
                print(f"  SLA compliance: {metrics['sla_compliance']:.1f}%")
            
            # Print darkstore metrics
            print(f"\nDARKSTORE METRICS:")
            for key in ['darkstore_coverage', 'avg_darkstore_queue']:
                if key in metrics:
                    print(f"  {key}: {metrics[key]:.2f}")
            
            # Print any other metrics we didn't categorize above
            other_metrics = {k: v for k, v in metrics.items() 
                            if isinstance(v, (int, float)) and 
                            not any(k.startswith(prefix) for prefix in 
                                   ['total_', 'avg_', 'empty_', 'rider_', 'earnings_', 'sla_', 'darkstore_'])}
            
            if other_metrics:
                print(f"\nOTHER METRICS:")
                for key, value in other_metrics.items():
                    print(f"  {key}: {value}")
            
            # Show simulation progress
            if sim_start_time and delivery_state.end_time:
                elapsed = sim_time - sim_start_time
                total_duration = delivery_state.end_time - delivery_state.simulation_start_reference
                percent_complete = min(100, (elapsed.total_seconds() / total_duration.total_seconds()) * 100)
                print(f"\nSimulation progress: {percent_complete:.1f}% complete")
            
            # Footer
            print("\nPress Ctrl+C to stop the simulation")
            
            # Refresh the progress bar
            if progress_bar is not None:
                progress_bar.refresh()
            
            last_rider_count = current_rider_count
            last_order_count = (completed, total)
        
        # Minimum sleep to prevent excessive CPU usage
        time.sleep(0.1)

def main():
    """Main entry point for headless simulation."""
    global progress_bar
    
    # Check CLI arguments for simulation parameters
    mode = "fleet"  # Default mode
    
    # Check if an orders file is specified as a command-line argument
    # Format: python run_headless_simulation.py [mode] [orders_file]
    if len(sys.argv) > 1:
        mode = sys.argv[1]
    
    if len(sys.argv) > 2:
        # Command-line argument takes precedence over .env file
        orders_file = sys.argv[2]
        os.environ['SIMPY_ORDERS_FILE'] = orders_file
        print(f"Using orders file from command-line: {orders_file}")
    else:
        # Use the value from .env file (or default if not set)
        orders_file = os.environ.get('SIMPY_ORDERS_FILE', 'orders_5percent.json')
        print(f"Using orders file from .env: {orders_file}")
    
    # Prompt user for simulation mode
    while True:
        mode_input = input("Enter simulation mode - (f)leet or (n)etwork [default: network]: ").lower().strip()
        
        # Default to network mode if empty input
        if mode_input == "":
            simulation_mode = "network"
            break
        # Accept f or fleet for fleet mode
        elif mode_input in ["f", "fleet"]:
            simulation_mode = "fleet"
            break
        # Accept n or network for network mode
        elif mode_input in ["n", "network"]:
            simulation_mode = "network"
            break
        else:
            print("Invalid input. Please enter 'f' for fleet mode or 'n' for network mode.")
    
    print(f"Running simulation in {simulation_mode} mode")
    
    # Set simulation speed - use a consistent finite speed like in the frontend instead of infinity
    delivery_state.speed = 20.0  # Match the frontend speed
    
    # Start the simulation in the selected mode - using the SAME method that frontend uses
    run_simulation(simulation_mode)
    
    # Start metrics logging thread
    metrics_thread = threading.Thread(target=log_metrics_thread)
    metrics_thread.daemon = True
    metrics_thread.start()
    
    try:
        # Setup signal handler for graceful termination
        def signal_handler(sig, frame):
            print("\n\nCaught Ctrl+C, shutting down gracefully...")
            delivery_state.is_running = False
            
        signal.signal(signal.SIGINT, signal_handler)
        
        # Keep the main thread alive until the simulation completes or is interrupted
        while delivery_state.is_running:
            time.sleep(0.1)  # Reduced sleep time for faster performance
        
        # Close the progress bar
        if progress_bar is not None:
            progress_bar.close()
        
        # Move to a new line and show final stats
        print("\n\n")
        print("="*60)
        print("SIMULATION COMPLETED")
        print("="*60)
        print(f"Total riders created: {delivery_state.total_riders_created}")
        print(f"Total orders: {delivery_state.metrics.get('total_orders', 0)}")
        print(f"Completed orders: {delivery_state.metrics.get('completed_orders', 0)}")
        print("="*60)
        
        logger.info("Simulation completed")
        
    except KeyboardInterrupt:
        # Close the progress bar
        if progress_bar is not None:
            progress_bar.close()
            
        # Move to a new line to avoid overwriting the interrupt message
        print("\n\n")
        print("="*60)
        print("SIMULATION INTERRUPTED BY USER")
        print("="*60)
        print(f"Total riders created: {delivery_state.total_riders_created}")
        print(f"Total orders: {delivery_state.metrics.get('total_orders', 0)}")
        print(f"Completed orders: {delivery_state.metrics.get('completed_orders', 0)}")
        print("="*60)
        
        logger.info("Simulation interrupted by user")
        delivery_state.is_running = False
    
    # Ensure we emit simulation_stopped just like in simple_delivery.py
    socketio.emit('simulation_stopped')
    logger.info("Headless simulation ended")

if __name__ == "__main__":
    main() 