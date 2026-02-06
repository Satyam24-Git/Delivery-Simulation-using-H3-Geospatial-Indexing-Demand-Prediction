# socket_manager.py
from flask_socketio import SocketIO

# Initialize with comprehensive settings for stability but disable verbose logging.
# Use threading async_mode to avoid eventlet/greenlet issues with free-threaded Python.
socketio = SocketIO(
    cors_allowed_origins="*",
    async_mode="threading",
    logger=False,
    engineio_logger=False,
    ping_timeout=120,
    ping_interval=25,
    max_http_buffer_size=1024 * 1024 * 10,  # 10MB buffer size
    websocket_ping_interval=10,  # More frequent pings for WebSockets
    websocket_ping_timeout=30,   # More conservative timeout
)