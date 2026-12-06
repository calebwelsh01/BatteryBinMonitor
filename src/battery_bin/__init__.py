import logging
from .batterybin import main

# Set Logging format
# logging.basicConfig(format='%(asctime)s.%(msecs)03d %(message)s', datefmt='%Y-%m-%d %H:%M:%S',level=logging.INFO)
logging.basicConfig(format='%(asctime)s.%(msecs)03d :: %(message)s', datefmt='%H:%M:%S',level=logging.INFO)

__all__ = ["main"]
