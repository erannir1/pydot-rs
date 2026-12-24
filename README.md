# Rust Migration

The first project is an experimental native DOT parser for Python callers that use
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
