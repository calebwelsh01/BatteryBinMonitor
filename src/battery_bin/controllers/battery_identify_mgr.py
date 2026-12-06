import base64
from datetime import datetime, timezone
import json
import threading
import time
import requests
import logging
from collections import deque
from utils import Worker
from openai import OpenAI

DEFAULT_OPENAI_TIMEOUT = 30.0
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"

# Handles the updating of browser client for run_cycle stages
class BatteryIdentifyManager:
    # Define statuses for client panels
    STAGE_STATUSES = ['not_running','active', 'skipped', 'denied', 'done', 'awaiting']

    # Define stages as constants
    STAGE_START=0
    STAGE_IMG_CAPTURE=1
    STAGE_AI_IDENTIFY=2
    STAGE_IMG_UPLOAD=3
    STAGE_DROP=4
    STAGE_COMPLETE=5
    STAGE_AWAITING=6
    STAGE_RESET=7

    BATTERY_IDENTIFY_STAGES={
        STAGE_START:["Starting","Activation has been triggered"],
        STAGE_IMG_CAPTURE:["Capturing","Taking picture of images of object"],
        STAGE_AI_IDENTIFY:["Identifying","Determining if the object is a battery"],
        STAGE_IMG_UPLOAD:["Uploading","Uploading image data to database"],
        STAGE_DROP:["Dropping","Dropping battery into bin"],
        STAGE_COMPLETE:["Complete","Completed process"],
        STAGE_AWAITING:["Awaiting","Waiting for activiation"],
        STAGE_RESET:["Reset","Resetting User Interface"]
    }

    BLANK_SESSION={
                    "activation": None,
                    "status":"not_running",  # run_cycle / application status
                    "stages": [], # listing of all statuses for all stages
                    "message":"Waiting for activiation",  # message for run_cycle / application
                    "error":False,  # Indicate an error for the run_cycle / application
                    "drop_count":0, # Count of number of batteries dropped in bin
                    "weight_grams":0.0  # Weight of object in grams for electronic scales
                }


    def __init__(self,
                 activation_type:str, # button, scales
                 base_url, 
                 poll_interval: float = 0.1,
                 debounce_seconds: float = 0.05,
                ) -> None:
        self._activation_type = activation_type
        self.base_url = base_url.rstrip("/")
        self._session = requests.Session()
        # Set default headers
        self._session.headers.update({'Content-Type': 'application/json'})
        self._battery_identifier_session = BatteryIdentifyManager.BLANK_SESSION
        self._battery_identifier_session["activation"] = activation_type
        self._openai_client = None
        self._openai_model = None
        self.run_cycle_worker = None
        self._stage_history = deque(maxlen=50)
        self._run_cycle=False
        self._cycle_running=False
        self._stop_event = threading.Event()
        self._watch_thread = None
        self.poll_interval = poll_interval
        self.debounce_seconds = debounce_seconds

    def __del__(self):
        self.close()

    @property
    def battery_identifier_session(self):
        return self._battery_identifier_session

    @battery_identifier_session.setter
    def battery_identifier_session(self, session_settings):
        self._battery_identifier_session = session_settings

    @property
    def run_cycle(self) -> bool:
        return self._run_cycle
        
    @run_cycle.setter
    def run_cycle(self,run_cycle:bool):
        self._run_cycle = run_cycle
        
    @property
    def cycle_running(self) -> bool:
        return self._cycle_running
        
    @cycle_running.setter
    def cycle_running(self,cycle_running:bool):
        self._cycle_running = cycle_running

    @property
    def openai_client(self) -> OpenAI|None:
        return self._openai_client
        
    def set_openai_client(self,openai_api_key:str, openai_model=DEFAULT_OPENAI_MODEL, timeout=DEFAULT_OPENAI_TIMEOUT):
        self._openai_model = openai_model
        self._openai_client = OpenAI(api_key=openai_api_key, timeout=timeout)

    # ===========================================================================
    # OpenAI identification
    # ===========================================================================
    def identify_battery(self,mode:str,image_paths: list) -> dict:
        """Send all images in one request; return is_battery, battery_type,
        reasoning and guess."""

        # print(f"#### identify_battery mode: {mode}")

        if (self._openai_client is None and mode != "simulate"):
            raise RuntimeError("No OpenAI Client given!")

        battery_identify_result = {
            "is_battery": False,
            "battery_type": "unknown",
            "reasoning": "",
            "guess": "unknown",
        }

        if (mode != "simulate" and self._openai_client is not None):
            if len(image_paths) > 1:
                intro = (
                    "You are looking at multiple photos, possibly of the SAME battery "
                    "taken from different angles/cameras. Use all images together to "
                    "determine whether they show a battery, and if so, what type.\n\n"
                )
                reasoning_hint = (
                    "brief explanation, noting details from each image if relevant "
                    "(e.g. a label only visible from one angle)"
                )
            else:
                intro = "Is this a battery? If so, what type?\n\n"
                reasoning_hint = "brief explanation"

            prompt = (
                intro
                + "Respond with ONLY a JSON object (no markdown fences, no extra text) "
                "in exactly this format:\n"
                "{\n"
                '  "is_battery": true or false,\n'
                '  "battery_type": "the battery type if is_battery is true (e.g. AA, '
                '9V, CR2032), or \\"unknown\\" if unclear, or \\"none\\" if not a '
                'battery",\n'
                f'  "reasoning": "{reasoning_hint}",\n'
                '  "guess": "your best guess at the SPECIFIC battery type/format, '
                "even if not confident enough to put in battery_type - a short "
                'code/label only, no sentences (e.g. \\"18650\\", \\"21700\\", '
                '\\"lead-acid\\", \\"CR2032\\", \\"AAA\\"), or \\"unknown\\" if you '
                'really cannot narrow it down"\n'
                "}"
            )

            content = [{"type": "text", "text": prompt}]
            for path in image_paths:
                with open(path, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode("utf-8")
                content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})

            response = self._openai_client.chat.completions.create(
                model=self._openai_model,
                messages=[{"role": "user", "content": content}],
                max_tokens=450,
                response_format={"type": "json_object"},
            )

            raw = response.choices[0].message.content
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as e:
                raise RuntimeError(f"Model did not return valid JSON: {e}\nRaw response: {raw}")

            is_battery = bool(parsed.get("is_battery", False))

            battery_identify_result = {
                "is_battery": is_battery,
                "battery_type": str(parsed.get("battery_type", "unknown")).strip() if is_battery else "none",
                "reasoning": str(parsed.get("reasoning", "")).strip(),
                "guess": str(parsed.get("guess", "")).strip() or "unknown",
            }

        return battery_identify_result

    def create_run_cycle_worker(self,target,worker_args):
        if (self.run_cycle_worker is not None):
            raise RuntimeError("ERROR BatteryIdentifyManager run_cycle_worker exists")
        self.run_cycle_worker = Worker(target=target,args=worker_args)
        # print(f"create_run_cycle_worker: {self.run_cycle_worker}")
        self.run_cycle_worker.start()
        self.run_cycle_worker.is_running

    def kill_run_cycle_worker(self):
        # print(f"{datetime.now()}: BatteryIdentifyManager kill_run_cycle_worker")
        if (self.run_cycle_worker is not None):
            self.run_cycle_worker.kill()
            self.run_cycle_worker.join()
            # if not self.run_cycle_worker.is_running:
            #     print(f"{datetime.now()}: Killed {self.run_cycle_worker}")
            self.run_cycle_worker.is_running
        self.run_cycle_worker = None


    def on_cycle_completed(self,callback) -> None:
        """Call callback when an `_cycle_running` changes from True to False."""
        if self._watch_thread and self._watch_thread.is_alive():
            raise RuntimeError("A BatteryIdentifyManager watcher is already running")

        # print(f"{datetime.now()}: BatteryIdentifyManager setting on_cycle_completed self._cycle_running: {self._cycle_running} {callback}")

        self._stop_event.clear()

        def watch():
            stable = not self._cycle_running
            candidate = stable
            candidate_since = time.monotonic()

            while not self._stop_event.wait(self.poll_interval):
                current = not self._cycle_running

                if current != candidate:
                    candidate = current
                    candidate_since = time.monotonic()
                elif (
                    candidate != stable
                    and time.monotonic() - candidate_since >= self.debounce_seconds
                ):
                    was_active = stable
                    stable = candidate
                    if stable and not was_active:
                        # print(f"{datetime.now()}: BatteryIdentifyManager on_cycle_completed changed {was_active}")
                        callback()

        self._watch_thread = threading.Thread(target=watch,daemon=True)
        self._watch_thread.start()

    def close(self) -> None:
        self._stop_event.set()
        if self._watch_thread:
            self._watch_thread.join()

    @property
    def current_stage(self):
        last_item = self._battery_identifier_session["stages"][-1] if self._battery_identifier_session["stages"] else None
        return last_item["stage"] if last_item is not None else None

    @property
    def current_status(self):
        return self._battery_identifier_session["status"]

    @property
    def current_state(self):
        app_activation = self._battery_identifier_session["activation"]
        app_status = self._battery_identifier_session["status"]
        stages=list(self._stage_history)
        app_message = self._battery_identifier_session["message"]
        app_error = self._battery_identifier_session["error"]
        app_drop_count = self._battery_identifier_session["drop_count"]
        app_weight = self._battery_identifier_session["weight_grams"]

        current_state = {
            "activation": app_activation,
            "status": app_status,
            "stages": stages,
            "message": app_message,
            "error": app_error,
            "drop_count":app_drop_count,
            "weight_grams":app_weight
        }
        return current_state

    # Send the current state to server
    def post_status(self):
        try:
            # print(f"post_status : sending to '/api/battery/identify/status' {self.current_state}")
            self.post('/api/battery/identify/status',
                        self.current_state
                    )
        except requests.RequestException as error:
            print(f"BatteryIdentifyManager API request failed: {error}")

    def set_session_next_stage(self, stage_id:int, send_status_update=True):
        next_session = BatteryIdentifyManager.BLANK_SESSION
        next_session["activation"] = self._activation_type
        next_session["status"] = "active"
        next_session["stages"] = self._battery_identifier_session["stages"]
        next_session["message"] = BatteryIdentifyManager.BATTERY_IDENTIFY_STAGES[stage_id][1]

        if (stage_id == BatteryIdentifyManager.STAGE_AWAITING):
            if (self._activation_type == 'button'):
                next_session["message"] = "Awaiting button press"
            if (self._activation_type == 'scales'):
                next_session["message"] = "Awaiting object on scales"
                self._battery_identifier_session["weight_grams"] = 0
        next_session["weight_grams"] = self._battery_identifier_session["weight_grams"]
        next_session["error"] = False
        next_session["drop_count"] = self._battery_identifier_session["drop_count"]

        self._battery_identifier_session = next_session
        logging.info(f"******* RUN_CYCLE STAGE: {BatteryIdentifyManager.BATTERY_IDENTIFY_STAGES[stage_id][0]}")

        if (send_status_update):
            self._send_stage_status_update(stage_id)

    def set_session_prop(self, stage_id:int, prop:str, prop_value:any):
        # self._battery_identifier_session["stage"] = BatteryIdentifyManager.BATTERY_IDENTIFY_STAGES[stage_id][0]

        if (prop == "drop_count"):
            if (prop_value == "increase"):
                drop_count = self._battery_identifier_session["drop_count"]
                self._battery_identifier_session["drop_count"] = drop_count + 1
            return

        if (prop == "weight_grams"):
            self.weight_grams = float(prop_value)
            return
        
        if (prop == "status"):
            if (prop_value not in BatteryIdentifyManager.STAGE_STATUSES):
                raise RuntimeError(f"ERROR BatteryIdentifierManager Status is not valid {prop_value}")
                
        self._battery_identifier_session[prop] = prop_value

    def update_session_status(self, stage_id:int, app_status='stage_update'):
        self._send_stage_status_update(stage_id,app_status)

    def _send_stage_status_update(self, stage_id:int,app_status='stage_update'):
        app_activation = self._battery_identifier_session["activation"]
        stage_status = self._battery_identifier_session["status"]
        stage_name=BatteryIdentifyManager.BATTERY_IDENTIFY_STAGES[stage_id][0]
        stage_message = self._battery_identifier_session["message"]
        stage_error = self._battery_identifier_session["error"]

        app_status = stage_status
        if (stage_id == BatteryIdentifyManager.STAGE_AWAITING):
            app_status = "awaiting"
        app_message = stage_message
        app_error=stage_error
        app_drop_count = self._battery_identifier_session["drop_count"]
        app_weight = self._battery_identifier_session["weight_grams"]

        self._stage_history.append(
            { 
              "status": stage_status,
              "stage": stage_name,
              "message":stage_message,
              "error":stage_error,
              "drop_count":app_drop_count,
              "weight_grams":app_weight,
              "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            )

        try:
            self.post('/api/battery/identify/status',
                            {
                                "activation": app_activation,
                                "status": app_status,
                                "stages": list(self._stage_history),
                                "message": app_message,
                                "error": app_error,
                                "drop_count":app_drop_count,
                                "weight_grams":app_weight,
                                "timestamp": datetime.now(timezone.utc).isoformat(),
                            }
                    )
        except requests.RequestException as error:
            print(f"ERROR BatteryIdentifyManager API request failed: {error}")

    def get(self, path, **params):
        try:
            response = self._session.get(
                f"{self.base_url}{path}",
                params=params,
                timeout=5,
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"ERROR BatteryIdentifyManager ApiClient GET request failed: {e}")

    def post(self, path, data):
        try:
            response = self._session.post(
                f"{self.base_url}{path}",
                json=data
                )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            print(f"ERROR BatteryIdentifyManager ApiClient POST request failed: {e}")