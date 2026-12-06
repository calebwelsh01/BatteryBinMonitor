import socketio
import logging
from battery_bin.config.app_config import AppConfig

class RealtimeSocket:
    def __init__(self, app_config:AppConfig):
        self._app_config=app_config
        self.sio = socketio.Client(reconnection=True)

        # Define SocketIO message types 
        self.sio.on("hx711_reading", self.on_activate_run_cycle)
        self.sio.on("activate_cycle", self.on_activate_run_cycle)
        self.sio.on("get_status", self.on_get_status)

        self._server_url=app_config.webserver_url

    def on_activate_run_cycle(self, data):
        logging.info(f"on_activate_run_cycle Received update: {data}")
        self._app_config.activate_run_cycle_handler(data)

    def on_get_status(self, data):
        # logging.info(f"Received get_status request: {data}")
        self._app_config._battery_identify_mgr.post_status()

    def start(self):
        self.connect()

    def connect(self):
        self.sio.connect(self._server_url)

    def disconnect(self):
        self.stop()

    def stop(self):
        self.sio.disconnect()