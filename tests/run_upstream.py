"""Run the PyDOT 4.0.1 source distribution's tests against pydot-rs."""

import argparse
from pathlib import Path
import sys

import pydot_rust
import pytest
from pydot_rust import _vendor, classes, core, dot_parser, exceptions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path, help="Extracted PyDOT 4.0.1 source directory")
    args = parser.parse_args()
    tests = args.upstream.resolve() / "test"
    if not (tests / "test_api.py").is_file():
        parser.error("Expected the PyDOT upstream test directory.")

    aliases = {
        "": pydot_rust,
        ".core": core,
        ".classes": classes,
        ".dot_parser": dot_parser,
        ".exceptions": exceptions,
        "._vendor": _vendor,
    }
    for suffix, module in aliases.items():
        sys.modules["pydot" + suffix] = module
    return pytest.main(["-q", str(tests)])


if __name__ == "__main__":
    raise SystemExit(main())
