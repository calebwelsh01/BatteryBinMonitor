import platform
import subprocess
from dotenv import dotenv_values
from utils import get_project_root,is_number
from battery_bin.controllers.battery_identify_mgr import BatteryIdentifyManager
from battery_bin.controllers.db.photo_storage_mgr import PhotoStorageMgr

machine = platform.machine().lower()
if machine == "x86_64":
    from battery_bin.controllers.rpi.rpi_gpio_pin import RaspberryPiGPIOPin
if machine == "aarch64":
    from gpiozero import Button

class EnvVars:
    def __init__(self) -> None:
        self._env_config=dotenv_values(AppConfig.CONFIG_FILE_NAME)

    def values(self):
        return self._env_config

    def get(self,var_name,default_value,_type="str"):
        value = self._env_config.get(var_name,default_value)
        if (value is None):
            return value
        
        match _type:
            case "float":
                if not isinstance(value, float):
                    return float(value)
            case "int":
                if not isinstance(value, int):
                    return int(value)
            case "str":
                return value
            case "bool":
                    valid=['true','false']
                    _str = value.lower()
                    if(_str not in valid):
                        raise ValueError("ERROR EnvVars - Value must be 'true' or 'false' !")
                    return _str == 'true'
            case _:
                # Default action if no other case matches
                raise RuntimeError(f"ERROR EnvVars unknown type: {_type}")
        
        return value

class AppConfig:
    PY_PROJECT_ROOT = get_project_root()
    CONFIG_FILE_NAME=f"{PY_PROJECT_ROOT}/_battery_bin_config"

    SIMULATE_RPI_WORKING_DIR=f"{PY_PROJECT_ROOT}/hardware_simulate/raspberry_pi_simulator"
    WEBSERVER_WORKING_DIR=f"{PY_PROJECT_ROOT}/webserver"
    ACTIVATION_TYPES=['button','scales']
    MODE_TYPES=['hardware','simulate']

    def __init__(
        self,
        mode: str="hardware",
        skip_stages: list=[],
        stage_identify_return_result=False
    ):
        self._env_config=EnvVars()

        if (mode not in AppConfig.MODE_TYPES):
            raise RuntimeError(f"ERROR AppConfig: Mode value is not valid: {mode}")
        self._mode = mode

        # Set defaults 
        self.webserver_url=self._env_config.get("WEBSERVER_URL", "http://127.0.0.1:3000")
        self.cycle_activation=self._env_config.get("CYCLE_ACTIVATION",None)
        if (self.cycle_activation not in AppConfig.ACTIVATION_TYPES):
            raise RuntimeError(f"Value for CYCLE_ACTIVATION not valid: {self.cycle_activation}.")
        self.timeout_for_object_remove=self._env_config.get("TIMEOUT_FOR_OBJECT_REMOVE",30.0,"float")

        self._battery_identify_mgr:BatteryIdentifyManager|None = None
        self._photo_storage_mgr:PhotoStorageMgr|None = None
        self._openai_model = self.get("OPENAI_MODEL","gpt-4o-mini")  # "gpt-4o" for higher accuracy
        self._openai_timeout = self.get("OPENAI_TIMEOUT_S",30,"float") # Timeout allowed before register no response from OpenAI
        self.supabase_enable_uploads=self.get("SUPABASE_ENABLE_UPLOADS", "True","bool")
        self.supabase_sync_interval=self.get("SUPABASE_SYNC_INTERVAL", 5,"float")
        self.electronic_scales_zero_weight_reading=self.get("SCALES_ZERO_WEIGHT_READING", float("-inf"),"float")
        self.electronic_scales_weight_convert_ratio=self.get("SCALES_WEIGHT_CONVERT_RATIO", 150.0,"float")
        self.electronic_scales_cycle_activation_thr=self.get("SCALES_CYCLE_ACTIVATION_THRESHOLD", 1000,"float")
        self.electronic_scales_zero_weight_range=self.get("SCALES_ZERO_WEIGHT_RANGE", 500,"float")
        self._activate_button = None
        self._solenoid_activator = None
        self._cameras = []
        camera1=self._env_config.get("CAMERA1", "None")
        if (is_number(camera1)):
            self.add_camera(1,int(camera1))
        else:
            self.add_camera(1,-1)
        
        camera2=self._env_config.get("CAMERA2", "None")
        if (is_number(camera2)):
            self.add_camera(2,int(camera2))
        else:
            self.add_camera(2,-1)

        self._electronicScales = None
        self._object_placed = False
        self._machine = platform.machine().lower()
        self._skip_stages = skip_stages
        self._stage_identify_return_result=stage_identify_return_result
        self.simulate_list = []
        self.create_run_cycle_worker = False
        
        self._npm_command=self.npmCommand()

    @property
    def battery_identify_mgr(self):
        return self._battery_identify_mgr

    @battery_identify_mgr.setter
    def battery_identify_mgr(self, mgr:BatteryIdentifyManager|None):
        self._battery_identify_mgr = mgr

    @property
    def photo_storage_mgr(self):
        return self._photo_storage_mgr

    @photo_storage_mgr.setter
    def photo_storage_mgr(self, mgr:PhotoStorageMgr|None):
        self._photo_storage_mgr = mgr
        
    @property
    def activate_button(self):
        return self._activate_button

    @activate_button.setter
    def activate_button(self, button:RaspberryPiGPIOPin|Button|None):
        self._activate_button = button
        
    @property
    def solenoid_activator(self):
        return self._solenoid_activator

    @solenoid_activator.setter
    def solenoid_activator(self, button:RaspberryPiGPIOPin|None):
        self._solenoid_activator = button
        
    @property
    def openai_model(self):
        return self._openai_model

    @openai_model.setter
    def openai_model(self, model:str):
        self._openai_model = model

    @property
    def cameras(self):
        return self._cameras

    def _get_camera(self, camera_id:int):
        matches = [item for item in self._cameras if item["id"] == camera_id]
        return None if len(matches) == 0 else matches[0]

    def get_camera_index(self, camera_id:int) -> int|None:
        matches = self._get_camera(camera_id)
        return None if matches is None else matches["index"]
        
    def get_camera_state(self, camera_id:int) -> str|None:
        matches = self._get_camera(camera_id)
        return None if matches is None else matches["state"]
    
    def add_camera(self, camera_id:int, num:int):
        self._cameras.append({ "id":camera_id, "index":num, "state":"unknown"})

    def set_camera(self, camera_id:int, type:str,value:int|str) -> bool:
        camera = self._get_camera(camera_id)

        index = -1
        state = "unknown"
        if (camera is None):
            print(f"Camera ID {camera_id} does not exist!")
            return False
        
        if(type == "index"):
            camera["index"] = value
        if(type == "state"):
            camera["state"] = value
        return True
        
    @property
    def object_placed(self) -> bool:
        return self._object_placed

    @object_placed.setter
    def object_placed(self, is_placed:bool):
        self._object_placed = is_placed
        
    @property
    def electronicScales(self) -> HX711WeightScales|None:
        return self._electronicScales

    @electronicScales.setter
    def electronicScales(self, scales:HX711WeightScales):
        self._electronicScales = scales
    
    @property
    def run_cycle(self) -> bool:
        return self._battery_identify_mgr.run_cycle
        
    @run_cycle.setter
    def run_cycle(self,run_cycle:bool):
        self._battery_identify_mgr.run_cycle = run_cycle
        
    @property
    def cycle_running(self) -> bool:
        return self._battery_identify_mgr.cycle_running
        
    @cycle_running.setter
    def cycle_running(self,cycle_running:bool):
        self._battery_identify_mgr.cycle_running = cycle_running

    def get(self,env_var_name,default_value,_type="str") -> any:
        return self._env_config.get(env_var_name,default_value,_type)
        
    @property
    def mode(self) -> str:
        return self._mode
        
    @mode.setter
    def mode(self,mode:str):
        self._mode = mode
        
    @property
    def machine(self) -> str:
        return self._machine

    @property
    def skip_stages(self) -> list:
        return self._skip_stages

    @skip_stages.setter
    def skip_stages(self,skip_stages:list):
        self._skip_stages = skip_stages

    @property
    def stage_identify_return_result(self) -> bool:
        return self._stage_identify_return_result

    @stage_identify_return_result.setter
    def stage_identify_return_result(self,stage_identify_return_result:bool):
        self._stage_identify_return_result = stage_identify_return_result

    def _hx711_activate_cycle_handler(self,data):
        zero_weight_reading = self.electronicScales.zero_weight_reading
        print(f"_hx711_activate_cycle_handler: {data["reading"]} zero_weight_reading: {zero_weight_reading:.0f}")
        print(f"_hx711_activate_cycle_handler: weight: {data["weight_grams"]:.2f}")
        if (self.electronicScales.get_weight(data["reading"]) == 0 and self._object_placed):
            self._battery_identify_mgr.battery_identifier_session["weight_grams"] = data["weight_grams"]
            self._object_placed = False
            self.create_run_cycle_worker = False
        if (self.electronicScales.get_weight(data["reading"]) > 0 and not self._object_placed):
            print(f"_hx711_activate_cycle_handler: TRIGGER reading {data["reading"]} weight: {data["weight_grams"]:.2f} zero_weight_reading: {zero_weight_reading:.0f} reading_diff: {abs(zero_weight_reading - data["reading"])})")
            self._battery_identify_mgr.battery_identifier_session["weight_grams"] = data["weight_grams"]
            self._object_placed = True
            self._battery_identify_mgr.run_cycle = True
            self.create_run_cycle_worker = True

    def activate_run_cycle_handler(self,data):
        print(f"activate_run_cycle_handler: {data}")
        # print(f"activate_run_cycle_handler: weight: {self.electronicScales.get_weight(data["reading"])}")
        if (self.cycle_activation == 'button'):
            self._object_placed = True
            self._battery_identify_mgr.run_cycle = True
        elif (self.cycle_activation == 'scales'):
            self._hx711_activate_cycle_handler(data)

    @property
    def npm_command(self) -> str:
        return self._npm_command

    def npmCommand(self) -> str|None:
        which_command = subprocess.run(
            ["which", "npm"],
            capture_output=True,
            text=True
            )

        if(which_command.returncode > 0):
            raise RuntimeError("ERROR AppConfig -- Error retrieving `npm` path!")
        
        return which_command.stdout.strip('\n')