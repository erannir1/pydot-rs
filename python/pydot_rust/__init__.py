"""Graphviz DOT compatibility API backed by pydot-rs."""

import logging

__author__ = "Ero Carrera and Rust Migration contributors"
__version__ = "0.2.0"
__license__ = "MIT"

_logger = logging.getLogger("pydot")
_logger.debug("pydot initializing")
_logger.debug("pydot %s", __version__)

from .classes import FrozenDict
from .core import *
from .exceptions import Error, PydotException
