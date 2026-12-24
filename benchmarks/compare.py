"""Compare equivalent pydot objects on DOT files or a generated graph."""

import argparse
from pathlib import Path
import platform
from statistics import median
from time import perf_counter

import pydot
import pydot_rust
from pydot_rust import _native


def timed(parser, source):
    start = perf_counter()
    parsed = parser(source)
    elapsed = perf_counter() - start
    if not parsed:
        raise ValueError("Input failed to parse during timing.")
    return elapsed


def edge_count(graphs):
    pending = list(graphs)
    count = 0
    while pending:
        graph = pending.pop()
        count += len(graph.get_edges())
        pending.extend(graph.get_subgraphs())
    return count


def compare(label, source, repetitions):
    reference = pydot.graph_from_dot_data
    candidate = pydot_rust.graph_from_dot_data
    reference_graphs = reference(source)
    candidate_graphs = candidate(source)
    if not reference_graphs or not candidate_graphs:
        raise ValueError(f"{label}: one or both parsers rejected the input.")
    if [g.to_string() for g in reference_graphs] != [
        g.to_string() for g in candidate_graphs
    ]:
        raise ValueError(f"{label}: parsers produced different DOT output.")
    edges = edge_count(reference_graphs)
    route = "Rust" if _native.parse(source) is not None else "Python fallback"
    del reference_graphs, candidate_graphs

    parsers = (reference, candidate)
    samples = {parser: [] for parser in parsers}
    for round_number in range(repetitions):
        order = parsers if round_number % 2 == 0 else parsers[::-1]
        for parser in order:
            samples[parser].append(timed(parser, source))
    reference_ms = 1000 * median(samples[reference])
    candidate_ms = 1000 * median(samples[candidate])
    return edges, route, reference_ms, candidate_ms


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="*", help="Benchmark these UTF-8 DOT files.")
    parser.add_argument("--edges", type=int, default=1000, help="Size of the generated input.")
    parser.add_argument("--repeat", type=int, default=5)
    args = parser.parse_args()
    if args.edges < 1 or args.repeat < 1:
        parser.error("Both edge count and repetition count must be positive.")

    if args.files:
        cases = ((path.name, path.read_bytes()) for path in args.files)
    else:
        lines = (
            f'"node_{i}" -> "node_{i + 1}" [label="imports"];'
            for i in range(args.edges)
        )
        source = "digraph dependencies {\n" + "\n".join(lines) + "\n}"
        cases = [("generated graph", source.encode("utf-8"))]

    print(f"Python {platform.python_version()}, pydot {pydot.__version__}")
    print(f"Median of {args.repeat} runs, including creation of pydot objects.")
    print("| Input | Bytes | Edges | pydot (ms) | pydot-rs (ms) | Speedup | Route |")
    print("| --- | ---: | ---: | ---: | ---: | ---: | --- |")
    for label, data in cases:
        try:
            edges, route, reference_ms, candidate_ms = compare(
                label, data.decode("utf-8"), args.repeat
            )
        except (UnicodeDecodeError, ValueError) as error:
            parser.exit(status=1, message=f"{error}\n")
        print(
            f"| {label} | {len(data):,} | {edges:,} | {reference_ms:.3f} |"
            f" {candidate_ms:.3f} | {reference_ms / candidate_ms:.2f}x | {route} |",
            flush=True,
        )


if __name__ == "__main__":
    main()
