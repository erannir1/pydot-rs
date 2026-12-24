"""Expose the native DOT parser and the optional legacy parser helpers."""

import logging

from . import _native

logging.getLogger("pydot.dot_parser").debug("pydot dot_parser module initializing")


def parse_dot_data(source, *, strict_input=False, max_bytes=None):
    """Read DOT text using the thread-safe Rust parser."""
    return _native.parse(source, strict_input=strict_input, max_bytes=max_bytes)


def __getattr__(name):
    """Load the optional legacy result types only for callers that request them."""
    if name in {"HTML", "GraphParser", "P_AttrList", "DefaultStatement", "graphparser"}:
        from . import _legacy_parser

        return getattr(_legacy_parser, name)
    raise AttributeError(name)
