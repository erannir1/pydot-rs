# pydot-rs

Part of the Rust Migration series. An independent implementation of the
PyDOT 4.0.1 API with a Rust-backed DOT parser and graph engine.

Rust handles parsing, graph edits and lookups, matrix conversion, DOT
serialization, and running Graphviz for the high-level rendering API.
The Python compatibility layer exposes graph classes, attribute accessors,
subclassing, and pickle support. There is no dependency on the reference
PyDOT package or its parser during normal use. The `legacy-parser` extra
provides pyparsing-shaped result objects for the tested older parser helpers.

Graphviz is needed for rendered formats such as SVG or PNG. Creating,
reading, editing and writing raw DOT works without Graphviz.

## Install

From this repository, with Python 3.9 or later, stable Rust and a C linker.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install .
```

```python
import pydot_rust as pydot

[graph] = pydot.graph_from_dot_data("digraph app { login -> home }")
graph.add_edge(pydot.Edge("home", "logout"))
graph.write_raw("app.dot")
graph.write_svg("app.svg")
```

## Verification

The compatibility target is [PyDOT 4.0.1](https://pypi.org/project/pydot/4.0.1/).
The reference suite ran on CPython 3.12 and Linux x86-64 with Graphviz
2.42.4. All 252 upstream tests passed, including the shape-file renderer
case. A standalone wheel installed and passed the project tests and a
DOT-to-SVG round trip with neither `pydot` nor `pyparsing` in the environment.

To reproduce the upstream comparison, use an extracted 4.0.1 source release
and its Graphviz fixtures. The source archive has SHA-256
`c2148f681c4a33e08bf0e26a9e5f8e4099a82e0e2a068098f32ce86577364ad5`.
For the shape-file case, add `test/from-past-to-future` from
[the upstream release commit](https://github.com/pydot/pydot/tree/b60b6687565423540839f5d440ba90d2f8271303/test/from-past-to-future)
to the extracted test directory. The source archive omits those images.

```bash
python -m pip install '.[test,benchmark]'
python -m unittest discover -s tests -v
python tests/run_upstream.py /path/to/pydot-4.0.1
```

## Five DOT inputs

All five inputs produced identical serialized DOT. The table shows the median
of five runs after warm-up, including construction of Python graph objects.
File reads, rendering and serialization are outside the timed region.
Reference measurements use PyDOT 4.0.1.

| Input | Edges | PyDOT (ms) | pydot-rs (ms) | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `badvoro.dot` | 1,616 | 910.087 | 6.531 | 139.34x |
| `sched1.dot` | 27 | 41.813 | 0.304 | 137.72x |
| `cargo-dependencies.dot` | 91 | 93.900 | 0.785 | 119.59x |
| `profile.gv` | 85 | 141.778 | 0.823 | 172.21x |
| `Linux_kernel_diagram.gv` | 68 | 586.749 | 1.466 | 400.18x |

| Input | Provenance |
| --- | --- |
| `badvoro.dot` | `test/graphs/badvoro.dot` from the [PyDOT 4.0.1 source release](https://pypi.org/project/pydot/4.0.1/#files) |
| `sched1.dot` | [Scheduling graph from the layout repository](https://raw.githubusercontent.com/nadavrot/layout/dcaaca5e9168efeafe1aee2493dd1b62e8439919/inputs/sched1.dot) |
| `cargo-dependencies.dot` | [Project dependency snapshot from v0.1.0](benchmarks/data/cargo-dependencies.dot), kept to compare the same input across versions |
| `profile.gv` | [Graphviz's gprof program profile](https://graphviz.org/Gallery/directed/profile.gv.txt) |
| `Linux_kernel_diagram.gv` | [Graphviz's Linux kernel diagram](https://graphviz.org/Gallery/directed/Linux_kernel_diagram.gv.txt) |

```bash
python benchmarks/compare.py --repeat 5 badvoro.dot sched1.dot \
  benchmarks/data/cargo-dependencies.dot profile.gv Linux_kernel_diagram.gv
```

This work incorporates parts of the MIT-licensed PyDOT compatibility API.
See [LICENSE](LICENSE) for attribution.
