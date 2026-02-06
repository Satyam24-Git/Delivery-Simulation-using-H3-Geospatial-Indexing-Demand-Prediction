# app.py

import logging
import json
from flask import Flask, render_template, send_file, request, jsonify
from flask_socketio import SocketIO
from pathlib import Path
from .simulation import simulation_thread
from .delivery_state import delivery_state
from .socket_manager import socketio
from .osrm import get_route
from .excel_export import generate_excel_export
from .metrics import update_metrics, calculate_hypothesis_metrics, log_comparative_statistics
from .metrics import update_network_metrics, get_network_mode_metrics
from .metrics.core import initialize_metrics, export_metrics_for_frontend
from datetime import datetime
import importlib
import os

# Configure logging
logging.basicConfig(
    level=logging.ERROR,  # Changed from INFO to ERROR to reduce logging overhead
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),  # Log to console
        logging.FileHandler('simpy.log')  # Log to file
    ]
)
logger = logging.getLogger(__name__)

# Get the project root directory
project_root = Path(__file__).parent.parent

# Initialize Flask app with correct template directory
app = Flask(__name__, 
           template_folder=str(project_root / 'templates'),
           static_folder=str(project_root / 'static'))

# The socketio object is already initialized in socket_manager.py
# Here we just initialize the app integration
socketio.init_app(app)

app.config['SECRET_KEY'] = 'secret!'

@app.route('/')
def index():
    """Serve the main page."""
    return render_template('simple_delivery.html')

@app.route('/export-excel')
def export_excel():
    """Export simulation data to Excel."""
    try:
        # Check if this is an automatic download
        auto_download = request.args.get('auto', 'false').lower() == 'true'
        
        # Generate Excel file
        excel_buffer = generate_excel_export()
        
        # Set filename with timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f"simulation_data_{timestamp}.xlsx"
        
        # Send file to client
        return send_file(
            excel_buffer,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        logger.error(f"Error exporting Excel: {e}")
        return {"error": str(e)}, 500

@socketio.on('set_mode')
def handle_mode(mode):
    """Handle simulation mode change request."""
    try:
        # Handle both string and object mode parameters
        mode_value = mode.get('mode', mode) if isinstance(mode, dict) else mode
        
        if mode_value in ['network', 'fleet']:
            delivery_state.simulation_mode = mode_value
            socketio.emit('mode_updated', {'mode': delivery_state.simulation_mode})
        else:
            socketio.emit('simulation_error', {'error': "Invalid mode value"})
    except Exception as e:
        socketio.emit('simulation_error', {'error': str(e)})

@socketio.on('set_platforms')
def handle_platforms(platforms):
    """Handle platform selection for fleet mode."""
    try:
        # Only apply platform filtering in fleet mode
        if delivery_state.simulation_mode != 'fleet':
            logger.info("Platform selection ignored in non-fleet mode")
            return
            
        # Set environment variable for platform filtering
        platform_list = platforms.split(',') if isinstance(platforms, str) else platforms
        platforms_str = ','.join(platform_list)
        
        # Store the selected platforms in environment variable
        os.environ['SIMPY_PLATFORMS'] = platforms_str
        
        logger.info(f"Platform selection updated: {platforms_str}")
        socketio.emit('platforms_updated', {'platforms': platforms_str})
    except Exception as e:
        logger.error(f"Error setting platforms: {e}")
        socketio.emit('simulation_error', {'error': str(e)})

@socketio.on('get_simulation_state')
def handle_get_simulation_state(callback=None):
    """Handle request for current simulation state."""
    try:
        state = {
            'is_running': delivery_state.is_running,
            'is_paused': delivery_state.is_paused,
            'current_mode': delivery_state.simulation_mode,
            'speed': delivery_state.speed
        }
        
        # If there's a callback, send the state to the callback
        if callback and callable(callback):
            callback(state)
        else:
            # For backward compatibility, emit event if no callback
            socketio.emit('simulation_state', state)
            
    except Exception as e:
        logger.error(f"Error getting simulation state: {e}")
        socketio.emit('simulation_error', {'error': str(e)})

@socketio.on('start_simulation')
def handle_start_simulation():
    """Handle simulation start request."""
    try:
        if not delivery_state.is_running:
            delivery_state.is_running = True
            delivery_state.is_paused = False

            # Reset metrics
            delivery_state.metrics = {
                'total_orders': 0,
                'completed_orders': 0,
                'active_riders': 0,
                'available_riders': 0,
                'rider_stats': {},
                'platform_stats': {},
                'simulation_mode': delivery_state.simulation_mode
            }

            # Start simulation process in a separate thread
            import threading
            thread = threading.Thread(target=simulation_thread)
            thread.daemon = True
            thread.start()

            # Emit state update
            handle_get_simulation_state()
            socketio.emit('simulation_started')

        else:
            socketio.emit('simulation_error', {'error': "Simulation is already running"})

    except Exception as e:
        logger.error(f"Error starting simulation: {e}")
        socketio.emit('simulation_error', {'error': str(e)})

@socketio.on('stop_simulation')
def handle_stop_simulation():
    """Handle simulation stop request.
    
    This is no longer used by the frontend but kept for internal server use.
    """
    try:
        if delivery_state.is_running:
            delivery_state.is_running = False
            delivery_state.is_paused = False
            delivery_state.current_simulation_time = None  # Reset simulation time
            
            # Mark simulation as completed for terminal indicator
            if hasattr(socketio, 'simulation_completed'):
                socketio.simulation_completed = True
            
            # Emit state update
            handle_get_simulation_state()
            socketio.emit('simulation_paused')  # Send pause event instead of stopped
        else:
            socketio.emit('simulation_error', {'error': "Simulation is not running"})
    except Exception as e:
        logger.error(f"Error stopping simulation: {e}")
        socketio.emit('simulation_error', {'error': str(e)})

@socketio.on('pause_simulation')
def handle_pause_simulation():
    """Handle simulation pause request."""
    try:
        # ENHANCED STATE HANDLING: Allow pausing if simulation is running, even if already in paused state
        # This handles cases where simulation logic might have set is_paused=True but UI still shows running
        if delivery_state.is_running:
            if not delivery_state.is_paused:
                logger.info("Simulation paused by user")
            else:
                logger.info("Simulation already paused, refreshing UI state")
                
            # Ensure paused state is set
            delivery_state.is_paused = True
            
            # Emit state update
            handle_get_simulation_state()
            socketio.emit('simulation_paused')
        else:
            socketio.emit('simulation_error', {'error': "Cannot pause: simulation is not running"})

    except Exception as e:
        logger.error(f"Error pausing simulation: {e}")
        socketio.emit('simulation_error', {'error': str(e)})

@socketio.on('resume_simulation')
def handle_resume_simulation():
    """Handle simulation resume request."""
    try:
        if delivery_state.is_running and delivery_state.is_paused:
            delivery_state.is_paused = False
            logger.info("Simulation resumed")
            
            # Emit state update
            handle_get_simulation_state()
            socketio.emit('simulation_resumed')
        else:
            socketio.emit('simulation_error', {'error': "Cannot resume: simulation is not running or not paused"})

    except Exception as e:
        logger.error(f"Error resuming simulation: {e}")
        socketio.emit('simulation_error', {'error': str(e)})

@socketio.on('set_speed')
def handle_speed(speed):
    """Handle speed change request."""
    try:
        logger.info(f"Received speed change request: {speed}")
        delivery_state.speed = float(speed)
        logger.info(f"Updated simulation speed to: {delivery_state.speed}")
        socketio.emit('speed_updated', {'speed': delivery_state.speed})
    except ValueError:
        logger.error("Invalid speed value received")
        socketio.emit('simulation_error', {'error': "Invalid speed value"})

@socketio.on('get_predicted_hotspots')
def handle_get_predicted_hotspots():
    """Get predicted hotspots and rider positions for visualization."""
    try:
        from .hotspot import hotspot_manager
        import h3
        
        # Get predicted hotspots
        predicted_hotspots = hotspot_manager.get_predicted_hotspots(look_ahead_minutes=30)
        
        # Format hotspots for frontend
        formatted_hotspots = []
        for hex_id, count in predicted_hotspots.items():
            lat, lng = h3.cell_to_latlng(hex_id)
            # Use default confidence if prediction_confidence doesn't exist
            confidence = getattr(hotspot_manager, 'prediction_confidence', {}).get(hex_id, 0.5)
            
            formatted_hotspots.append({
                'hex_id': hex_id,
                'lat': lat,
                'lng': lng,
                'predicted_orders': count,
                'confidence': confidence
            })
        
        # Get available rider positions
        rider_positions = []
        for rider_id, rider in delivery_state.riders.items():
            if rider.get('status') == 'available':
                rider_positions.append({
                    'rider_id': rider_id,
                    'lat': rider['current_lat'],
                    'lng': rider['current_lon'],
                    'in_repositioning': rider.get('in_repositioning', False)
                })
        
        # Return combined data
        return {
            'hotspots': formatted_hotspots,
            'riders': rider_positions,
            'success': True
        }
    except Exception as e:
        logger.error(f"Error getting predicted hotspots: {e}")
        return {
            'success': False,
            'error': str(e)
        }

@socketio.on('get_ml_hotspots')
def handle_get_ml_hotspots():
    """Get ML-enhanced hotspot predictions for H3 visualization."""
    try:
        from .hotspot import hotspot_manager
        from .utils import simpy_now_to_datetime
        
        # Get current simulation time for logging
        current_sim_time = None
        if delivery_state.env:
            current_sim_time = simpy_now_to_datetime(delivery_state.env.now)
        else:
            from datetime import datetime
            current_sim_time = datetime.now()
        
        logger.info(f"ML hotspots request received. ML enabled: {hotspot_manager.ml_enabled}, Simulation time: {current_sim_time.strftime('%H:%M:%S') if current_sim_time else 'unknown'}")
        
        # Get ML-enhanced hotspots
        ml_hotspots = hotspot_manager.get_ml_enhanced_hotspots(look_ahead_minutes=30)
        
        logger.info(f"Returning {len(ml_hotspots)} hotspots to frontend at simulation time {current_sim_time.strftime('%H:%M:%S') if current_sim_time else 'unknown'}")
        
        # Emit to all clients
        socketio.emit('ml_hotspots_update', {
            'hotspots': ml_hotspots,
            'ml_enabled': hotspot_manager.ml_enabled,
            'simulation_time': current_sim_time.strftime('%Y-%m-%d %H:%M:%S') if current_sim_time else None,
            'success': True
        })
        
        return {
            'hotspots': ml_hotspots,
            'ml_enabled': hotspot_manager.ml_enabled,
            'success': True
        }
    except Exception as e:
        logger.error(f"Error getting ML hotspots: {e}")
        import traceback
        logger.error(traceback.format_exc())
        socketio.emit('ml_hotspots_update', {
            'success': False,
            'error': str(e)
        })
        return {
            'success': False,
            'error': str(e)
        }

@app.route('/api/metrics', methods=['GET'])
def get_metrics():
    """API endpoint to get current metrics."""
    try:
        # Get and return current metrics using the new metrics system
        from .metrics.adapters import update_metrics
        metrics = update_metrics()
        
        # Log key metrics to help with debugging
        logger.info(f"API /metrics: Total orders: {metrics.get('total_orders', 0)}, Completed: {metrics.get('completed_orders', 0)}")
        logger.info(f"API /metrics: Active riders: {metrics.get('active_riders', 0)}, Available: {metrics.get('available_riders', 0)}")
        logger.info(f"API /metrics: Total riders created: {metrics.get('total_riders_created', 0)}")
        
        return jsonify(metrics)
    except Exception as e:
        logger.error(f"Error fetching metrics: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/metrics/comparison', methods=['GET'])
def get_metrics_comparison():
    """API endpoint to get metrics comparison between fleet and network modes."""
    try:
        # Calculate hypothesis metrics using the new metrics system
        from .metrics.adapters import calculate_hypothesis_metrics, update_metrics
        hypothesis_metrics = calculate_hypothesis_metrics()
        
        # Get the metrics from the delivery state
        fleet_metrics = delivery_state.fleet_food_metrics
        # Use the adapter to get formatted metrics
        network_metrics = update_metrics()
        
        if not fleet_metrics:
            return jsonify({"error": "Fleet mode metrics not available"}), 404
            
        # Prepare comparison data
        comparison = {
            "fleet_metrics": fleet_metrics,
            "network_metrics": network_metrics,
            "hypothesis_metrics": hypothesis_metrics
        }
        
        return jsonify(comparison)
    except Exception as e:
        logger.error(f"Error comparing metrics: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/metrics/export', methods=['GET'])
def export_metrics():
    """API endpoint to export metrics data to JSON."""
    try:
        # Get metrics and hypothesis data using the new metrics system
        from .metrics.adapters import update_metrics, calculate_hypothesis_metrics
        metrics = update_metrics()
        hypothesis_metrics = calculate_hypothesis_metrics()
        
        # Combine data
        export_data = {
            "metrics": metrics,
            "hypothesis_metrics": hypothesis_metrics,
            "fleet_metrics": delivery_state.fleet_food_metrics,
            "network_metrics": metrics,
            "timestamp": datetime.now().isoformat()
        }
        
        # Return JSON data
        return jsonify(export_data)
    except Exception as e:
        logger.error(f"Error exporting metrics: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/metrics/config', methods=['GET', 'POST'])
def metrics_config():
    """API endpoint to get or update metrics configuration."""
    try:
        if request.method == 'GET':
            # Return current config
            config = {
                "simulation_mode": delivery_state.simulation_mode,
                "speed": delivery_state.speed,
                "is_running": delivery_state.is_running,
                "is_paused": delivery_state.is_paused
            }
            return jsonify(config)
        else:
            # Update config
            data = request.get_json()
            if 'simulation_mode' in data:
                delivery_state.simulation_mode = data['simulation_mode']
            if 'speed' in data:
                delivery_state.speed = float(data['speed'])
                
            return jsonify({"status": "success"})
    except Exception as e:
        logger.error(f"Error with metrics config: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/metrics/network', methods=['GET'])
def get_network_metrics():
    """API endpoint to get network mode metrics."""
    try:
        # Use the new centralized metrics system
        from .metrics.network import get_network_mode_metrics
        network_metrics = get_network_mode_metrics()
            
        return jsonify(network_metrics)
    except Exception as e:
        logger.error(f"Error getting network mode metrics: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/api/metrics/refresh', methods=['GET'])
def refresh_metrics():
    """API endpoint to refresh the metrics data with sample data if needed."""
    try:
        # Update time metrics with sample data to ensure we have visualization
        from .metrics.time_metrics import update_specialized_time_metrics
        from .metrics.network import get_network_mode_metrics
        
        # Update time metrics
        update_specialized_time_metrics()
        
        # Get metrics which will generate sample data if needed
        get_network_mode_metrics()
        
        return jsonify({"status": "success", "message": "Metrics refreshed with sample data for visualization"})
    except Exception as e:
        logger.error(f"Error refreshing metrics: {e}")
        return jsonify({"error": str(e)}), 500

@socketio.on('get_network_metrics')
def handle_get_network_metrics():
    """Handle request for latest network mode metrics."""
    try:
        # Get the latest network metrics
        from .metrics.network import get_network_mode_metrics
        network_metrics = get_network_mode_metrics()
        
        # Emit directly to the requesting client
        socketio.emit('network_mode_metrics_update', network_metrics)
        logger.info("Emitted network metrics in response to client request")
    except Exception as e:
        logger.error(f"Error getting network metrics: {e}")
        socketio.emit('error', {'message': f"Error fetching metrics: {str(e)}"})

def run_app():
    """Start the Flask-SocketIO application."""
    try:
        # Ensure static directory exists
        static_dir = Path(__file__).parent / 'static'
        static_dir.mkdir(exist_ok=True)

        # Test OSRM connection
        test_route = get_route(18.5204, 73.8567, 18.5204, 73.8567)
        if test_route:
            logger.info("OSRM connection test successful")
        else:
            logger.error("OSRM connection test failed")

        # Display frontend URL in terminal
        print("\n\033[1;32m✓ Frontend available at: http://127.0.0.1:8001\033[0m")
        
        # Run the server with socketio
        # Note: monkey patching is already done in simple_delivery.py
        logger.info("Starting Flask-SocketIO server with eventlet")
        socketio.run(
            app, 
            host='127.0.0.1', 
            port=8001,
            debug=False,  # Disable debug to avoid reloader threads
            use_reloader=False,  # Explicitly disable reloader
            log_output=False,    # Disable default logging
            allow_unsafe_werkzeug=True  # Explicitly allow Werkzeug server in this context
        )

    except Exception as e:
        logger.error(f"Error starting server: {e}")
        raise