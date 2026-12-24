"""Measure separate and shared Graphviz rendering on pre-parsed DOT files."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import shutil
import subprocess
from time import perf_counter_ns

import pydot
import pydot_rust

from compare import edge_count
from operations import cpu_name
from render_svg import summary

FORMATS = ("svg", "plain")


def separately(graphs):
    return tuple({name: graph.create(format=name) for name in FORMATS} for graph in graphs)


def together(graphs):
    return tuple(graph.create_many(FORMATS) for graph in graphs)


def compare(path, repeat, warmups):
    data = path.read_bytes()
    source = data.decode("utf-8")
    reference = pydot.graph_from_dot_data(source)
    graphs = pydot_rust.graph_from_dot_data(source)
    if not reference or not graphs:
        raise ValueError(f"{path}: one or both parsers rejected the input")
    if [graph.to_string() for graph in reference] != [graph.to_string() for graph in graphs]:
        raise ValueError(f"{path}: the libraries produced different DOT")
    expected = separately(reference)

    cases = (("separate", separately), ("combined", together))
    samples = {name: [] for name, _ in cases}
    for index in range(repeat + warmups):
        order = cases if index % 2 == 0 else cases[::-1]
        for name, operation in order:
            start = perf_counter_ns()
            outputs = operation(graphs)
            elapsed_ms = (perf_counter_ns() - start) / 1_000_000
            if outputs != expected:
                raise ValueError(f"{path}: {name} produced different output from PyDOT")
            if index >= warmups:
                samples[name].append(elapsed_ms)

    times = {name: summary(values) for name, values in samples.items()}
    return {
        "file": path.name,
        "dot_sha256": sha256(data).hexdigest(),
        "graphs": len(graphs),
        "edges": edge_count(graphs),
        "output_bytes_equal": True,
        "outputs": [
            {
                name: {"bytes": len(contents), "sha256": sha256(contents).hexdigest()}
                for name, contents in graph_outputs.items()
            }
            for graph_outputs in expected
        ],
        "times_ms": times,
        "speedup": times["separate"]["median"] / times["combined"]["median"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--repeat", type=int, default=15)
    parser.add_argument("--warmups", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeat < 2 or args.warmups < 0:
        parser.error("Use at least two timed runs and a non-negative warm-up count.")
    if not shutil.which("dot"):
        parser.error("Graphviz dot is required.")

    rows = []
    for path in args.files:
        row = compare(path, args.repeat, args.warmups)
        rows.append(row)
        print(
            f"{row['file']:<25} {row['times_ms']['separate']['median']:8.2f} ms → "
            f"{row['times_ms']['combined']['median']:8.2f} ms  "
            f"{row['speedup']:.2f}×, both outputs equal",
            flush=True,
        )
    report = {
        "environment": {
            "platform": f"{platform.system()} {platform.machine()}",
            "cpu": cpu_name(),
            "python": platform.python_version(),
            "pydot": pydot.__version__,
            "pydot_rs": pydot_rust.__version__,
            "graphviz": subprocess.run(
                ["dot", "-V"], capture_output=True, text=True, check=True
            ).stderr.strip(),
        },
        "formats": FORMATS,
        "samples": args.repeat,
        "warmups": args.warmups,
        "results": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
