import time
import logging
import socketio
import threading
import requests
from queue import Queue
from datetime import datetime, timezone
from battery_bin.config.app_config import AppConfig
from utils import CommandLineCommand

DEBUG=False

class ElectronicWeightScales(CommandLineCommand):
    def __init__(self,
                 app_config:AppConfig,
                 dout_pin, 
                 pd_sck_pin,
                 mode="hardware",
                 zero_weight_reading=float("-inf"),
                 weight_convert_ratio:float=150.0,
                 cycle_activation_threshold=1000.0,    # Threshold for which scale readings will trigger a run_cycle
                 zero_weight_within_range=500.0,         # Range for which readings will be considered zero_weight_reading 
                 server_url="http://localhost:3000", 
                 thread_interval=0.2
                 ):
        self.sio = socketio.Client(reconnection=True)
        self._session = requests.Session()
        self._app_config = app_config

        self._dout_pin=dout_pin
        self._pd_sck_pin=pd_sck_pin
        self._weight_convert_ratio:float=weight_convert_ratio
        self._cycle_activation_threshold=cycle_activation_threshold
        self._zero_weight_within_range = zero_weight_within_range
        self._zero_weight_reading = zero_weight_reading
        self.thread_interval = thread_interval
        self.do_readings = True
        self._events = Queue()
        self.stop_event = threading.Event()
        self.server_url=server_url
        self.thread = None
        self._device = None
        self._mode=mode

        logging.info(f"SCALES_ZERO_WEIGHT_READING: {self._zero_weight_reading}")
        logging.info(f"SCALES_WEIGHT_CONVERT_RATIO: {self._weight_convert_ratio}")
        logging.info(f"SCALES_CYCLE_ACTIVATION_THRESHOLD: {self._cycle_activation_threshold}")
        logging.info(f"SCALES_ZERO_WEIGHT_RANGE: {self._zero_weight_within_range}")
        # Don't start from the base class as the child class needs to set the zero weight reading

    @property
    def device(self) -> HX711 | dict | None:
        return self._device
    
    def start(self):
        self.connect()

        self.thread = threading.Thread(target=self._read_loop, daemon=True)
        self.thread.start()

    def connect(self):
        self.sio.connect(self.server_url)
        self.stop_event.clear()

    def stop(self):
        self.stop_event.set()

        if self.thread:
            self.thread.join(timeout=2)

        self.sio.disconnect()

    def get_weight(self, reading) -> float:
        return abs(self.get_zeroed_reading(reading) / self._weight_convert_ratio)

    def get_lastvalue_diff(self,last_value:float,value:float) -> float:
        return abs(self.get_zeroed_reading(value) - self.get_zeroed_reading(last_value))

    def get_zeroed_reading(self, value:float) -> float:
        return abs(value - self._zero_weight_reading)

    def exceeds_threshold(self,last_value,value):
        if(isinstance(last_value, float) and isinstance(value, float)):
            return abs(self.get_zeroed_reading(value) - self.get_zeroed_reading(last_value)) >= self._cycle_activation_threshold

        return None

    # Override in child class
    def get_reading(self, number_of_hx711_readings=2):
        # Replace with the read call for the HX711 library you use.
        return "PROVIDE READING METHOD"

    @property
    def zero_weight_reading(self) -> float:
        return self._zero_weight_reading

    def reset_to_zero_weight_reading(self, object_placed:bool):
        self._last_sent = self.zero_weight_reading
        if (not object_placed):
            self._set_simulator_weight_zero()

        delay = 5
        # logging.info(f"reset_to_zero_weight_reading: {self._last_sent}")
        logging.info(f"     Setting scales to zero reading - Waiting for {delay} seconds")
        time.sleep(delay)
        
        self.do_readings = True

    def _set_simulator_weight_zero(self):
        if (self._mode == "simulate"):
            try:
                response = self._session.post(
                    f"{self._app_config.webserver_url}{'/simulate/scales/weight'}",
                    json={ "weight_grams": 0 }
                    )
                response.raise_for_status()
                logging.info("Simulator weight set to zero")
                return response.json()
            except Exception as e:
                print(f"ERROR ElectronicWeightScales posting {e}") 

    def _read_loop(self):
        self._last_sent = self.zero_weight_reading

        while not self.stop_event.is_set():
            if (self._last_sent == float("-inf")):
                self.do_readings = False

            try:
                if(self.device is not None and self.do_readings):
                    value = self.get_reading(5)

                    # if(isinstance(self._last_sent, float) and isinstance(value, float)):
                    #     print(f"self._last_sent: {self._last_sent:.0f}  value: {value:.0f}  diff: {self.get_lastvalue_diff(self._last_sent,value):.0f}    threshold: {self._cycle_activation_threshold:.0f}   zero_weight: {self.zero_weight_reading:.0f}")
                    # else:
                    #     print(f"self._last_sent: {self._last_sent:.0f}  value: {value:.0f}  threshold: {self._cycle_activation_threshold:.0f}")

                    if self._last_sent != float("-inf") and self.exceeds_threshold(self._last_sent,value):
                        settle_time=2
                        time.sleep(settle_time)
                        value = self.get_reading(10)

                        # if(isinstance(self._last_sent, float) and isinstance(value, float)):
                        #     print(f"exceeds_threshold self._last_sent: {self._last_sent}  value: {value}  diff: {self.get_lastvalue_diff(self._last_sent,value)}    threshold: {self._cycle_activation_threshold} zero_weight: {self.zero_weight_reading}")
                        # else:
                        #     print(f"exceeds_threshold self._last_sent: {self._last_sent}  value: {value}  threshold: {self._cycle_activation_threshold}")

                        # print(f"exceeds_threshold zero_weight_reading_diff: {self.get_lastvalue_diff(self.zero_weight_reading,value)}  value: {value}  zero_weight: {self.zero_weight_reading}")

                        if (self.get_zeroed_reading(value) <= self._zero_weight_within_range and value > self._last_sent):
                            # Reset self._last_sent to zero_weight_reading
                            self._last_sent = self.zero_weight_reading
                            # logging.info(f"--->>>>Reset self._last_sent: {self._last_sent}")

                            self.sio.emit("hx711_reading", {
                                    "reading": self.zero_weight_reading,
                                    "weight_grams": self.get_weight(self.zero_weight_reading),
                                    "timestamp": datetime.now(timezone.utc).isoformat(),
                                })
                        else:
                            if(value < self._last_sent and self.get_lastvalue_diff(value,self._last_sent) > self._zero_weight_within_range):
                                self.sio.emit("hx711_reading", {
                                    "reading": value,
                                    "weight_grams": self.get_weight(value),
                                    "timestamp": datetime.now(timezone.utc).isoformat(),
                                })
                                self.do_readings = False
                                self._last_sent = value

            except Exception as error:
                print(f"HX711 read failed: {error}")

            self.thread_interval = self.thread_interval if not DEBUG else 0.5
            self.stop_event.wait(self.thread_interval)