from typing import TypedDict

class BatteryBinError(TypedDict):
    error: str  # Error Type
    msg: str   # Error message

class CameraError(BatteryBinError):
    id:int  # Camera ID
    index:int  # Camera index

class BatteryBinException(Exception):
    """Raised as a general error fail in battery-bin."""
    def __init__(self, error_details: BatteryBinError):
        self._error = error_details["error"]
        self._msg = error_details["msg"]
        super().__init__(self.msg)

    @property
    def error(self):
        return self._error

    @property
    def msg(self):
        return self._msg
    
class CameraException(BatteryBinException):
    """Raised as an error fail of attached camera."""
    def __init__(self, error_details: CameraError):
        super().__init__({
            "error":error_details["error"],
            "msg":error_details["msg"]
            })

        self._camera_id = error_details["id"]
        self._camera_index = error_details["index"]

    @property
    def camera_id(self):
        return self._camera_id

    @property
    def camera_index(self):
        return self._camera_index