from pathlib import Path
import subprocess
import sys
import threading
import time
import logging

def get_project_root() -> Path:
    return Path(__file__).parent.parent

def is_number(value):
    try:
        float(value)
        return True
    except ValueError:
        return False

def wait_for_change(get_value, timeout=1.0, interval=0.1):
    initial_value = get_value()
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        time.sleep(min(interval, deadline - time.monotonic()))
        current_value = get_value()

        if current_value != initial_value:
            return True, current_value
    return False, get_value()

class Worker(threading.Thread):
    def __init__(self,interval=0.5, *args, **keywords):
        threading.Thread.__init__(self,*args, **keywords)

        self.args = args
        self.interval = interval
        self._has_started = False
        self.killed = False

    @property
    def has_started(self):
        return self._has_started

    @property
    def is_running(self):
        # print(f"{datetime.now()}: is_running Worker {self}")
        return self.is_alive()

    def start(self):
        if self._has_started:
            raise RuntimeError("Worker thread can only be started once")

        self.__run_backup = self.run
        self.run = self.__run      
        threading.Thread.start(self)

        self._has_started = True
        # print(f"{datetime.now()}: Started Worker {self}")

    def __run(self):
        sys.settrace(self.globaltrace)
        self.__run_backup()
        self.run = self.__run_backup

    def globaltrace(self, frame, event, arg):
        if event == 'call':
            return self.localtrace
        else:
            return None

    def localtrace(self, frame, event, arg):
        if self.killed:
            # print(f"{datetime.now()}: Killed Worker {self}")

            if event == 'line':
                raise SystemExit()
        return self.localtrace

    def kill(self):
        self.killed = True


class CommandLineCommand:
    def __init__(self) -> None:
        self._command_to_run = []
        self.keyboard_interrupt = False

    @property
    def command_to_run(self) -> list:
        return self._command_to_run

    @command_to_run.setter
    def command_to_run(self, command_to_run:list):
        self._command_to_run = command_to_run

    def _run(self, *args: str) -> str:
        if (len(self._command_to_run) == 0):
            raise Exception("ERROR CommandLineCommand: No command set!")

        list_args=[]
        for i in range(len(args)):
            list_args.append(args[i])

        run_command=self._command_to_run + list_args

        try:
            result = subprocess.run(
                run_command,
                check=True,
                capture_output=True,
                text=True,
            )

            return result.stdout.strip()

        except KeyboardInterrupt:
            self.keyboard_interrupt = True
            return ""

        except Exception as e:
            # if (self.keyboard_interrupt):
            #     print("CommandLineCommand Runtimeerror in Keyboard Interrrupt")
            # else:
            print(f"\nERROR in CommandLineCommand._run():\n\t{e}\n")
