"""Compare DOT serialization and SVG rendering on pre-parsed UTF-8 DOT files."""

import argparse
from contextlib import nullcontext
from hashlib import sha256
import json
from pathlib import Path
import platform
import shutil
from statistics import median, quantiles
import subprocess
from time import perf_counter_ns
from unittest.mock import patch

import pydot
import pydot_rust
from pydot_rust import _native

from compare import edge_count
from operations import cpu_name


def summary(samples):
    lower, _, upper = quantiles(samples, n=4, method="inclusive")
    return {"median": median(samples), "p25": lower, "p75": upper}


def compare_dot(path, reference, candidate, repeat, warmups):
    cases = (("pydot", reference), ("pydot_rs", candidate))
    samples = {name: [] for name, _ in cases}
    expected = tuple(graph.to_string() for graph in reference)
    for round_number in range(repeat + warmups):
        order = cases if round_number % 2 == 0 else cases[::-1]
        for name, graphs in order:
            start = perf_counter_ns()
            output = tuple(graph.to_string() for graph in graphs)
            elapsed_ms = (perf_counter_ns() - start) / 1_000_000
            if output != expected:
                raise ValueError(f"{path}: {name} produced different DOT")
            if round_number >= warmups:
                samples[name].append(elapsed_ms)
    return {name: summary(values) for name, values in samples.items()}


def compare(path, repeat, warmups):
    data = path.read_bytes()
    source = data.decode("utf-8")
    reference = pydot.graph_from_dot_data(source)
    candidate = pydot_rust.graph_from_dot_data(source)
    if not reference or not candidate:
        raise ValueError(f"{path}: one or both parsers rejected the input")
    dot_times = compare_dot(path, reference, candidate, repeat, warmups)

    keys = ("pydot", "pydot_rs_before", "pydot_rs")
    samples = {key: [] for key in keys}
    original_render = _native.render

    def render_without_path_resolution(program, arguments, working_dir, *, resolve_path=False):
        return original_render(program, arguments, working_dir, resolve_path=False)

    expected = tuple(graph.create_svg() for graph in reference)
    for round_number in range(repeat + warmups):
        # Rotate the starting position so each implementation runs first
        # equally often when the number of rounds is a multiple of three.
        start_index = round_number % len(keys)
        for key in keys[start_index:] + keys[:start_index]:
            graphs = reference if key == "pydot" else candidate
            launcher = (
                patch.object(_native, "render", render_without_path_resolution)
                if key == "pydot_rs_before"
                else nullcontext()
            )
            with launcher:
                start = perf_counter_ns()
                output = tuple(graph.create_svg() for graph in graphs)
                elapsed_ms = (perf_counter_ns() - start) / 1_000_000
            if output != expected:
                raise ValueError(f"{path}: {key} produced different SVG bytes")
            if round_number >= warmups:
                samples[key].append(elapsed_ms)

    paired_deltas = {
        key: summary([
            current - other
            for current, other in zip(samples["pydot_rs"], samples[key])
        ])
        for key in keys[:-1]
    }
    return {
        "file": path.name,
        "dot_sha256": sha256(data).hexdigest(),
        "edges": edge_count(reference),
        "graphs": len(reference),
        "dot_text_equal": True,
        "dot_times_ms": dot_times,
        "svg_bytes": sum(map(len, expected)),
        "svg_sha256": [sha256(svg).hexdigest() for svg in expected],
        "svg_bytes_equal": True,
        "times_ms": {key: summary(values) for key, values in samples.items()},
        "paired_delta_ms": paired_deltas,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--repeat", type=int, default=21)
    parser.add_argument("--warmups", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeat < 2 or args.warmups < 0:
        parser.error("Use at least two timed runs and a non-negative warm-up count.")
    if not shutil.which("dot"):
        parser.error("Graphviz dot is required.")

    report = {
        "environment": {
            "platform": f"{platform.system()} {platform.machine()}",
            "cpu": cpu_name(),
            "python": platform.python_version(),
            "pydot": pydot.__version__,
            "pydot_rs": pydot_rust.__version__,
            "libc": " ".join(platform.libc_ver()),
            "graphviz": subprocess.run(
                ["dot", "-V"], capture_output=True, text=True, check=True
            ).stderr.strip(),
        },
        "samples": args.repeat,
        "warmups": args.warmups,
        "results": [],
    }
    for path in args.files:
        row = compare(path, args.repeat, args.warmups)
        report["results"].append(row)
        times = row["times_ms"]
        print(
            f"{path.name:<25} {times['pydot']['median']:8.2f} ms PyDOT  "
            f"{times['pydot_rs_before']['median']:8.2f} ms before  "
            f"{times['pydot_rs']['median']:8.2f} ms current  "
            f"{row['svg_bytes']:>8,} SVG bytes equal",
            flush=True,
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
