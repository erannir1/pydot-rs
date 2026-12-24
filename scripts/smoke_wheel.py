"""Exercise the installed distribution through its public Python API."""

import argparse
from importlib.metadata import version

import pydot_rust as dot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--version")
    args = parser.parse_args()

    installed = version("pydot-rust")
    if args.version:
        assert installed == args.version.removeprefix("v"), installed

    [graph] = dot.graph_from_dot_data("digraph app { login -> home }", strict_input=True)
    graph.add_edge(dot.Edge("home", "logout"))
    [round_trip] = dot.graph_from_dot_data(graph.to_string(), strict_input=True)
    assert len(round_trip.get_edges()) == 2
    if args.render:
        assert b"<svg" in round_trip.create_svg()
    print(f"pydot-rust {installed} installed and passed the smoke test")


if __name__ == "__main__":
    main()
