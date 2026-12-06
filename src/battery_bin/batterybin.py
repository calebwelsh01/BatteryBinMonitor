#!/usr/bin/env python3
"""
BatteryBin - all-in-one (Raspberry Pi 5, no Arduino)
-----------------------------------------------------
Replaces python_listener.py + identify_battery.py + upload_battery_data.py
and the Arduino Mega. Everything runs on the Pi:

  Button press (GPIO)  ->  capture photo(s) from 1-2 webcams
                       ->  OpenAI vision identifies the battery
                       ->  result XML written next to the photo
                       ->  primary photo + result uploaded to Supabase
                       ->  solenoid pulsed (only if a battery was detected)

  Status and results are printed to stdout (visible with
  `journalctl -u battery-electronic_scales_listener -f` when run as a service).

  While idle, any photo/XML pairs that failed to upload earlier are retried
  every --sync-interval minutes (what upload_battery_data.py used to do).

Wiring (BCM numbering - change the constants below to suit):
  Button    : GPIO17 (pin 11) -> button -> GND   (internal pull-up used)
  Solenoid  : GPIO27 (pin 13) -> MOSFET gate / relay input. NEVER drive the
              solenoid straight off a GPIO pin; use a logic-level MOSFET
              with a flyback diode across the coil, and a separate supply.

Setup:
    sudo apt install python3-lgpio
    pip install opencv-python openai supabase gpiozero lgpio

Environment variables:
    OPENAI_API_KEY, SUPABASE_URL, SUPABASE_KEY (service_role key)

Usage:
    python batterybin.py                      # normal mode: wait for button
    python batterybin.py --test               # run one cycle now, no button
    python batterybin.py --sync-only          # just upload any backlog, exit
    python batterybin.py --camera2 -1         # single camera only
    python batterybin.py --no-upload          # local-only (no Supabase)
"""

import argparse
import os
import subprocess
import sys
import time
from datetime import datetime
from urllib.request import urlopen
import shutil
import logging

from pathlib import Path

import cv2

from battery_bin.controllers.battery_identify_mgr import BatteryIdentifyManager
from utils import wait_for_change
from battery_bin.config.app_config import AppConfig
from battery_bin.controllers.electronic_scales.hx711_weight_scales import HX711WeightScales
from battery_bin.controllers.rpi.rpi_gpio_pin import RaspberryPiGPIOPin
from battery_bin.controllers.realtime_socket import RealtimeSocket
from battery_bin.controllers.db.photo_storage_mgr import PhotoStorageMgr
from battery_bin.error_handling.battery_bin_exception import BatteryBinException, CameraException

DEBUG=False

# Holds environment variables from dot_env file
appConfig = AppConfig()
if appConfig.machine == "aarch64":
    from gpiozero import Button
# ---------------------------------------------------------------------------
# Hardware config (BCM GPIO numbers)
# ---------------------------------------------------------------------------
ACTIVATION_BUTTON_PIN = appConfig.get("ACTIVATION_BUTTON_PIN", 17, "int")
SOLENOID_ACTIVATION_PIN = appConfig.get("SOLENOID_ACTIVATION_PIN",27,"int")
SOLENOID_PULSE_S = appConfig.get("SOLENOID_PULSE_S", 0.5,"float")        # how long the solenoid stays energised
SOLENOID_ACTIVE_HIGH = appConfig.get("SOLENOID_ACTIVE_HIGH", "True","bool")   # set False if your relay board is active-low
CAMERA_SIMULATE_IMAGES_DIR=f"{AppConfig.PY_PROJECT_ROOT}/hardware_simulate/camera_simulate/"
DEFAULT_BIN_DIR=f"{AppConfig.PY_PROJECT_ROOT}/_camera_capture"

rpi_sim=None
SIMULATE_RPI_WORKING_DIR=AppConfig.SIMULATE_RPI_WORKING_DIR
SIMULATE_RPI_URL=appConfig.get("SIMULATE_RPI_URL", "http://127.0.0.1:8108")
SIMULATE_RPI_HEALTH_URL=f"{SIMULATE_RPI_URL}/health"

webserver=None
WEBSERVER_WORKING_DIR=AppConfig.WEBSERVER_WORKING_DIR
WEBSERVER_URL=appConfig.webserver_url
WEBSERVER_HEALTH_URL=f"{WEBSERVER_URL}/health"

# ---------------------------------------------------------------------------
# Supabase / file config
# ---------------------------------------------------------------------------
SUPABASE_ENABLED=True
SUPABASE_URL=appConfig.get("SUPABASE_URL",None) 
SUPABASE_KEY=appConfig.get("SUPABASE_KEY",None) 

# ---------------------------------------------------------------------------
# OpenAI config
# ---------------------------------------------------------------------------
OPENAI_MODEL = appConfig.get("OPENAI_MODEL","gpt-4o-mini")  # "gpt-4o" for higher accuracy
OPENAI_TIMEOUT_S = appConfig.get("OPENAI_TIMEOUT_S",30,"float") # Timeout allowed before register no response from OpenAI
OPENAI_API_KEY=appConfig.get("OPENAI_API_KEY",None)

# ---------------------------------------------------------------------------
# Activation config
# ---------------------------------------------------------------------------
SCALES_DOUT_PIN=appConfig.get("SCALES_DOUT_PIN",None,"int")
SCALES_PD_SCK_PIN=appConfig.get("SCALES_PD_SCK_PIN",None,"int")

appConfig.battery_identify_mgr = BatteryIdentifyManager(
                                                appConfig.cycle_activation,
                                                WEBSERVER_URL
                                            )
battery_bin_listener = RealtimeSocket(appConfig)
appConfig.photo_storage_mgr = PhotoStorageMgr()

appConfig.activate_button = None
appConfig.solenoid_activator = None

# ===========================================================================
# Camera
# ===========================================================================
def is_camera_open(camera_index) -> bool:
    return True
    cap = cv2.VideoCapture(camera_index, cv2.CAP_V4L2)
    is_open = cap.isOpened()
    cap.release()
    return is_open

def capture_webcam_photo(
    camera_id:int,
    camera_index: int,
    save_path: Path|None,
    width: int = None,
    height: int = None,
    autofocus: bool = None,
    focus: int = None,
    brightness: int = None,
) -> Path|None:
    """Capture one frame from a USB webcam and save it.

    Uses V4L2 + MJPG so higher resolutions are available (YUYV is usually
    capped around 480p by USB bandwidth). FOURCC must be set before the
    resolution. With no width/height, an oversized request makes the driver
    clamp to the camera's maximum.
    """

    # Check if camera is functioning
    # if not is_camera_open(camera_index):
    #     appConfig.battery_identify_mgr.send_error_status({
    #                             "status": "hardware_problem",
    #                             "stages":[],
    #                             "message": f"Camera {camera_index} Not working",
    #                             "error": True
    #                         })
    #     return None

    cap = cv2.VideoCapture(camera_index, cv2.CAP_V4L2)
    # print(f"capture_webcam_photo: index:{camera_index} {cap.isOpened()}")
    try:
        if not cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG")):
            print("WARNING: camera didn't accept MJPG - resolution may be capped low.")

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, width or 9999)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height or 9999)

        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        # print(f"Camera {camera_index} resolution: {w}x{h}")

        if autofocus is not None:
            if not cap.set(cv2.CAP_PROP_AUTOFOCUS, 1 if autofocus else 0):
                print("WARNING: camera didn't accept the autofocus setting.")
            if autofocus is False and focus is not None:
                if not cap.set(cv2.CAP_PROP_FOCUS, focus):
                    print("WARNING: camera didn't accept the manual focus value.")

        if brightness is not None:
            if not cap.set(cv2.CAP_PROP_BRIGHTNESS, brightness):
                print("WARNING: camera didn't accept the brightness value.")

        # Let exposure/focus settle for a few frames.
        frame = None
        for _ in range(10):
            ret, frame = cap.read()
            if not ret:
                raise RuntimeError(f"Failed to read frame from camera index {camera_index}.")
            
    except Exception as err:
        raise CameraException({"error":"camera","msg":str(err),"id":camera_id,"index":camera_index})
    
    finally:
        cap.release()
        # print(f"capture_webcam_photo finally: index:{camera_index} {cap.isOpened()}")


    if (save_path is not None):
        cv2.imwrite(str(save_path), frame)
        logging.info(f"Photo saved: {save_path}")
    return save_path


def capture_images(args, bin_dir: Path) -> list:
    # print(f"capture_images: {appConfig.cameras}")

    if appConfig.mode != "simulate" and not 'cameras' in appConfig.simulate_list:
        for camera in appConfig.cameras:
            if not is_camera_open(camera["id"]):
                raise CameraException({"error":"camera", 
                                    "msg":f"Camera {camera["id"]} is not open",
                                    "id":camera["id"],
                                    "index":camera["index"]
                                    })

    """Capture from the primary camera and (optionally) the second camera."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    two_cams = appConfig.get_camera_index(2) is not None and appConfig.get_camera_index(2) >= 0

    # print(f"capture_images two_cams: {two_cams} ({appConfig.get_camera_index(2)})")

    cam_kwargs = dict(
        width=args.cap_width,
        height=args.cap_height,
        autofocus=None if args.autofocus is None else args.autofocus == "on",
        focus=args.focus,
        brightness=args.brightness,
    )

    paths = []

    if appConfig.mode != "simulate" and not 'cameras' in appConfig.simulate_list:
        name1 = f"battery_photo_cam1_{timestamp}.jpg" if two_cams else f"battery_photo_{timestamp}.jpg"
        photo1 = capture_webcam_photo(1,appConfig.get_camera_index(1), bin_dir / name1, **cam_kwargs)
        if (photo1 is None):
            return None
        
        paths.append(photo1)

        if two_cams:
            name2 = f"battery_photo_cam2_{timestamp}.jpg"
            paths.append(capture_webcam_photo(2,appConfig.get_camera_index(2), bin_dir / name2, **cam_kwargs))
    else:
        shutil.copy(f'{CAMERA_SIMULATE_IMAGES_DIR}/Battery-0.jpg', bin_dir)
        shutil.copy(f'{CAMERA_SIMULATE_IMAGES_DIR}/Battery-1.jpg', bin_dir)

        paths.append(f'{bin_dir}/Battery-0.jpg')
        paths.append(f'{bin_dir}/Battery-1.jpg')

    return paths

# ===========================================================================
# One full button-press cycle
# ===========================================================================
def openclose_solenoid(appConfig:AppConfig,openclose_delay=SOLENOID_PULSE_S) -> None:
    if (appConfig.mode != "simulate"):
        appConfig.solenoid_activator.on()
        time.sleep(openclose_delay)
        appConfig.solenoid_activator.off()
    else:
        logging.info("SOLENOID TURNED ON")
        time.sleep(openclose_delay)
        logging.info("SOLENOID TURNED OFF")


def activation_loop(appConfig:AppConfig, args, bin_dir):
    worker_args = (args, bin_dir)
    keyboard_interrupt=False

    if (appConfig.cycle_activation == 'scales'):
        logging.info(f" ======== SCALES_ZERO_WEIGHT_READING: {appConfig.electronicScales.zero_weight_reading:.0f}")

    on_run_cycle_completed()

    try:
        while True:
            if (appConfig.cycle_activation == 'scales'):
                time.sleep(0.5)
                
            if (appConfig.cycle_activation == 'button'):
                if appConfig.machine == "x86_64":
                    time.sleep(0.1)

                # if (not keyboard_interrupt):
                appConfig.activate_button.wait_for_press(timeout=2.0)

                if appConfig.activate_button.is_pressed:
                    logging.info("Button pressed")
                    if (appConfig.battery_identify_mgr.run_cycle_worker is not None):
                        appConfig.battery_identify_mgr.kill_run_cycle_worker()

                    # TODO : Clear the stages, etc

                    appConfig.run_cycle = True
                    appConfig.create_run_cycle_worker = True

                appConfig.activate_button.wait_for_release(timeout=3.0)  # ignore a held button

            if (not (appConfig.battery_identify_mgr._watch_thread and
                        appConfig.battery_identify_mgr._watch_thread.is_alive()) and 
                        appConfig.create_run_cycle_worker):
                appConfig.battery_identify_mgr.cycle_running = True
                appConfig.battery_identify_mgr.on_cycle_completed(on_run_cycle_completed)

            if (appConfig.battery_identify_mgr.run_cycle_worker is None and 
                appConfig.run_cycle and
                appConfig.create_run_cycle_worker):
                # logging.info("Creating run_cycle_worker")
                appConfig.battery_identify_mgr.create_run_cycle_worker(
                                            target=run_cycle,
                                            worker_args=worker_args
                                    )
                appConfig.create_run_cycle_worker = False

            else:
                if(appConfig.supabase_enable_uploads):
                    appConfig.photo_storage_mgr.periodic_sync_backlog(bin_dir,appConfig.supabase_sync_interval)

    except KeyboardInterrupt:
        keyboard_interrupt = True
        print("\nactivation_loop Stopped by keyboard Ctrl+C")
 
    finally:
        appConfig.battery_identify_mgr.close()
        if (appConfig.battery_identify_mgr.run_cycle_worker is not None and appConfig.battery_identify_mgr.run_cycle_worker.is_alive()):
            appConfig.battery_identify_mgr.run_cycle_worker.kill()
            appConfig.battery_identify_mgr.run_cycle_worker.join(1.0)
            if not appConfig.battery_identify_mgr.run_cycle_worker.is_alive():
                print(f"{datetime.now()}: thread killed on Keyboard Interrupt")

def run_cycle(args, bin_dir: Path):
    # print(f"{datetime.now()}: New run_cycle Started")

    appConfig.object_placed = True
    appConfig.cycle_running = True

    simulate_delay=5

    appConfig.battery_identify_mgr.set_session_next_stage(BatteryIdentifyManager.STAGE_START)
    appConfig.battery_identify_mgr.set_session_prop(BatteryIdentifyManager.STAGE_START,"message","Starting to identify object")
    appConfig.battery_identify_mgr.update_session_status(BatteryIdentifyManager.STAGE_START)

    if (appConfig.mode == "simulate"):
        time.sleep(simulate_delay)

    appConfig.battery_identify_mgr.set_session_next_stage(BatteryIdentifyManager.STAGE_IMG_CAPTURE)

    try:
        image_paths = capture_images(args, bin_dir)
        # logging.info(f'image_paths: {image_paths}')

    except CameraException as err:
        print(f"{datetime.now()}: ERROR: CameraException {err} {err.error} {err.msg} {err.camera_id} {err.camera_index}", file=sys.stderr)
        # appConfig.battery_identify_mgr.send_error_status({
        #                 "status": "hardware_problem",
        #                 "stages":[],
        #                 "message": f"Camera {err.camera_id} is not working for index {err.camera_index}",
        #                 "error": True
        #             })
        return

    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return

    if (appConfig.mode == "simulate"):
        time.sleep(simulate_delay)

    ai_result={
        "is_battery": False,
        "battery_type": "unknown",
        "reasoning": "",
        "guess": "unknown",
    }

    ai_result_default={
        "is_battery": False,
        "battery_type": "unknown",
        "reasoning": "A default battery",
        "guess": "No guess",
    }

    try:
        if (BatteryIdentifyManager.STAGE_AI_IDENTIFY in appConfig.skip_stages) or appConfig.mode == "simulate":
            if(appConfig.stage_identify_return_result):
                ai_result["is_battery"] = True
                ai_result["battery_type"] = "unknown"
                ai_result["reasoning"] = "A default battery"
                ai_result["guess"] = "No guess"
        else:
            appConfig.battery_identify_mgr.set_session_next_stage(BatteryIdentifyManager.STAGE_AI_IDENTIFY)
            mode = "simulate" if 'openai' in appConfig.simulate_list else appConfig.mode

            ai_result = appConfig.battery_identify_mgr.identify_battery(mode,image_paths)
    
    except BatteryBinException as err:
        print(f"{datetime.now()}: ERROR: BatteryBinException: type:{err.error} {err.msg}", file=sys.stderr)
        # appConfig.battery_identify_mgr.send_error_status({
        #                 "status": "hardware_problem",
        #                 "stages":[],
        #                 "message": f"Error retrieving OpenAI response: {err.msg}",
        #                 "error": True
        #             })
        return

    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return
    
    if (mode == "simulate"):
        ai_result = ai_result_default
        time.sleep(simulate_delay)     

    logging.info("=== Battery Identification ===")
    # print("\n=== Battery Identification ===")
    logging.info(f"Is battery: {ai_result['is_battery']}")
    # print(f"Battery type: {ai_result['battery_type']}")
    # print(f"Reasoning: {ai_result['reasoning']}")
    # print(f"Guess (prediction): {ai_result['guess']}")

    ai_indentity_status = "denied"
    ai_indentity_message = "Object not identified as battery"
    ai_indentity_error = True

    if (BatteryIdentifyManager.STAGE_AI_IDENTIFY not in appConfig.skip_stages):
        if (ai_result['is_battery']):
            ai_indentity_status = "active"
            ai_indentity_message = "Object identified as battery"
            ai_indentity_error = False  


        appConfig.battery_identify_mgr.set_session_prop(BatteryIdentifyManager.STAGE_AI_IDENTIFY,"status",ai_indentity_status)
        appConfig.battery_identify_mgr.set_session_prop(BatteryIdentifyManager.STAGE_AI_IDENTIFY,"message",ai_indentity_message)
        appConfig.battery_identify_mgr.set_session_prop(BatteryIdentifyManager.STAGE_AI_IDENTIFY,"error",ai_indentity_error)
        appConfig.battery_identify_mgr.update_session_status(BatteryIdentifyManager.STAGE_AI_IDENTIFY)

    primary = Path(image_paths[0])
    xml_path = appConfig.photo_storage_mgr.write_result_xml(image_paths, ai_result, primary.with_suffix(".xml"))

    # Upload before firing the solenoid; a failure here doesn't stop the bin -
    # the pair stays in the backlog and is retried while idle.
    if (appConfig.photo_storage_mgr and appConfig.supabase_enable_uploads):
        appConfig.battery_identify_mgr.set_session_next_stage(BatteryIdentifyManager.STAGE_IMG_UPLOAD)

        try:
            if (appConfig.mode != "simulate"):
                appConfig.photo_storage_mgr.upload_pair(primary, xml_path)
                appConfig.photo_storage_mgr.mark_uploaded(bin_dir, primary.name)
            else:
                time.sleep(simulate_delay)

        except Exception as e:
            print(f"Upload failed (will retry later): {e}", file=sys.stderr)

    timeout_for_object_remove=appConfig.timeout_for_object_remove

    if ai_result["is_battery"]:
        appConfig.battery_identify_mgr.set_session_next_stage(BatteryIdentifyManager.STAGE_DROP)
        openclose_solenoid(appConfig)
        print("Battery detected - solenoid pulsed")

        appConfig.battery_identify_mgr.set_session_prop(BatteryIdentifyManager.STAGE_DROP,"drop_count","increase")
        appConfig.battery_identify_mgr.update_session_status(BatteryIdentifyManager.STAGE_DROP)

        appConfig.object_placed = False

        if (appConfig.mode == "simulate"):
            time.sleep(simulate_delay)
    else:
        logging.info("No battery detected - solenoid not triggered")
        logging.info("Awaiting removal of object ...")

        appConfig.battery_identify_mgr.set_session_next_stage(BatteryIdentifyManager.STAGE_DROP,False)
        appConfig.battery_identify_mgr.set_session_prop(BatteryIdentifyManager.STAGE_DROP,"status","denied")
        appConfig.battery_identify_mgr.set_session_prop(BatteryIdentifyManager.STAGE_DROP,"message","Object not identified as battery")
        appConfig.battery_identify_mgr.set_session_prop(BatteryIdentifyManager.STAGE_DROP,"error",True)
        appConfig.battery_identify_mgr.update_session_status(BatteryIdentifyManager.STAGE_DROP)
        appConfig.battery_identify_mgr.set_session_prop(BatteryIdentifyManager.STAGE_DROP,"message","Please remove object")
        appConfig.battery_identify_mgr.update_session_status(BatteryIdentifyManager.STAGE_DROP)
        appConfig.battery_identify_mgr.set_session_prop(BatteryIdentifyManager.STAGE_DROP,"message",f"Timing out in {timeout_for_object_remove} seconds...")
        appConfig.battery_identify_mgr.update_session_status(BatteryIdentifyManager.STAGE_DROP,"awaiting")

    if (appConfig.object_placed):
        if (appConfig.cycle_activation == 'scales'):  # Need to wait for weight to be removed
            appConfig.electronicScales.do_readings=True

        # Await object to be removed or just timeout
        logging.info(f"Awaiting {timeout_for_object_remove} seconds for object to be removed")
        changed, value = wait_for_change(lambda: appConfig.object_placed, timeout=timeout_for_object_remove)

        # if changed:
        #     print(f"Value changed to: {value}")
        # else:
        #     print(f"No change after {timeout_for_object_remove} seconds; continuing to the next step.")

    appConfig.battery_identify_mgr.set_session_next_stage(BatteryIdentifyManager.STAGE_COMPLETE)

    appConfig.battery_identify_mgr.cycle_running = True
    appConfig.cycle_running = False

def on_run_cycle_completed():
    # logging.info(">>>>> run_cycle_completed")
    # print(f"    appConfig.run_cycle: {appConfig.run_cycle} appConfig.cycle_running: {appConfig.cycle_running}")

    if (appConfig.battery_identify_mgr.run_cycle_worker is not None):
        appConfig.battery_identify_mgr.kill_run_cycle_worker()
    appConfig.run_cycle = False
    appConfig.create_run_cycle_worker = False
    if (appConfig.cycle_activation == 'scales'):
        appConfig.electronicScales.reset_to_zero_weight_reading(appConfig.object_placed)

    appConfig.object_placed = False

    appConfig.battery_identify_mgr.set_session_next_stage(BatteryIdentifyManager.STAGE_AWAITING)

    # The electronicScales sets the `appConfig.run_cycle` and 
    # stops Readings from device
    if (appConfig.cycle_activation == 'scales'):
        # appConfig.electronicScales.reset_to_zero_weight_reading()
        settle_time=2
        time.sleep(settle_time) # Give it a moment to settle weight tray
        logging.info("Ready - waiting for scales activation...")

    if (appConfig.cycle_activation == 'button'):
        # appConfig.activate_button.wait_for_release(timeout=10)  # ignore a held button
        logging.info("Ready - waiting for button activation...")

# ===========================================================================
# Main
# ===========================================================================
def parse_args():
    p = argparse.ArgumentParser(description="BatteryBin all-in-one controller for Raspberry Pi 5.")
    parser_group = p.add_mutually_exclusive_group()

    p.add_argument("--bin-dir", default=DEFAULT_BIN_DIR,
                   help="Folder for photos, XML and upload state (default: this script's folder)")
    p.add_argument("--camera1", type=int, default=appConfig.get_camera_index(1), help="Primary webcam index (default: 0)")
    p.add_argument("--camera2", type=int, default=appConfig.get_camera_index(2), help="Second webcam index, or -1 to disable (default: 2)")
    p.add_argument("--resolution", default=None, help="Capture resolution WIDTHxHEIGHT (default: camera max)")
    p.add_argument("--autofocus", choices=["on", "off"], default=None, help="Force autofocus on/off")
    p.add_argument("--focus", type=int, default=None, help="Manual focus value (with --autofocus off)")
    p.add_argument("--brightness", type=int, default=None, help="Brightness value (driver-specific)")
    p.add_argument("--openai-api-key", default=None, help="OpenAI API key (default: OPENAI_API_KEY env var)")
    p.add_argument("--supabase-url", default=None, help="Supabase URL (default: SUPABASE_URL env var)")
    p.add_argument("--supabase-key", default=None, help="Supabase service_role key (default: SUPABASE_KEY env var)")
    p.add_argument("--no-identify", type=bool, default=False, help="Don't request OpenAI to identify object. Provide a value to indicate that battery is identified. That is `--no-identify=true` will identify a battery")
    p.add_argument("--no-upload", action="store_true", help="Don't upload anything to Supabase")
    p.add_argument("--sync-interval", type=float, default=appConfig.supabase_sync_interval, help="Minutes between backlog retries while idle (default: 5)")
    p.add_argument("--sync-only", action="store_true", help="Upload any backlog and exit")
    p.add_argument("--test", action="store_true", help="Run one cycle immediately (no button) and exit")
    p.add_argument("--test-solenoid", action="store_true", help="Trigger solenoid (no button) and exit")
    parser_group.add_argument("--simulate", action="store_true", help="Simulate all hardware. That is run all components as virtual.",)
    parser_group.add_argument("--simulate-hw", default=None, help="A comma seperated list of hardware to simulate.\nThe hardware can be one of the following: rpi (Raspberry Pi), scales (Electronice Scales), openai (OpenAI client)")

    args = p.parse_args()

    args.cap_width = args.cap_height = None
    if args.resolution:
        try:
            args.cap_width, args.cap_height = (int(x) for x in args.resolution.lower().split("x"))
        except ValueError:
            p.error(f"--resolution must be WIDTHxHEIGHT (e.g. 1920x1080), got: {args.resolution}")
    return args

def wait_until_server_ready(process, name, timeout=3):
    deadline = time.monotonic() + timeout

    loop_count=0
    response_count=0
    logging.info(f"Waiting {timeout} seconds for {name} to start...")
    time.sleep(1)

    healthUrl=None
    if(name == "Battery Bin Webserver"):
        healthUrl=WEBSERVER_HEALTH_URL

    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Node server '{name}' exited with code {process.returncode}")
            return 1

        try:
            if(healthUrl is not None):
                with urlopen(healthUrl, timeout=10) as response:
                    if response.status == 200:
                        response_count += 1
            else:
                return 1

        except Exception as e:
            print("ERROR Exception for server '",name,"' : ",e)

        loop_count += 1
        time.sleep(0.5)

    if response_count < 2:
        raise TimeoutError(f"{name} did not become ready loop({loop_count}) response({response_count})")
    
    return 0

def start_webserver():
    errCode =-1

    webserver = subprocess.Popen(
                [appConfig.npm_command, "start"],
                cwd=WEBSERVER_WORKING_DIR,
            )
    try:
        errCode=wait_until_server_ready(webserver,"Battery Bin Webserver")
        print("Battery Bin Webserver is ready")

    except Exception as e:
        print(f"\nERROR starting Battery Bin Webserver:\n\t{e}\n")

    return errCode


def stop_server(server_process):
    if server_process is not None:
        if server_process.poll() is None:
            server_process.terminate()
            try:
                server_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_process.kill()
                server_process.wait()

def check_components(appConfig:AppConfig,bin_dir:Path):
    logging.info("Checking components")
    # logging.info(f"appConfig.photo_storage_mgr: {appConfig.photo_storage_mgr}")

    if (appConfig.mode != "simulate"):
        # Check Supabase
        if ('supabase' not in appConfig.simulate_list and appConfig.supabase_enable_uploads):
            logging.info("  Checking Supabase")

            try:
                if (appConfig.photo_storage_mgr is None):
                    raise RuntimeError("ERROR: Supabase Client set as None\nCheck the API Key.")

                # Test access to Supabase by querying amount of items in table
                data, count_t = appConfig.photo_storage_mgr._db_client.table(PhotoStorageMgr.SUPABASE_TABLE_NAME).select("id", count="exact").execute()
                count = count_t[1]
                # print(f"Supabase table_count: {count}")
                if (count < 1):
                    raise BatteryBinException({"error":"supabase", 
                            "msg":"Zero rows from Supabase database"
                            })

                logging.info(f"  Supabase working : {count} items in '{PhotoStorageMgr.SUPABASE_TABLE_NAME}' table")
            except Exception as supabase_error:
                logging.info(str(supabase_error))
                raise BatteryBinException({"error":"supabase", 
                                            "msg":f"Unable to connect to Supabase\n\t{supabase_error}"
                                            })
            
        # Check cameras
        if ('cameras' not in appConfig.simulate_list):
            logging.info("  Checking cameras")
            for camera in appConfig.cameras:
                try:
                    index = appConfig.get_camera_index(camera["id"])

                    if (index != -1):
                        logging.info(f"  Checking camera {camera["id"]} {index}")
                        capture_webcam_photo(camera["id"], index, None)
                        logging.info(f"  Passed camera {camera["id"]} {index}")

                except Exception as camera_error:
                    raise CameraException({"error":"camera", 
                                        "msg":f"Camera {camera["id"]} is not working on index {camera["index"]}\n{camera_error}",
                                        "id":camera["id"],
                                        "index":camera["index"]
                                        })

        # Check OpenAI
        if ('openai' not in appConfig.simulate_list):
            logging.info("  Checking OpenAI")

            try:
                response = appConfig.battery_identify_mgr.openai_client.responses.create(
                    model="gpt-6-astra",
                    input="Write a one-sentence bedtime story about a unicorn.",
                )
                # print(f"response: {response.status}")
                if (response.status != "completed"):
                    raise BatteryBinException({"error":"openai", 
                                    "msg":f"Unable to connect to OpenAI\n{openai_error}"
                                    })
                logging.info("  OpenAI working")

            except Exception as openai_error:
                raise BatteryBinException({"error":"openai", 
                                                    "msg":f"Unable to connect to OpenAI\n{openai_error}"
                                                    })



def main():
    logging.info("Started Battery Bin Application")

    args = parse_args()

    if args.no_upload:
        appConfig.supabase_enable_uploads = False

    if args.sync_interval:
        appConfig.supabase_sync_interval = args.sync_interval

    if args.no_identify:
        appConfig.skip_stages=[BatteryIdentifyManager.STAGE_AI_IDENTIFY]
        appConfig.stage_identify_return_result=len(appConfig.skip_stages) > 0

    if args.simulate_hw:
        appConfig.simulate_list=args.simulate_hw.split(',')

    if args.simulate:
        appConfig.mode="simulate"

        # Start all components as a simulation
        # Simulate Raspberry Pi
        appConfig.simulate_list.append('rpi')

        # Simulate Electronic Scales
        appConfig.simulate_list.append('scales')

        # Simulate Cameras
        appConfig.simulate_list.append('cameras')

        # Simulate OpenAI
        appConfig.simulate_list.append('openai')

        # Simulate Supabase
        # TODO
                    
    if args.camera2:
        appConfig.set_camera(2, "index", args.camera2 if args.camera2 is not None else -1)

    bin_dir = Path(args.bin_dir).expanduser().resolve()
    bin_dir.mkdir(parents=True, exist_ok=True)

    if not appConfig.supabase_enable_uploads:
        print("\nWARNING: Supabase Uploads Disabled - running without uploads.",
                    file=sys.stderr)
    else:
        url = args.supabase_url or os.environ.get("SUPABASE_URL") or SUPABASE_URL
        key = args.supabase_key or os.environ.get("SUPABASE_KEY") or SUPABASE_KEY
        appConfig.photo_storage_mgr.set_supabase_client(url,key)

    if args.sync_only:
        if appConfig.photo_storage_mgr is not None:
            appConfig.photo_storage_mgr.sync_backlog(bin_dir)
        return

    openai_api_key = args.openai_api_key or os.environ.get("OPENAI_API_KEY") or OPENAI_API_KEY
    appConfig.battery_identify_mgr.set_openai_client(openai_api_key,appConfig.openai_model)

    if(start_webserver() != 0):
        print("Battery Bin Webserver not started!\nShutting down Application")
        return

    is_component_error = False
    try:
        check_components(appConfig,bin_dir)
    
    except CameraException as err:
        is_component_error = True
        print(f"ERROR: CameraException {str(err)}", file=sys.stderr)
        # appConfig.battery_identify_mgr.send_error_status({
        #             "status": "hardware_problem",
        #             "stages":[],
        #             # "stages":appConfig.battery_identify_mgr.current_state["stages"],
        #             "message": f"Camera {err.camera_id} is not working for index {err.camera_index}",
        #             "error": True
        #         })

    except BatteryBinException as err:
        is_component_error = True

        print(f"ERROR: BatteryBinException {err} {err.error} {err.msg}", file=sys.stderr)
        # if (err.error == 'openai'):
        #     appConfig.battery_identify_mgr.send_error_status({
        #                 "status": "external_problem",
        #                 "stages":[],
        #                 # "stages":appConfig.battery_identify_mgr.current_state["stages"],
        #                 "message":err.msg,
        #                 "error": True
        #             })
        # if (err.error == 'supabase'):
        #     appConfig.battery_identify_mgr.send_error_status({
        #                 "status": "external_problem",
        #                 "stages":[],
        #                 # "stages":appConfig.battery_identify_mgr.current_state["stages"],
        #                 "message":err.msg,
        #                 "error": True
        #             })

    except Exception as err:
        is_component_error = True
        raise RuntimeError(f"ERROR Exception: {err}")

    try:
        if (is_component_error):
            # Await keyboard CTRL+C
            print("ERROR in main components - awaiting CTRL+C")
            while True:
                time.sleep(0.5)

        if appConfig.machine == "x86_64":
            appConfig.activate_button = RaspberryPiGPIOPin(appConfig.mode,ACTIVATION_BUTTON_PIN, pull_up=True)
        if appConfig.machine == "aarch64":
            appConfig.activate_button = Button(ACTIVATION_BUTTON_PIN, pull_up=True, bounce_time=0.05)

        # logging.info(f"ACTIVATION_BUTTON_PIN: pin: {appConfig.activate_button.pin} read: {appConfig.activate_button.read()} is_active: {appConfig.activate_button.is_active} pullup: {appConfig.activate_button.pull_up}")
        # logging.info(f"SOLENOID_ACTIVATION_PIN: pin: {SOLENOID_ACTIVATION_PIN} SOLENOID_ACTIVE_HIGH: {SOLENOID_ACTIVE_HIGH}")
    #    appConfig.solenoid_activator = OutputDevice(SOLENOID_ACTIVATION_PIN, active_high=SOLENOID_ACTIVE_HIGH, initial_value=True)
        appConfig.solenoid_activator=RaspberryPiGPIOPin("simulate" if 'rpi' in appConfig.simulate_list else appConfig.mode,
                                    SOLENOID_ACTIVATION_PIN,
                                    "output",
                                    True,
                                    SOLENOID_ACTIVE_HIGH,
                                    0.0
                                    )

        appConfig.solenoid_activator.off()

        is_test=False

        if args.test:
            run_cycle(args, bin_dir)
            is_test=True

        if args.test_solenoid:
            solenoid_time=2
            print("Opening solenoid for ", solenoid_time, " seconds ...")
            openclose_solenoid(appConfig,solenoid_time)
            print("Testing solenoid - solenoid pulsed")
            is_test=True

        if(not is_test):
            msg = f"electronic scales on GPIO {SCALES_DOUT_PIN}" if (appConfig.cycle_activation == 'scales') else f"button on GPIO {ACTIVATION_BUTTON_PIN}"
            logging.info(f"Ready - waiting for {msg}. Ctrl+C to stop.")
            
            battery_bin_listener.connect()

            if (appConfig.cycle_activation == 'scales'):
                appConfig.electronicScales = HX711WeightScales(
                                        appConfig,
                                        mode="simulate" if 'scales' in appConfig.simulate_list else appConfig.mode,
                                        dout_pin=SCALES_DOUT_PIN,
                                        pd_sck_pin=SCALES_PD_SCK_PIN,
                                        zero_weight_reading=appConfig.electronic_scales_zero_weight_reading,
                                        weight_convert_ratio=appConfig.electronic_scales_weight_convert_ratio,
                                        cycle_activation_threshold=appConfig.electronic_scales_cycle_activation_thr,
                                        zero_weight_within_range=appConfig.electronic_scales_zero_weight_range
                                        )

            activation_loop(appConfig,args, bin_dir)

    except KeyboardInterrupt:
        print("\nStopped by keyboard Ctrl+C")

    finally:
        if appConfig.machine == "x86_64":
            if (appConfig.activate_button is not None):
                appConfig.activate_button.close()
        if (appConfig.solenoid_activator is not None):
            appConfig.solenoid_activator.off()
        if (appConfig.electronicScales is not None):
            appConfig.electronicScales.stop()
        battery_bin_listener.disconnect()
        stop_server(webserver)
        logging.info("Finished")


if __name__ == "__main__":
    main()
