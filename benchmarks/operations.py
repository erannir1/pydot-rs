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
from tempfile import TemporaryDirectory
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


def batch(graph, name, args, *, edits=False):
    method = getattr(graph, name)

    def run():
        results = [method(*parameters) for parameters in args]
        return (graph, results) if edits else results

    return run


def cases(directory):
    edges = chain(500)
    names = [start for start, _ in edges]
    source = "digraph G {\n" + "\n".join(
        f'  {start} -> {end} [label="link"];' for start, end in edges
    ) + "\n}"
    source_file = directory / "input.dot"
    source_file.write_text(source, encoding="utf-8")
    matrix = [[x + 1 == y for y in range(80)] for x in range(80)]
    incidence = [
        [-1 if column == row else int(column == row + 1) for column in range(80)]
        for row in range(79)
    ]
    compound_source = "digraph G {\n" + "\n".join(
        f"n{i}:out -> {{ subgraph group{i} {{ a{i}:p -> b{i}:q; }}; c{i}; }};"
        for i in range(100)
    ) + "\n}"
    simplify_edges = chain(3000)
    reverse_edges = [(end, start) for start, end in simplify_edges]

    def prepare_insert(module):
        graph = module.Dot()
        objects = [module.Edge(start, end) for start, end in edges]

        def insert():
            for edge in objects:
                graph.add_edge(edge)
            return graph

        return insert

    def make_nodes(module):
        return [module.Node(name, label="item") for name in names]

    def make_groups(module):
        groups = []
        for index in range(25):
            group = module.Subgraph(f"group{index}")
            for start, end in chain(4):
                group.add_edge(module.Edge(start, end))
            groups.append(group)
        return groups

    def graph_with_nodes(module):
        graph = module.Dot()
        for node in make_nodes(module):
            graph.add_node(node)
        return graph

    def graph_with_groups(module):
        graph = module.Dot()
        for group in make_groups(module):
            graph.add_subgraph(group)
        return graph

    def graph_with_edges(module):
        return module.graph_from_edges(edges, directed=True)

    def prepare_reparent(module):
        graph = graph_with_groups(module)
        parent = module.Dot(graph_type="graph")
        return batch(graph, "set_parent_graph", [(parent,)], edits=True)

    def prepare_add_nodes(module):
        return batch(module.Dot(), "add_node", [(node,) for node in make_nodes(module)], edits=True)

    def prepare_add_subgraphs(module):
        groups = [(group,) for group in make_groups(module)]
        return batch(module.Dot(), "add_subgraph", groups, edits=True)

    def prepare_node_text(module):
        nodes = make_nodes(module)
        return lambda: [node.to_string() for node in nodes]

    def prepare_edge_text(module):
        port_edges = [module.Edge(f"{src}:out", f"{dst}:in") for src, dst in edges]
        return lambda: [edge.to_string() for edge in port_edges]

    def prepare_render(module, format):
        graph = module.graph_from_edges(chain(60), directed=True)
        return lambda: graph.create(format=format)

    def prepare_simplify(module, directed):
        repeated = simplify_edges if directed else reverse_edges
        graph = module.graph_from_edges(simplify_edges + repeated * 3, directed=directed)
        graph.set_simplify(True)
        return graph.to_string

    def prepare_write(module, format):
        graph = (
            graph_with_edges(module)
            if format == "raw"
            else module.graph_from_edges(chain(60), directed=True)
        )
        path = directory / f"output.{format}"

        def write():
            return graph.write(path, format=format, encoding="utf-8"), path

        return write

    return [
        Case(
            "graph_from_dot_data", "500 labeled edges",
            lambda m: lambda: m.graph_from_dot_data(source)[0],
        ),
        Case(
            "graph_from_dot_file", "500 labeled edges, UTF-8 file",
            lambda m: lambda: m.graph_from_dot_file(source_file, encoding="utf-8")[0],
        ),
        Case(
            "graph_from_edges", "500 endpoint pairs",
            lambda m: lambda: m.graph_from_edges(edges, directed=True),
        ),
        Case(
            "graph_from_adjacency_matrix", "80 × 80 directed matrix",
            lambda m: lambda: m.graph_from_adjacency_matrix(matrix, directed=True),
        ),
        Case(
            "graph_from_incidence_matrix", "79 × 80 directed matrix",
            lambda m: lambda: m.graph_from_incidence_matrix(incidence, directed=True),
        ),
        Case("Graph.add_node", "500 prebuilt nodes", prepare_add_nodes),
        Case("Graph.add_edge", "500 prebuilt Edge objects", prepare_insert),
        Case("Graph.add_subgraph", "25 subgraphs, 100 edges total", prepare_add_subgraphs),
        Case("Graph.set_parent_graph", "25 subgraphs, 100 edges total", prepare_reparent),
        Case(
            "Graph.get_node", "500 existing node names",
            lambda m: batch(graph_with_nodes(m), "get_node", [(name,) for name in names]),
        ),
        Case(
            "Graph.get_edge", "500 existing endpoint pairs",
            lambda m: batch(graph_with_edges(m), "get_edge", edges),
        ),
        Case(
            "Graph.get_subgraph", "25 existing subgraph names",
            lambda m: batch(graph_with_groups(m), "get_subgraph", [(f"group{i}",) for i in range(25)]),
        ),
        Case("Graph.get_nodes", "List 500 nodes", lambda m: graph_with_nodes(m).get_nodes),
        Case("Graph.get_edges", "List 500 edges", lambda m: graph_with_edges(m).get_edges),
        Case("Graph.get_subgraphs", "List 25 subgraphs", lambda m: graph_with_groups(m).get_subgraphs),
        Case(
            "Graph.del_node", "Remove 500 node names",
            lambda m: batch(graph_with_nodes(m), "del_node", [(name,) for name in names], edits=True),
        ),
        Case(
            "Graph.del_edge", "Remove 500 endpoint pairs",
            lambda m: batch(graph_with_edges(m), "del_edge", edges, edits=True),
        ),
        Case("Node.to_string", "500 standalone labeled nodes", prepare_node_text),
        Case("Edge.to_string", "500 standalone edges with ports", prepare_edge_text),
        Case("Graph.to_string", "500-edge graph", lambda m: graph_with_edges(m).to_string),
        Case(
            "Graph.to_string (compound)", "100 subgraph endpoints with ports",
            lambda m: m.graph_from_dot_data(compound_source)[0].to_string,
        ),
        Case(
            "Graph.to_string (simplify directed)", "12,000 edges, 3,000 unique directed arcs",
            lambda m: prepare_simplify(m, True),
        ),
        Case(
            "Graph.to_string (simplify undirected)", "12,000 edges, 3,000 unique undirected pairs",
            lambda m: prepare_simplify(m, False),
        ),
        Case("Dot.create(svg)", "60-edge graph, Graphviz subprocess", lambda m: prepare_render(m, "svg")),
        Case("Dot.create(png)", "60-edge graph, Graphviz subprocess", lambda m: prepare_render(m, "png")),
        Case("Dot.write(raw)", "500-edge graph, write a DOT file", lambda m: prepare_write(m, "raw")),
        Case("Dot.write(svg)", "60-edge graph, write an SVG file", lambda m: prepare_write(m, "svg")),
    ]


def comparable(value):
    if isinstance(value, Path):
        return value.read_bytes()
    if isinstance(value, (list, tuple)):
        return tuple(comparable(item) for item in value)
    if isinstance(value, (str, bytes, bool)) or value is None:
        return value
    return value.to_string()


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
    with TemporaryDirectory() as directory:
        for case in cases(Path(directory)):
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
