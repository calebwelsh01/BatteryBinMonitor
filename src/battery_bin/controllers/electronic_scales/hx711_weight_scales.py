import platform
import random
import time
import logging
from battery_bin.config.app_config import AppConfig
from battery_bin.controllers.electronic_scales.electronic_weight_scales import ElectronicWeightScales
from utils import get_project_root

PY_PROJECT_ROOT = get_project_root()

MACHINE=platform.machine().lower()
if MACHINE == "aarch64":
    import RPi.GPIO as GPIO                # import GPIO
    GPIO.setmode(GPIO.BCM)                 # set GPIO pin mode to BCM numbering
    from hx711 import HX711

SCALES_SIMULATOR=f"{PY_PROJECT_ROOT}/webserver/bin/electronic_weight_scales_simulator.js"

class HX711WeightScales(ElectronicWeightScales):
    DEFAULT_CHANNEL='A'
    DEFAULT_GAIN=128

    def __init__(self,
                 app_config:AppConfig,
                 dout_pin, 
                 pd_sck_pin,
                 mode="hardware",
                 zero_weight_reading = float("-inf"),
                 weight_convert_ratio=150.0,
                 cycle_activation_threshold=1000.0,
                 zero_weight_within_range=500.0,
                 server_url="http://localhost:3000",
                 thread_interval=0.2
                 ):
        super().__init__(
                         app_config,
                         dout_pin,
                         pd_sck_pin,
                         mode=mode,
                         zero_weight_reading=zero_weight_reading,
                         weight_convert_ratio=weight_convert_ratio,
                         cycle_activation_threshold=cycle_activation_threshold,
                         zero_weight_within_range=zero_weight_within_range,
                         server_url=server_url,
                         thread_interval=thread_interval
                         )
        self._device = None
        self.command_to_run = ["node", SCALES_SIMULATOR]

        if MACHINE == "aarch64":
            if self._mode != "simulate":
                self._device = HX711(
                        dout_pin=self._dout_pin,
                        pd_sck_pin=self._pd_sck_pin,
                        channel=HX711WeightScales.DEFAULT_CHANNEL,
                        gain=HX711WeightScales.DEFAULT_GAIN,
                    )

                self._device.reset()
            else:
                self._device = { "device":"fake_device"}

        if MACHINE == 'x86_64':
            self._device = { "device":"fake_device"}

        if (self.zero_weight_reading == float("-inf")):
            self._zero_weight_reading = self.get_reading(number_of_hx711_readings=10)
            # print(f">> Initial Zero Weight Reading: {self._zero_weight_reading}")

        self.start()

    if MACHINE == "aarch64":
        def get_reading(self, number_of_hx711_readings=3):
            value = None

            try:
                if(self._mode != "simulate"):
                    readings = self.device.get_raw_data(times=number_of_hx711_readings)

                    value = self._average_readings(readings)
                else:
                    value = float(self._run("get", "reading"))
                    time.sleep(1)

                return value

            except Exception as e:
                print(f"ERROR HX711WeightScales unable to start: {e}")
                
    else: # Always provide Electronic Weight Simulator values for "x86_64"
        def get_reading(self, number_of_hx711_readings=3):
            value = float(self._run("get", "reading"))
            time.sleep(1)
            return value

    def _average_readings(self,readings:list) -> float:
        sum:float=0
        for read in readings:
            sum = sum + float(read)

        avg = sum / float(len(readings))

        return round(avg, 0)

    def __del__(self):
        if MACHINE == "aarch64":
            import RPi.GPIO as GPIO
            GPIO.cleanup([self._dout_pin,self._pd_sck_pin])  # always do a GPIO cleanup in your scripts!
