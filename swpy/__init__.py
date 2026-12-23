"""SWPy: access KASI space-weather data through the SWPy distribution API."""

from swpy.client import Client
from swpy.read import read_csv, read_fits, read_image

__all__ = ["Client", "read_csv", "read_fits", "read_image"]
__version__ = "0.2.0"
