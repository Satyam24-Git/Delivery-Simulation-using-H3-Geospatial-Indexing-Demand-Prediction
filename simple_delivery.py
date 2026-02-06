# Use standard threading (no eventlet) for compatibility with free-threaded Python
from backend.server import run_app
from backend.socket_manager import socketio
from dotenv import load_dotenv
import os
import logging
import time
import threading
import sys
import argparse

logger = logging.getLogger(__name__)

def show_running_indicator():
    """Show a simple running indicator in the terminal."""
    chars = ['|', '/', '-', '\\']
    i = 0
    
    print("\nBackend server is running. Press Ctrl+C to stop.")
    print("Waiting for simulation to start...\n")
    
    while True:
        try:
            # Get current state
            from backend.delivery_state import delivery_state
            
            # Default status
            status = "● Waiting " + chars[i % len(chars)]
            
            # If simulation is running
            if hasattr(delivery_state, 'is_running') and delivery_state.is_running:
                mode = getattr(delivery_state, 'simulation_mode', 'unknown')
                if getattr(delivery_state, 'is_paused', False):
                    status = f"⏸ Paused [{mode.capitalize()} mode]"
                else:
                    status = f"● Running [{mode.capitalize()} mode] " + chars[i % len(chars)]
            
            # If simulation completed
            if hasattr(socketio, 'simulation_completed') and socketio.simulation_completed:
                status = "✓ Simulation completed"
            
            sys.stdout.write('\r' + status + ' ' * 20)  # Extra spaces to clear previous longer output
            sys.stdout.flush()
            i += 1
            time.sleep(0.5)
        except KeyboardInterrupt:
            break
        except Exception:
            pass

def run_with_cleanup():
    try:
        logger.info(f"Starting application with orders file: {os.environ.get('SIMPY_ORDERS_FILE')}")
        
        # Log platform filter information if set
        platforms = os.environ.get('SIMPY_PLATFORMS')
        if platforms:
            logger.info(f"Using platform filter: {platforms}")
            print(f"Using platform filter: {platforms}")
        
        # Add simulation completion flag to socketio
        socketio.simulation_completed = False
        
        # Start indicator in a separate thread
        indicator_thread = threading.Thread(target=show_running_indicator)
        indicator_thread.daemon = True
        indicator_thread.start()
        
        # Start the server
        run_app()
    finally:
        # Ensure simulation_stopped is emitted when app exits
        logger.error("Emitting simulation_stopped event")
        socketio.emit('simulation_stopped')
        socketio.simulation_completed = True
        
        # Give the indicator thread a moment to show completion
        time.sleep(1)
        print("\nBackend server stopped.")

if __name__ == '__main__':
    # Set up argument parser
    parser = argparse.ArgumentParser(description='Run the delivery simulation')
    parser.add_argument('orders_file', nargs='?', help='Orders file to use (e.g., orders_5percent.json)')
    parser.add_argument('--platforms', '-p', 
                      help='Comma-separated list of platforms to include in fleet mode (e.g., "zomato,zepto"). '
                           'Valid options: zomato, swiggy, zepto, blinkit, instamart')
    parser.add_argument('--speed', '-s', type=float, default=None,
                      help='Simulation speed (e.g., 1.0 for real-time, 5.0 for 5x speed). Lower values increase stability.')
    parser.add_argument('--auto-recover', '-r', nargs='?', const='true', default='true',
                      help='Enable auto-recovery from simulation errors (enabled by default, use --auto-recover=false to disable)')
    
    # Parse arguments
    args = parser.parse_args()
    
    # Load environment variables from .env file
    load_dotenv()
    
    # Always enable auto-recovery by default
    os.environ['SIMPY_AUTO_RECOVER'] = 'true'
    print("Auto-recovery from errors enabled by default")
    
    # Handle orders file argument
    if args.orders_file:
        orders_file = args.orders_file
        # Set an environment variable that will be used in backend/simulation.py
        os.environ['SIMPY_ORDERS_FILE'] = orders_file
        print(f"Using orders file from command-line: {orders_file}")
    else:
        # Use the value from .env file (or default if not set)
        orders_file = os.environ.get('SIMPY_ORDERS_FILE')
        if not orders_file:
            orders_file = 'orders_5percent.json'
            os.environ['SIMPY_ORDERS_FILE'] = orders_file
            print(f"No orders file in .env, using default: {orders_file}")
        else:
            print(f"Using orders file from .env: {orders_file}")
    
    # Handle platforms argument
    if args.platforms:
        platforms = args.platforms.lower()
        os.environ['SIMPY_PLATFORMS'] = platforms
        print(f"Filtering for platforms: {platforms}")
    
    # Handle speed argument
    if args.speed is not None:
        os.environ['SIMPY_SPEED'] = str(args.speed)
        print(f"Setting simulation speed to: {args.speed}x")
    
    # Handle auto-recovery argument (allow disabling via command line)
    if args.auto_recover.lower() == 'false':
        os.environ['SIMPY_AUTO_RECOVER'] = 'false'
        print("Auto-recovery from errors disabled")
    
    # Ensure orders file is set for all future processes
    os.environ['SIMPY_ORDERS_FILE'] = orders_file
    
    run_with_cleanup()