"""Measure equivalent public API operations in PyDOT and pydot-rs."""

import argparse
from dataclasses import dataclass
import gc
import json
from pathlib import Path
import platform
import re
import shutil
from statistics import median
import subprocess
from time import perf_counter_ns
from types import ModuleType
from typing import Callable

import pydot
import pydot_rust


@dataclass(frozen=True)
class Case:
    name: str
    work: str
    prepare: Callable[[ModuleType], Callable[[], object]]


def chain(count):
    return [(f"n{index}", f"n{index + 1}") for index in range(count)]


def cases():
    edges = chain(500)
    source = "digraph G {\n" + "\n".join(
        f'  {start} -> {end} [label="link"];' for start, end in edges
    ) + "\n}"
    matrix = [[x + 1 == y for y in range(80)] for x in range(80)]

    def prepare_insert(module):
        graph = module.Dot()
        objects = [module.Edge(start, end) for start, end in edges]

        def insert():
            for edge in objects:
                graph.add_edge(edge)
            return graph

        return insert

    def prepare_render(module):
        graph = module.graph_from_edges(chain(60), directed=True)
        return lambda: graph.create(format="svg")

    return [
        Case("graph_from_dot_data", "500 labeled edges", lambda m: lambda: m.graph_from_dot_data(source)[0]),
        Case("graph_from_edges", "500 endpoint pairs", lambda m: lambda: m.graph_from_edges(edges, directed=True)),
        Case("Graph.add_edge", "500 prebuilt Edge objects", prepare_insert),
        Case("graph_from_adjacency_matrix", "80 × 80 directed matrix", lambda m: lambda: m.graph_from_adjacency_matrix(matrix, directed=True)),
        Case("Graph.to_string", "500-edge graph", lambda m: m.graph_from_edges(edges, directed=True).to_string),
        Case("Dot.create(svg)", "60-edge graph, Graphviz subprocess", prepare_render),
    ]


def comparable(value):
    return value if isinstance(value, (str, bytes)) else value.to_string()


def measure(case, samples, warmups):
    modules = (pydot, pydot_rust)
    left, right = (comparable(case.prepare(module)()) for module in modules)
    if left != right:
        raise RuntimeError(f"{case.name} produced different output.")
    for _ in range(warmups):
        for module in modules:
            case.prepare(module)()

    times = {module: [] for module in modules}
    for index in range(samples):
        order = modules if index % 2 == 0 else modules[::-1]
        for module in order:
            operation = case.prepare(module)
            gc.collect()
            start = perf_counter_ns()
            result = operation()
            duration = perf_counter_ns() - start
            times[module].append(duration / 1_000_000)
            del result
    python_ms, rust_ms = (median(times[module]) for module in modules)
    return {
        "operation": case.name,
        "workload": case.work,
        "python_ms": python_ms,
        "rust_ms": rust_ms,
        "speedup": python_ms / rust_ms,
        "output_equal": True,
    }


def cpu_name():
    path = Path("/proc/cpuinfo")
    if path.is_file():
        match = re.search(r"^model name\s*: (.+)$", path.read_text(), re.MULTILINE)
        if match:
            return match[1]
    return platform.processor() or platform.machine()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=9)
    parser.add_argument("--warmups", type=int, default=2)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeat < 1 or args.warmups < 0:
        parser.error("Use at least one timed run and a non-negative warm-up count.")
    if not shutil.which("dot"):
        parser.error("Graphviz dot is needed for the rendering case.")

    results = []
    for case in cases():
        item = measure(case, args.repeat, args.warmups)
        results.append(item)
        print(
            f"{case.name:29} {item['python_ms']:9.3f} ms"
            f" → {item['rust_ms']:9.3f} ms  {item['speedup']:7.2f}×",
            flush=True,
        )
    info = {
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
        "samples": args.repeat,
        "warmups": args.warmups,
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
