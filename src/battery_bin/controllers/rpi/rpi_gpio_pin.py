# from datetime import datetime
import platform
import subprocess
import threading
import time
import logging

from utils import get_project_root, CommandLineCommand, wait_for_change

PY_PROJECT_ROOT = get_project_root()
machine = platform.machine().lower()

RPI_SIMULATOR_PINCTRL=f"{PY_PROJECT_ROOT}/webserver/bin/raspberry_pi_simulator/pinctrl.js"

class RaspberryPiGPIOPin(CommandLineCommand):
    def __init__(
        self,
        app_mode: str,
        pin: int,
        mode: str = "input",
        pull_up: bool = True,
        active_high: bool|None = None,
        poll_interval: float = 0.1,
        debounce_seconds: float = 0.05,
    ):
        if not isinstance(pin, int) or isinstance(pin, bool) or pin < 0:
            raise ValueError(f"ERROR RaspberryPiGPIOPin: pin {type(pin)}:'{pin}' must be a non-negative BCM GPIO number")
        if mode not in {"input", "output"}:
            raise ValueError("mode must be 'input' or 'output'")

        self.keyboard_interrupt = False

        self._app_mode = app_mode
        self._pinctrl_command=["node", RPI_SIMULATOR_PINCTRL] # default to simulator executable
        self.command_to_run = self._create_pinctrl_command()

        self.pin = pin
        self.mode = mode

        # For self.mode == "output", self.active_high is used
        # If self.active_high is True (the default), the on() method will set the GPIO to HIGH.
        # If self.active_high is False, the on() method will set the GPIO to LOW
        # (the off() method always does the opposite).
        # 
        # For self.mode == "input", self.active_high is not used
        # For self.mode == "input", self.active_high is None
        self.active_high = None
        if (self.mode == "output"):
            if (active_high is None):
                raise ValueError("RaspberryPiGPIOPin active_high for output must be True or False")
            self.active_high = active_high
        if (self.mode == "input"):
            if (active_high is not None):
                raise ValueError("RaspberryPiGPIOPin active_high cannot be set for input")

        self.pull_up = pull_up if self.mode == "input" else None
        self.poll_interval = poll_interval
        self.debounce_seconds = debounce_seconds
        self._stop_event = threading.Event()
        self._watch_thread = None
        self._is_button_pressed = False

        if self.mode == "input":
            pull = "pu" if pull_up else "pd"
            self._run("set", str(pin), "ip", pull, "dh" if pull_up else "dl")
        else:
            # Configure as output and start low.
            self._run("set", str(pin), "op", "pn", "dl" if self.active_high else "dh")

    def _create_pinctrl_command(self) -> list:
        try:
            result = subprocess.run(
                ["which", "pinctrl"],
                check=True,
                capture_output=True,
                text=True,
            )
            if (machine == "aarch64") or (result.stdout == "/usr/bin/pinctrl") and self._app_mode != "simulate":
                return [result.stdout.strip('\n')]
            else:
                return ["node", RPI_SIMULATOR_PINCTRL]

        except Exception as e:
            print(f"\nERROR in RaspberryPiGPIOPin._run() Pin: {str(self.pin)}:\n\t{e}\n")

    def read(self) -> bool:
        """Return the pin's electrical level: True for high, False for low."""
        if self.mode != "input":
            raise RuntimeError("RaspberryPiGPIOPin read() is only available for input pins")
        try:
            value = self._run("lev", str(self.pin))
            if value not in {"0", "1"}:
                raise RuntimeError(f"RaspberryPiGPIOPin Unexpected pinctrl level output: {value!r}")
            
        except KeyboardInterrupt:
            self.keyboard_interrupt = True

        # except RuntimeError as err:
        #     if (self.keyboard_interrupt):
        #         print("RaspberryPiGPIOPin Runtimeerror in Keyboard Interrrupt")

        return value == "1"

    @property
    def is_active(self) -> bool:
        """For pull-up inputs, an active switch reads low; otherwise high."""
        level = self.read()
        ret_val = not level if self.pull_up else level
        return ret_val

    @property
    def is_pressed(self) -> bool:
        if self.mode != "input":
            raise RuntimeError("RaspberryPiGPIOPin is_pressed() is only available for input pins")
        return self.is_active

    def write(self, value: bool) -> None:
        if self.mode != "output":
            raise RuntimeError("RaspberryPiGPIOPin write() is only available for output pins")

        level = "dh" if value else "dl"
        self._run("set", str(self.pin), level)

    def on(self) -> None:
        self.write(True if self.active_high else False)

    def off(self) -> None:
        self.write(False if self.active_high else True)

    def wait_for_press(self, timeout=1.0, interval=0.1):
        # logging.info(f"wait_for_press - waiting is_active: {self.is_active}")
        if (not self.is_active):
            self.on_pin_changed(self._button_pressed)
            changed, value = self._wait_for_active_change(timeout=timeout, interval=interval)
            # logging.info(f"wait_for_press changed: {changed} value: {value}")
            self.close()
        
    def wait_for_release(self, timeout=1.0, interval=0.1):
        # logging.info(f"wait_for_release - waiting is_active: {self.is_active}")
        if (self.is_active):
            changed, value = self._wait_for_active_change(timeout=timeout, interval=interval)
            # logging.info(f"wait_for_release changed: {changed} value: {value}")
            self.close()

    def _button_pressed(self):
        self._is_button_pressed = self.is_active
        # logging.info(f"RaspberryPiGPIOPin _button_pressed: {self._is_button_pressed}")

    def _wait_for_active_change(self, timeout=1.0, interval=0.1):
        changed, value = wait_for_change(lambda: self.is_active, timeout=timeout, interval=interval)
        return changed, value
    
    def on_pin_changed(self,callback,trigger_on_active=True) -> None:
        """Call callback when an input changes value."""
        """The trigger for callback can be on 'active' or not 'active' pin value"""
        if self.mode != "input":
            raise RuntimeError("RaspberryPiGPIOPin on_pin_changed() is only available for input pins")
        if self._watch_thread and self._watch_thread.is_alive():
            raise RuntimeError("RaspberryPiGPIOPin A watcher is already running")

        self._stop_event.clear()

        def watch():
            stable =  not self.is_active if trigger_on_active else self.is_active
            candidate = stable
            candidate_since = time.monotonic()

            while not self._stop_event.wait(self.poll_interval):
                current = not self.is_active if trigger_on_active else self.is_active

                if current != candidate:
                    candidate = current
                    candidate_since = time.monotonic()
                elif (
                    candidate != stable
                    and time.monotonic() - candidate_since >= self.debounce_seconds
                ):
                    trigger = stable
                    stable = candidate
                    if stable and not trigger:
                        callback()

        self._watch_thread = threading.Thread(target=watch, daemon=True)
        self._watch_thread.start()

    def close(self) -> None:
        self._stop_event.set()
        if self._watch_thread:
            self._watch_thread.join(timeout=1)

