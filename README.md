# pydot-rs

A Rust-backed implementation of the **PyDOT 4.0.1 API** for reading, editing,
and rendering Graphviz DOT. The normal install is independent of PyDOT and
pyparsing. Part of the Rust Migration series.

## Quick start

Install from the checkout with Python 3.9 or newer, stable Rust, and a C
linker. Install Graphviz separately if you need SVG, PNG, or other rendered
formats.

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

## Performance by operation

**Five of the six measured operations are faster than PyDOT 4.0.1.** Parsing
500 labeled edges took **1.63 ms** and serializing a 500-edge graph took
**0.17 ms**. SVG rendering took **18.57 ms** with pydot-rs and **16.88 ms**
with PyDOT.

![Log-scale speedup chart. DOT parsing is 303.04 times as fast, serialization 11.00, building from edges 2.49, building from an adjacency matrix 1.73, and adding edges 1.12. SVG rendering is 0.91 times as fast.](docs/speedup.svg)

| Public API | Workload | PyDOT 4.0.1 (ms) | Previous pydot-rs (ms) | Current pydot-rs (ms) | Speedup vs. PyDOT |
| --- | --- | ---: | ---: | ---: | ---: |
| `graph_from_dot_data` | 500 labeled edges | 495.458 | 2.275 | 1.635 | 303.04× |
| `graph_from_edges` | 500 endpoint pairs | 0.741 | 1.432 | 0.297 | 2.49× |
| `Graph.add_edge` | 500 prebuilt Edge objects | 0.346 | 0.817 | 0.309 | 1.12× |
| `graph_from_adjacency_matrix` | 80 × 80 directed matrix | 0.215 | 0.327 | 0.124 | 1.73× |
| `Graph.to_string` | 500-edge graph | 1.894 | 2.097 | 0.172 | 11.00× |
| `Dot.create(svg)` | 60-edge graph, Graphviz subprocess | 16.884 | 20.818 | 18.565 | 0.91× |

New times are medians of 21 paired runs after two warm-ups. The script alternates
which library goes first. Input generation and graph setup are outside the
timed operation. Parsing includes construction of Python objects, and SVG
includes DOT serialization, temporary file I/O, and Graphviz. Every pair
produced identical DOT or SVG before timing. The previous pydot-rs column uses
[the earlier nine-run measurement](https://github.com/erannir1/pydot-rs/blob/bfada9e76e350e181a5294eee57d975f4fda99e2/benchmarks/data/operations.json)
on the same environment and workloads.

### Where the time went

- **Building graphs.** In the earlier profile, constructing and inserting
  Python `Edge` objects took about 90% of profiled `graph_from_edges` time
  and 75% for the adjacency case. The factories now populate the same edge
  records in one native call. Edge lookups still expose mutable Python
  `Edge` objects backed by those records.
- **Adding a single edge.** The old insertion called into Rust and back
  through Python for the sequence number and parent. The Rust call now
  inserts the record, and Python invokes the existing overridable methods
  directly.
- **Serializing.** Per-edge formatting accounted for about 88% of the
  profiled time. Rust now writes common edge records directly. Ports,
  subgraph endpoints, and non-string attribute values still use the general
  formatter.
- **Rendering SVG.** Launching and waiting for Graphviz accounted for
  about 93% of the profiled pydot-rs render time. In a separate 31-pair
  timing with the same DOT file and arguments, the subprocess calls alone
  took 14.63 ms through PyDOT and 15.34 ms through pydot-rs. That timing
  includes both launching the child and Graphviz's work.

**Environment** Linux x86_64, AMD EPYC 9V74 80-Core Processor, CPython 3.12.16, Graphviz 2.42.4.
The [recorded measurements](benchmarks/data/operations.json) and
[benchmark script](benchmarks/operations.py) are in the repository.

```bash
python -m pip install '.[benchmark]'
python benchmarks/operations.py --repeat 21 --output /tmp/pydot-rs-operations.json
python -m pip install matplotlib
python benchmarks/plot.py /tmp/pydot-rs-operations.json docs/speedup.svg
```

## Tests and coverage

The run combined **21 project tests** and **252 upstream PyDOT 4.0.1 tests**,
including Graphviz rendering and the shape-file test. Measurements use Linux
x86-64 and CPython 3.12.16.

| Layer | Line or statement coverage | Other coverage |
| --- | ---: | --- |
| Rust extension | 94.8% (820/865) | 77.4% (975/1260) instrumented regions |
| Python compatibility layer | 91.7% (606/661) | 83.7% (154/184) branches |

The native coverage report comes from an LLVM-instrumented wheel loaded by the
Python test processes. Coverage.py measures the Python layer. The Linux run
covers the Linux rendering path. The Windows-specific path needs Windows tests.

To reproduce, use [the PyDOT 4.0.1 source archive](https://pypi.org/project/pydot/4.0.1/#files)
(SHA-256 `c2148f681c4a33e08bf0e26a9e5f8e4099a82e0e2a068098f32ce86577364ad5`).
The archive omits the shape images. Copy `test/from-past-to-future` from
[the upstream release commit](https://github.com/pydot/pydot/tree/b60b6687565423540839f5d440ba90d2f8271303/test/from-past-to-future)
into that extracted source tree to include the shape-file test.

```bash
python -m pip install '.[test]' maturin coverage
rustup component add llvm-tools-preview
python -m unittest discover -s tests -v
scripts/coverage.sh /path/to/pydot-4.0.1
```

## Handling DOT input

Use `strict_input=True` to reject incomplete or malformed trailing input and
`max_bytes` to put a ceiling on the amount of data to parse. Both options
apply to text and file loading. See [Security](SECURITY.md) for the limits of
these controls and the extra care needed to render graphs from outside the
application.

The OSV scan on December 24, 2026 found no matching advisories for the 14
locked Rust dependencies and the tested optional pyparsing version (3.3.4).
The dependency scan and test coverage measure different things.

## Compatibility and license

Rust handles DOT parsing, key graph operations, serialization, and launching
Graphviz from the high-level renderer. Python supplies the API and its object
model. The optional `legacy-parser` extra exposes pyparsing-shaped results for
supported older helper calls.

<details>
<summary>Five real DOT files from the earlier benchmark</summary>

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

</details>

This work incorporates parts of the MIT-licensed PyDOT compatibility API.
See [LICENSE](LICENSE) for attribution.
