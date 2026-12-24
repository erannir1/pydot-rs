# pydot-rs

Part of the Rust Migration series. This is an experimental native DOT parser for Python callers that use
pydot. It uses the graphviz-rust parser and returns real pydot objects.

## Try it locally

With Python 3.9 or later, a stable Rust toolchain, and a C linker installed:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install .
python -m unittest discover -s tests -v
python benchmarks/compare.py
```

```python
from pydot_rust import graph_from_dot_data

[graph] = graph_from_dot_data("digraph app { login -> home }")
print(graph.get_edges()[0].get_destination())
```

The prototype targets pydot 4.0.1. The native path handles a single named, flat
graph with plain identifiers, simple quoted strings, nodes, pairwise edges and
graph attributes. Inputs outside this subset, including subgraphs, multiple
graphs, default attributes, chained edges and ports, use the reference parser.
This project is independent of pydot and Graphviz.

## First measurements

On CPython 3.12 with pydot 4.0.1, a generated graph with 5,000 edges took
5.099 seconds with pydot and 0.046 seconds with the release build of the
extension. These are medians of three runs and include building the pydot
objects. The benchmark checks that both paths produce identical DOT output.
They are measurements for that input and machine.

Of the 194 DOT fixtures in the pydot 4.0.1 source distribution, 19 qualified
for the native path. All 19 serialized identically to the reference parser.
The others used the Python parser. Broadening that native coverage is the
next compatibility milestone.

## Five DOT inputs

These measurements use the release build, Python 3.12.16 and pydot 4.0.1 on
Linux x86-64. Each entry is the median of five runs per parser after a warm-up.
The measurement includes building the pydot graph objects. File reading and
the output equality check run outside the timing. All five inputs produced
identical serialized DOT.

| Input | Bytes | Edges | pydot (ms) | pydot-rs (ms) | Speedup | Route |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| badvoro.dot | 33,949 | 1,616 | 912.983 | 14.842 | 61.51x | Rust |
| sched1.dot | 2,724 | 27 | 41.325 | 0.414 | 99.88x | Rust |
| cargo-dependencies.dot | 5,155 | 91 | 97.987 | 0.914 | 107.27x | Rust |
| profile.gv | 6,293 | 85 | 142.489 | 149.503 | 0.95x | Python fallback |
| Linux_kernel_diagram.gv | 12,528 | 68 | 518.180 | 525.696 | 0.99x | Python fallback |

The inputs were selected to exercise both execution paths. This set does not
estimate how often the native parser will be used on the general DOT corpus.

| Input | Provenance |
| --- | --- |
| `badvoro.dot` | `test/graphs/badvoro.dot` from the [pydot 4.0.1 source distribution](https://pypi.org/project/pydot/4.0.1/#files) |
| `sched1.dot` | [Scheduling graph from the layout repository](https://raw.githubusercontent.com/nadavrot/layout/dcaaca5e9168efeafe1aee2493dd1b62e8439919/inputs/sched1.dot) |
| `cargo-dependencies.dot` | [Generated from this repository's Cargo.lock](benchmarks/data/cargo-dependencies.dot), including all locked package versions and dependency edges |
| `profile.gv` | [Graphviz's gprof program profile](https://graphviz.org/Gallery/directed/profile.gv.txt) |
| `Linux_kernel_diagram.gv` | [Graphviz's Linux kernel diagram](https://graphviz.org/Gallery/directed/Linux_kernel_diagram.gv.txt) |

Run the comparison with a release install and the downloaded DOT files.

```bash
python benchmarks/compare.py --repeat 5 badvoro.dot sched1.dot \
  benchmarks/data/cargo-dependencies.dot profile.gv Linux_kernel_diagram.gv
```
