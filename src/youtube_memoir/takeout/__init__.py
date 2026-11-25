"""Takeout archive reading: HTML conversion, JSON parsing and record normalization."""

from .html import TakeoutFormatError, convert_html
from .reader import TakeoutArchive, read_archive
from .records import Observation, normalize

__all__ = ["Observation", "TakeoutArchive", "TakeoutFormatError", "convert_html", "normalize",
           "read_archive"]
