"""Compare equivalent pydot objects on a generated graph."""

import argparse
import platform
from statistics import median
from time import perf_counter

import pydot
import pydot_rust


def timed(parser, source, repeat):
    samples = []
    for _ in range(repeat):
        start = perf_counter()
        [graph] = parser(source)
        samples.append(perf_counter() - start)
        del graph
    return median(samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edges", type=int, default=1000)
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    if args.edges < 1 or args.repeat < 1:
        parser.error("Both edge count and repetition count must be positive.")

    lines = (f'"node_{i}" -> "node_{i + 1}" [label="imports"];' for i in range(args.edges))
    source = "digraph dependencies {\n" + "\n".join(lines) + "\n}"
    with_native = pydot_rust.graph_from_dot_data
    reference = pydot.graph_from_dot_data
    [native_graph] = with_native(source)
    [reference_graph] = reference(source)
    if native_graph.to_string() != reference_graph.to_string():
        raise RuntimeError("The native and reference parsers produced different outputs.")
    del native_graph, reference_graph

    reference_time = timed(reference, source, args.repeat)
    native_time = timed(with_native, source, args.repeat)
    print(f"Python {platform.python_version()}, pydot {pydot.__version__}, {args.edges:,} edges")
    print(f"Median of {args.repeat} runs, including creation of pydot objects")
    print(f"pydot: {reference_time:.4f}s; pydot-rust: {native_time:.4f}s")
    print(f"Speedup on this generated graph: {reference_time / native_time:.1f}x")


if __name__ == "__main__":
    main()
