<!-- START doctoc.sh generated TOC please keep comment here to allow auto update -->
<!-- DO NOT EDIT THIS SECTION, INSTEAD RE-RUN doctoc.sh TO UPDATE -->
**Table of Contents**

- [How it works](#how-it-works)
- [Current hardware](#current-hardware)
- [Raspberry Pi wiring](#raspberry-pi-wiring)
  - [Battery Bin Using Toggle Switch](#battery-bin-using-toggle-switch)
  - [Battery Bin Using Electronic Scales](#battery-bin-using-electronic-scales)
  - [Solenoid Safety](#solenoid-safety)
  - [Configuration File Set Up](#configuration-file-set-up)
- [Camera Set Up](#camera-set-up)
- [Battery Bin Software And Project Structure](#battery-bin-software-and-project-structure)
  - [Running The Application](#running-the-application)
  - [Project Structure](#project-structure)
- [Raspberry Pi Connect](#raspberry-pi-connect)
- [Demonstration Set Up](#demonstration-set-up)
  - [Browser In Kiosk Mode](#browser-in-kiosk-mode)
  - [Set Up Wifi](#set-up-wifi)
- [Software Setup Of Raspberry Pi](#software-setup-of-raspberry-pi)
  - [1. Update the Raspberry Pi package system and install system packages](#1-update-the-raspberry-pi-package-system-and-install-system-packages)
  - [2. Allow the service user to access GPIO](#2-allow-the-service-user-to-access-gpio)
  - [3. Install Required Tools](#3-install-required-tools)
  - [4. Install Battery Bin software](#4-install-battery-bin-software)
  - [4. Set Up Supabase](#4-set-up-supabase)
    - [Add URL And API Key](#add-url-and-api-key)
    - [Creating Supabase Database And Storage Bucket ](#creating-supabase-database-and-storage-bucket-)
  - [5. Set Up OpenAI](#5-set-up-openai)
    - [Creating OpenAI API Key](#creating-openai-api-key)
      - [ToDo](#todo)
  - [5. Configure the systemd service environment](#5-configure-the-systemd-service-environment)
- [Running BatteryBin](#running-batterybin)
  - [Upload Retry Behaviour](#upload-retry-behaviour)
- [Website is unable to be accessed at the moment](#website-is-unable-to-be-accessed-at-the-moment)
- [Web interface and Supabase data](#web-interface-and-supabase-data)
- [Troubleshooting](#troubleshooting)
  - [Error is `gpiozero.exc.BadPinFactory: Unable to load any default pin factory!`](#error-is-gpiozeroexcbadpinfactory-unable-to-load-any-default-pin-factory)
  - [Error is `error: command 'swig' failed: No such file or directory`](#error-is-error-command-swig-failed-no-such-file-or-directory)
  - [Permission denied on `/dev/gpiochip*`](#permission-denied-on-devgpiochip)
  - [The script works in a terminal but not as a service](#the-script-works-in-a-terminal-but-not-as-a-service)
  - [A camera cannot be opened](#a-camera-cannot-be-opened)
  - [Uploads are failing](#uploads-are-failing)
- [Planned future improvements](#planned-future-improvements)
- [Contributing and maintenance](#contributing-and-maintenance)

<!-- END doctoc.sh generated TOC please keep comment here to allow auto update -->
# BatteryBin — AI Battery Detection System

BatteryBin is a battery detection system that uses computer vision and AI to photograph an item, determine whether it is a battery, and identify its type. It runs on a **Raspberry Pi**, uses one or two USB webcams, sends images to an [OpenAI](https://developers.openai.com/api/docs) vision model, and stores the resulting photos and identification data in [Supabase](https://supabase.com/) for display by the project's web interface.

The controller has been consolidated into a Python application program, `battery-bin`.
It is run using the [uv tool](https://docs.astral.sh/uv/).

## How it works

1. Depending upon the hardware set up, there are two ways that the application can start the object identification process.
    1. The user presses the toggle button connected to the Raspberry Pi.
    2. An object is placed upon the electronic weight scales.
2. BatteryBin captures images from one or two USB webcams.
3. The images are sent online to an OpenAI vision model to determine whether the item is a battery and, if so, identify its type.
4. The program saves the identification result as an XML file beside the primary photo.
5. The primary photo and its result are uploaded online to Supabase.
6. If a battery is detected, the Raspberry Pi pulses the solenoid to operate the trap door.
7. If an upload fails, the photo/XML pair is kept for a later retry. While the system is idle, pending uploads are retried at the configured interval.

Identification results and status messages are printed to the terminal and can be viewed in the `systemd` journal when running as a service.

## Current hardware

- Raspberry Pi 4 or 5
- One or two USB webcams
- Push button to start a detection cycle
- 12 V solenoid for the trap door
- Logic-level N-channel MOSFET or suitable relay module to switch the solenoid
- 1 kΩ gate resistor and 10 kΩ gate pull-down resistor when using the MOSFET circuit
- SS54 Schottky diode for solenoid flyback protection
- Separate 12 V supply for the solenoid

## Raspberry Pi wiring

GPIO numbers below use **BCM numbering** (see [Raspberry Pi Pinout](https://pinout.xyz/)), as used by the project. Physical pin numbers refer to the Raspberry Pi's 40-pin header.

### Battery Bin Using Toggle Switch

| Device | BCM GPIO | Physical pin | Connection / notes | Environment Variable |
|---|---|---:|---|---|
| Push button  ground | GND | 9 | Connected to GND (physical pin 9). |-|
| Push button | GPIO17 | 11 | The program uses an internal pull-up, so no external button resistor is needed. |ACTIVATION_BUTTON_PIN|
| Solenoid driver control | GPIO27 | 13 | Connect to the logic-level MOSFET gate or relay input.|SOLENOID_ACTIVATION_PIN<br>SOLENOID_ACTIVE_HIGH = False|
| Solenoid  ground | GND | 14 | Connected to GND (physical pin 14).|-|

<figure>
  <figcaption style="text-align: center;font-weight:bold">Battery Bin Using Toggle Switch</figcaption>
  <img src="./docs/Battery-Bin-Wiring-1.png" alt="Battery Bin Using Toggle Switch">
</figure>

### Battery Bin Using Electronic Scales

| Device | BCM GPIO | Physical pin | Connection / notes | Environment Variable |
|---|---|---:|---|---|
| Solenoid driver control | GPIO27 | 13 | Connect to the logic-level MOSFET gate or relay input.|SOLENOID_ACTIVATION_PIN|
| Solenoid  ground | GPIO27 | 14 | Connected to GND (physical pin 14).|-|
| HX711 5V | 5V Power | 2 | Connected to 5V Power.|-|
| HX711 DOUT | GPIO 5| 29 | Scales Serial Digital Output|SCALES_DOUT_PIN|
| HX711 PD_SCK | GPIO 6| 31 | Scales Serial Digital Clock Input|SCALES_PD_SCK_PIN|
| HX711 GND | GND | 39 | Connected to GND (physical pin 39).|-|

<figure>
  <figcaption style="text-align: center;font-weight:bold">Battery Bin Using Electronic Scales</figcaption>
  <img src="./docs/Battery-Bin-Wiring-2.png" alt="Battery Bin Using Electronic Scales">
</figure>

**<span style="background-color: yellow;color:black;">Note</span>**

<span style="background-color: yellow;color:black;">The pin assignments can be changed using the following environment variables which are saved in the [Battery Bin configuration file (see section further down)](#configuration-file-set-up):</span>
<div style="background-color: yellow;color:black;">

- `ACTIVATION_BUTTON_PIN`
- `SOLENOID_ACTIVATION_PIN`
- `SOLENOID_ACTIVE_HIGH` - For an active-low set this variable to `False`
</div>

<div style="background-color: red;color:black;">

### Solenoid Safety

- **Never power the solenoid directly from a Raspberry Pi GPIO pin.** GPIO pins are **3.3 Volts** only and are not **5 Volt** tolerant.
- Use a suitably rated logic-level N-channel MOSFET or relay driver and a separate supply appropriate for the solenoid.
- When using a MOSFET, connect the solenoid between the external supply's positive terminal and the MOSFET drain, and connect the MOSFET source to ground.
- Fit a flyback diode across the solenoid coil. For the SS54 diode, connect the **striped cathode to +12 V / solenoid positive** and the anode to the MOSFET drain / solenoid negative.
- Connect the external supply ground and Raspberry Pi ground together so the control signal has a common reference.
- Confirm the MOSFET, relay, wiring, power supply, and diode are rated for the solenoid's voltage and current.
</div>

### Configuration File Set Up
In order for the software to know the hardware set up a configuration file, `_battery_bin_config`, uses environment variables to define settings.
This is the **only** file that the `battery-bin` application will use in determining settings for running. 

The file `_battery_bin_config` is stored in the `BatteryBin` directory of the home directory of the currently set up Raspberry Pi's.
There are two Pi's with the following host names and SSH logins:

| Host Name | Login Name |Configuration File Location|
|---|---|---|
|`SLBatteriesPi`|`staff`|`/home/staff/BatteryBin/_battery_bin_config`|
|`slbatteriesbin`|`admin`|`/home/admin/BatteryBin/_battery_bin_config`|

The `_battery_bin_config` file has one variable per line with an `=` between it and the assigned value. An example of the variable assignment is :

```
CYCLE_ACTIVATION=scales
ACTIVATION_BUTTON_PIN=17
SOLENOID_ACTIVE_HIGH=False
```

It uses `#` as comments in the file.

This is a list of the most commonly needed variables to set up a new Battery Bin.
The "Default Value" is the value used if the variable is not used in the configuration file.

| Variable Name | Default Value |What it defines|
|---|---|---|
|CYCLE_ACTIVATION|button|The type of trigger that is used to start the identification process.<br>It can have only the two values:<br> * `button` : Use the toggle button to trigger<br>* `scales` : Use the electronic weight scales to trigger |
|TIMEOUT_FOR_OBJECT_REMOVE|30|The time in seconds the application will wait if an object is not dropped|
|ACTIVATION_BUTTON_PIN|17|The GPIO pin which is used for the toggle button|
|SCALES_DOUT_PIN|5|The GPIO pin which is used for the electronic weight scales Serial Digital Output|
|SCALES_PD_SCK_PIN|6|The GPIO pin which is used for the electronic weight scales Serial Digital Clock Input|
|CAMERA1|0|The index number used for Camera 1<br>A value of `-1` disables the camera|
|CAMERA2|-1|The index number used for Camera 2<br>A value of `-1` disables the camera|
|SOLENOID_ACTIVATION_PIN|27|The GPIO pin which is used to trigger the solenoid to open and close|
|SOLENOID_ACTIVE_HIGH|`True`|The trigger value used to open the solenoid.<br>A `True` value indicates 3.3V.<br>A `False` value indicates a trigger of zero volts.|
|SUPABASE_URL|NONE|The URL that allows access to the Supabase database and storage|
|SUPABASE_KEY|NONE|The Supabase key that allows access to the Supabase database and storage|
|SUPABASE_ENABLE_UPLOADS|`True`|A flag to enable/disable uploads to Supabase|
|OPENAI_MODEL|gpt-4o-mini|The OpenAI Model to use for OpenAI prompt|
|OPENAI_TIMEOUT_S|30|The timeout, in seconds, allowed before register no response from OpenAI|
|OPENAI_API_KEY|NONE|The OpenAI key value to allow access to OpenAI|

## Camera Set Up
The application currently uses up to two cameras to take shots of the object, which are then uploaded to **OpenAI** for battery identification.
The application uses the [opencv-python](https://pypi.org/project/opencv-python/) module to perform the image capture. (See the [OpenCV modules page](https://docs.opencv.org/4.13.0/index.html) for more information.)

The `opencv-python` module requires the index number of the camera to perform capture operations.
The index number is the taken from the operating system video device, which is of the form `/dev/videoN`, where `N` is the index number of the connected camera. Camera indexes can differ between devices, so check the available `/dev/video*` devices if a camera cannot be opened.
Usually the first or primary camera is index `0`, that is the device is `/dev/video0`.
Using a second camera is usually index `2`.

These indexes are defined in the [configuration file](#configuration-file-set-up) using the variables:
- `CAMERA1`
- `CAMERA2`

If a value of `-1` is given as an index then the camera is disabled.
The [battery-bin options](#running-batterybin), `--camera1` and `--camera2`, respectively the primary and secondary cameras, can be used when running the command from the command line in developing and testing. 

## Battery Bin Software And Project Structure
**<span style="background-color: yellow;color:black;">Note</span>**
<div style="background-color: yellow;color:black;">

At the time of writing there are three git branches from the repository [https://github.com/geek-boy/BatteryBinMonitor-MARKS-VERSION](https://github.com/geek-boy/BatteryBinMonitor-MARKS-VERSION).
This repository is a fork from [https://github.com/SLbatteryboy/BatteryBinMonitor-MARKS-VERSION](https://github.com/SLbatteryboy/BatteryBinMonitor-MARKS-VERSION) which is a fork from [https://github.com/calebwelsh01/BatteryBinMonitor](https://github.com/calebwelsh01/BatteryBinMonitor).<br>
The branches are :
- `main`
- `exhibition-demonstration`
- `geek-boy-SANDPIT`

The branch used for code under the `BatteryBin` directory is `exhibition-demonstration`.<br>
**Ensure any changes are merged into `exhibition-demonstration` so as to be able to update code for the Raspberry Pi.**

</div>
<br>

**<span style="background-color: orange;color:black;">Note</span>**
<br/>
<span style="background-color: orange;color:black;">There is no need to set up a python virtual environment or `.env` file as this is taken care of with the [uv tool](https://docs.astral.sh/uv/).
See section [Software Setup Of Raspberry Pi](#software-setup-of-raspberry-pi) below.</span>

### Running The Application
The application is run using the following command:

```
uv run battery-bin
```

Most required options can be set up in the [application configuration file](#configuration-file-set-up) as outlined in the [section below](#configuration-file-set-up).

To show the options that can be used for the application use the following command:

```
uv run battery-bin --help
```

This will use the settings from the [configuration file](#configuration-file-set-up) to run the application.
These are the functionalities that it performs:
- Button monitoring and detection-cycle control
- Webcam capture
- OpenAI vision identification
- XML result creation
- Supabase upload
- Retrying photo/XML pairs that have not uploaded successfully

For more details on running the command see the [Running BatteryBin](#running-batterybin) section.

### Project Structure
A typical project directory looks like this:

```bash
BatteryBin/
├── _camera_capture
│   ├── .uploaded_state.json    # upload state; do not commit
├── docs
│   ├── Battery-Bin-Wiring-1.png
│   └── Battery-Bin-Wiring-2.png
├── _setup
│   └── battery-bin.service.EXAMPLE # Example file for systemd
├── src
│   ├── battery_bin
│   │   ├── Arduino
│   │   │   ├── battery_bin_solenoid_controller.ino
│   │   │   │   └── battery_bin_solenoid_controller.ino
│   │   │   └── arduino_input_code.ino
│   │   ├── _archive
│   │   │   ├── identify_battery.py
│   │   │   └── python_listener.py
│   │   ├── config
│   │   │   └── app_config.py
│   │   ├── controllers
│   │   │   ├── db
│   │   │   │   └── photo_storage_mgr.py
│   │   │   ├── electronic_scales
│   │   │   │   ├── electronic_weight_scales.py
│   │   │   │   └── hx711_weight_scales.py
│   │   │   ├── rpi
│   │   │   │   └── rpi_gpio_pin.py
│   │   │   ├── battery_identify_mgr.py
│   │   │   └── realtime_socket.py
│   │   ├── error_handling
│   │   │   └── battery_bin_exception.py
│   │   ├── __init__.py
│   │   └── batterybin.py
│   └── utils.py
├── webserver                           # Local NodeJS webserver that  
│   │                                   # manages API calls
│   ├── bin                             # Simulators used for testing
│   │   ├── raspberry_pi_simulator
│   │   │   └── pinctrl.js
│   │   └── electronic_weight_scales_simulator.js
│   ├── controllers
│   ├── public
│   │   ├── images
│   │   ├── js
│   │   │   └── monitor_status.js
│   │   └── styles.css
│   ├── routes
│   ├── scripts
│   │   └── build-css.js
│   ├── styles
│   │   ├── base.css
│   │   ├── layout.css
│   │   └── status.css
│   ├── views
│   ├── batterybin_webserver.js
│   ├── package-lock.json
│   └── package.json
├── README.md
├── _battery_bin_config             # Battery Bin config file; do not commit
├── _battery_bin_config.example     # Battery Bin sample config file
├── pyproject.toml                  # Python project file for the application
└── uv.lock                         # File used to manage project using `uv`
```

The precise files in the repository may vary. The script saves photos and XML results to `--bin-dir`, which defaults to the directory `camera_capture` in the script's own directory.

## Raspberry Pi Connect
Raspberry Pi Connect expired **28 Oct 2026**. 
- https://connect.raspberrypi.com/organisations/0c3bbf8f-137a-4afe-85ca-ceeabb17f147/devices

## Demonstration Set Up

### Browser In Kiosk Mode
For the screen associated with the Battery Bin the browser is set up to start in "**kiosk**" mode.
This means that the browser will start in full screen mode.
To access the desktop via the Raspberry Pi UI use the keys `ALT` + `TAB` to bring a terminal to the front and kill the browser process.

The autostart up of the browser is set up in the directory `~/.config/autostart/` in the `.desktop` file. 

<span style="background-color: yellow;">**Note: Need keyboard and mouse!**</span>

### Set Up Wifi

1. Run `sudo raspi-config`
2. Select `System Options`
3. Select `Wireless LAN`
4. Enter the Wireless SSID name
5. Enter the Wireless SSID password
6. Confirm connection works
    <!-- - ```shell
      ping -c 5 google.com
      ``` -->

## Software Setup Of Raspberry Pi

These instructions assume Debian or Ubuntu or another compatible Linux installation on the Raspberry Pi.

### 1. Update the Raspberry Pi package system and install system packages

```bash
sudo apt update
sudo apt full-upgrade -y
sudo apt install python3 python3-pip liblgpio-dev python3-venv swig python3-dev -y
```

The `swig`, `liblgpio-dev`, and `python3-dev` packages are needed if `lgpio` and are built in the virtual environment.

There is no need to perform seperate python `pip` installation of modules as this is taken care of by the [**uv** tool](https://docs.astral.sh/uv/).

### 2. Allow the service user to access GPIO
The user logged into the Raspberry Pi needs special permissions to access the GPIO pins. Permissions are granted by `root` using the `usermod` command. 

For currently set up Raspberry Pi's, the users that are used to run the application are one of the following:
- `staff`
` `admin`

For a service running as the `staff` user:

```bash
sudo usermod -aG gpio staff
```

For a service running as the `admin` user:

```bash
sudo usermod -aG gpio admin
```

Log out and back in (or reboot) for the group change to take effect.

### 3. Install Required Tools
**Raspberry Pi must have (install in this order):**

- `pinctrl` (Updates GPIO pins)
    - This should all ready be installed as default
    - It is installed as part of the `raspi-utils-core` package
    - Check if installed:
        - `dpkg -L raspi-utils-core | grep pinctrl`
            - Expected output:
            
            - ```
                /usr/bin/pinctrl
                /usr/share/bash-completion/completions/pinctrl
                ```
        - `which pinctrl`
            - Expected output:
            
            - ```
                /usr/bin/pinctrl
                ```

- `uv` (Manages python project)
    - install using (no `sudo` needed):
        - `curl -LsSf https://astral.sh/uv/install.sh | sh`
        - Installs into `/home/staff/.local/bin`
    - See [uv](https://docs.astral.sh/uv/) for usage.

- `nvm` (Manages NodeJS)
    - install using (no `sudo` needed):
        - `curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.8/install.sh | bash`
        - Installs into `/home/staff/.nvm`                
    - install for `root` as well for `systemctl`
        - `sudo su -`
        - `curl -o- https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.8/install.sh | bash`
        - Installs into `/root/.nvm`
    - See [NVM Guide](https://www.nvmnode.com/guide/) for ussage
    
- `npm` (Manages NodeJS project)
    - install using (no `sudo` needed):
        - `nvm install --lts`
    - See [npm docs](https://docs.npmjs.com/cli/v12/commands/npm) for usage
         
- `node` (Runs javascript executables)
    - update to version 26.x
    - ```
        curl -fsSL https://deb.nodesource.com/setup_26.x -o /tmp/nodesource_setup.sh
        sudo -E bash /tmp/nodesource_setup.sh
        sudo apt install -y nodejs
        ```
    - verify using
    - `node -v`
        - Expect
        - ```
            v26.13.0
            ```
    - See [Learn Node.js](https://nodejs.org/learn) for usage
    
### 4. Install Battery Bin software
- Download Battery Bin software from Github
    - `git clone https://github.com/geek-boy/BatteryBinMonitor-MARKS-VERSION.git`
    - `cd BatteryBinMonitor-MARKS-VERSION.git`
- Install **webserver**
    - The `webserver` handles API requests for the application, and presents Battery Bin data in a web browser.
    - It is built using [Node.js](https://nodejs.org/learn) and therefore needs a seperate installation from the python install.
    - To install
        - From project root directory:
            - `cd webserver`
            - `npm install`
            - `cd ..`
        - Confirm that it is working by using a web browser on the Raspberry Pi and navigate to http://localhost:3000 or http://127.0.0.1:3000.
- Install **battery-bin**
    - From project root directory:
        - `uv run`
        - Check installation
            - `uv run battery-bin --help`
    - This will install the required python modules, the python virtual environment and create the command `battery-bin`.

### 4. Set Up Supabase

Supabase is used as a database for storing Battery Bin data and uses a Supabase Storage bucket named `battery-photos` to store uploaded images.
The Battery Bin application web interface retrieves stored battery information from Supabase and displays it.
The Supabase project should all ready be set up and being used for all Raspberry Pi installations.
If a new Supabase project is needed see section [Creating Supabase Database And Storage Bucket](#creating-supabase-database-and-storage-bucket).


#### Add URL And API Key
For Supabase, the application uses these environment variables, in the [application configuration file](#configuration-file-set-up):

| Variable |Default Value| Purpose |
|---|---|---|
| `SUPABASE_URL` |NONE|Supabase project URL|
| `SUPABASE_KEY` |NONE|Supabase API key used by the uploader; use the key required by your configured upload policies and keep it secret|
| `SUPABASE_ENABLE_UPLOADS`|`True`|A flag to enable/disable uploads to Supabase.<br>This is set `True` by default.|

#### Creating Supabase Database And Storage Bucket 
**TODO: Add instructions for set up**


If the database schema is needed, run the SQL in `schema.sql` using the Supabase SQL Editor.

**Security note:** An earlier version of `upload_battery_data.py` contained a hard-coded Supabase `service_role` key. If that key was ever committed or shared, regenerate it in Supabase. A `service_role` key bypasses row-level security and must never be committed to the repository. Use environment variables or command-line flags for credentials, and use the least-privileged key compatible with the application's upload policies.

### 5. Set Up OpenAI

This should all ready be set up and being used for all Raspberry Pi installations.
If a new OpenAI is needed see section [Creating OpenAI API Key](#creating-openai-api-key)


The application uses these environment variables:

| Variable |Default Value|Purpose |
|---|---|---|
| `OPENAI_API_KEY` | NONE|OpenAI API key used for vision identification |
| `OPENAI_MODEL` |`gpt-4o-mini`|The OpenAI Model to use for OpenAI prompt|
| `OPENAI_TIMEOUT_S` |`30`|The timeout, in seconds, allowed before register no response from OpenAI|

#### Creating OpenAI API Key
##### ToDo
OpenAI API usage may require billing or credits to be enabled.

### 5. Configure the systemd service environment

`systemd` does not automatically read `~/.bashrc`. Configure the service to load the [Battery Bin configuration file](#configuration-file-set-up) directly. Adjust the paths, username and the service name to match your installation.

Example service settings:

```ini
[Unit]
Description=Battery Bin
After=network-online.target
Wants=network-online.target

[Service]
User=staff
WorkingDirectory=/home/staff/BatteryBin
EnvironmentFile=/home/staff/BatteryBin/_battery_bin_config
ExecStart=/home/staff/.local/bin/uv

[Install]
WantedBy=multi-user.target
```

## Running BatteryBin

The application is run using the following command:

```bash
uv run battery-bin
```

There is no need to set up python virtual environment or python environment files, as these are handled by the [uv tool](https://docs.astral.sh/uv/).

The command can be run with different options whilst developing and testing the application. But for the running of the production version, it is strongly recommended to use the environment variables in the [configuration file](#configuration-file-set-up). 

Available modes:

| Command | Purpose |
|---|---|
| `uv run battery-bin` | Normal mode: wait for a button press and process each detection cycle. |
| `uv run battery-bin --test` | Run a full detection cycle immediately without waiting for the button. |
| `uv run battery-bin --sync-only` | Attempt to upload pending items, then exit. |
| `uv run battery-bin --camera2 -1` | Use one camera instead of the default two-camera setup. |
| `uv run battery-bin --no-upload` | Run locally without uploading to Supabase. |

Other supported options include:
- `--bin-dir`
- `--camera`
- `--resolution WxH`
- `--autofocus on|off`
- `--focus`
- `--brightness`
- `--sync-interval`
- `--api-key`
- `--supabase-url`
- `--supabase-key`

Run `uv run battery-bin --help` to check the options supported by the version installed on your device.

### Upload Retry Behaviour

If a direct upload fails, the local photo/XML pair remains available for a later retry. While the system is idle, BatteryBin checks for pending uploads at the interval set by `--sync-interval` (default: 5 minutes). The `.uploaded_state.json` file tracks upload state and should not be committed to Git.

## Website is unable to be accessed at the moment
- https://calebwelsh01.github.io/BatteryBinMonitor/

## Web interface and Supabase data

Supabase stores the battery photos and associated identification data. The storage bucket is named `battery-photos`; the database structure is documented in `schema.sql` when that file is present in the repository.

The project's `index.html` web interface can retrieve and display battery records from Supabase. If hosting it with GitHub Pages, configure the repository's Pages settings and ensure that any data access uses appropriate Supabase policies. Never put a privileged service-role key in client-side HTML or JavaScript.

## Troubleshooting

### Error is `gpiozero.exc.BadPinFactory: Unable to load any default pin factory!`

Confirm that `lgpio` is installed in the same Python environment used to run the script:

```bash
source .venv/bin/activate
python -c "import lgpio; print('lgpio OK')"
```

To expose the underlying GPIO backend error, try:

```bash
GPIOZERO_PIN_FACTORY=lgpio uv run battery-bin --test
```

### Error is `error: command 'swig' failed: No such file or directory`

Install the build dependencies, then retry the package installation:

```bash
sudo apt install swig liblgpio-dev python3-dev
source .venv/bin/activate
pip install lgpio
```

### Permission denied on `/dev/gpiochip*`

Add the account running BatteryBin to the `gpio` group and log in again:

```bash
sudo usermod -aG gpio staff
```

Replace `staff` if your service runs under a different user.

### The script works in a terminal but not as a service

Check that the service uses the same virtual environment where the dependencies were installed, that `WorkingDirectory` points to the project directory, and that `EnvironmentFile` points to the `_battery_bin_config` file. Review the service logs:

```bash
sudo journalctl -u battery-bin -f
```

Use the correct unit name if it differs from `battery-bin`.

### A camera cannot be opened

Check which video devices are present:

```bash
ls /dev/video*
```

Then test the camera indexes configured with `--camera1` and `--camera2`.
If only one webcam is connected or available, use `--camera2 -1`.

### Uploads are failing

Check that `SUPABASE_URL` and `SUPABASE_KEY` are set correctly, that the `battery-photos` bucket exists, and that the configured key and Supabase policies permit the upload. Failed photo/XML pairs should remain in the local backlog for retry. **Do not share API keys** when posting logs for help.

## Planned future improvements

These are possible future additions and are **not described as currently implemented**:

- Digital scales to measure and record battery weight
- Motion-activated lighting
- An additional camera
- Improved battery categorisation and more detailed battery history/statistics
- Exploring a custom-trained YOLO model to identify damaged, swollen, or broken batteries

## Contributing and maintenance

BatteryBin is under development. When changing hardware or software, update this README to reflect the tested behaviour and current wiring. Keep credentials and local upload-state files out of version control.
