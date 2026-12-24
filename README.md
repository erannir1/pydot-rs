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

**Parsing and serialization show the largest gains.** Parsing 500 labeled
edges took **0.62 ms** and writing a 500-edge graph as DOT took **0.15 ms**.
The two libraries rendered a 60-edge graph as SVG in about **16 ms** each.

![Log-scale speedup chart. DOT parsing is 804.34 times as fast, serialization 12.72, building from edges 2.55, building from an adjacency matrix 1.66, and adding edges 1.12. SVG rendering is 1.01 times as fast.](docs/speedup.svg)

| Public API | Workload | PyDOT 4.0.1 (ms) | Previous pydot-rs (ms) | Current pydot-rs (ms) | Speedup vs. PyDOT |
| --- | --- | ---: | ---: | ---: | ---: |
| `graph_from_dot_data` | 500 labeled edges | 501.175 | 1.651 | 0.623 | 804.34× |
| `graph_from_edges` | 500 endpoint pairs | 0.765 | 0.299 | 0.299 | 2.55× |
| `Graph.add_edge` | 500 prebuilt Edge objects | 0.353 | 0.317 | 0.316 | 1.12× |
| `graph_from_adjacency_matrix` | 80 × 80 directed matrix | 0.217 | 0.130 | 0.131 | 1.66× |
| `Graph.to_string` | 500-edge graph | 1.910 | 0.169 | 0.150 | 12.72× |
| `Dot.create(svg)` | 60-edge graph, Graphviz subprocess | 16.118 | 15.788 | 15.978 | 1.01× |

New times are medians of 21 paired runs after two warm-ups. The script alternates
which library goes first. Input generation and graph setup are outside the
timed operation. Parsing includes construction of Python objects, and SVG
includes DOT serialization, temporary file I/O, and Graphviz. Every pair
produced identical DOT or SVG before timing. The previous pydot-rs column uses
[the previous 31-run measurement](https://github.com/erannir1/pydot-rs/blob/0d98353fc863000cf368f2a66d625d1e1b29b3d7/benchmarks/data/operations.json)
on the same environment and workloads.

### Where the time went

- **Parsing DOT.** The native lexer and parser replace the general-purpose
  pyparsing grammar. The earlier profile identified the Python loop that
  built graph objects as the largest remaining cost on the 500-edge input.
  The native parser now fills the graph records directly from its syntax
  tree. Public `Dot`, `Node`, and `Edge` objects expose the same mutable
  dictionaries. The total parsing time fell from 1.65 ms to 0.62 ms.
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
  profiled time on the edge-only graph. Rust writes ordinary node and edge
  records directly. Edge ports, subgraph endpoints, and non-string attribute
  values still use the general formatter. In a separate comparison of the
  two pydot-rs versions, serializing `profile.gv` fell from 0.232 ms to
  0.053 ms, using the median of 101 runs per version.
- **Rendering SVG.** Launching and waiting for Graphviz accounted for
  about 93% of the earlier profiled pydot-rs render time. On Linux with
  glibc, launching `dot` by name with a filtered `PATH` and a child
  directory took Rust's `fork` path. Resolving the executable before launching
  lets Rust use `posix_spawn` on the measured host. The renderer keeps
  the child directory and filtered environment, and delegates ambiguous
  `PATH` lookups or failed launches to the system search. In a separate
  81-round comparison in one Python process, the 60-edge SVG median went
  from 20.15 ms with the old launcher to 14.41 ms with the new one. PyDOT
  took 14.76 ms in that run. Graphviz still accounts for most of the elapsed
  time.

**Environment** Linux x86_64, AMD EPYC 9V74 80-Core Processor, CPython 3.12.16,
Rust 1.100.1, glibc 2.41, Graphviz 2.42.4.
The [recorded measurements](benchmarks/data/operations.json) and
[benchmark script](benchmarks/operations.py) are in the repository.

```bash
python -m pip install '.[benchmark]'
python benchmarks/operations.py --repeat 21 --output /tmp/pydot-rs-operations.json
python -m pip install matplotlib
python benchmarks/plot.py /tmp/pydot-rs-operations.json docs/speedup.svg
```

### SVG rendering on five real DOT files

**All five files produced byte-identical SVG in every run.** Resolving the
Graphviz executable saved about **0.9–1.5 ms** per render in the four smaller
cases, using the median of the paired differences. For the 1,616-edge graph,
which took about **600 ms** to render, the pydot-rs median was 1.6% slower
than PyDOT. The middle half of the paired differences on that file ranged
from pydot-rs being **18 ms faster to 25 ms slower**.

| Input | Edges | PyDOT 4.0.1 (ms) | pydot-rs without launcher optimization (ms) | pydot-rs (ms) | PyDOT time ÷ pydot-rs time |
| --- | ---: | ---: | ---: | ---: | ---: |
| `badvoro.dot` | 1,616 | 596.41 | 590.77 | 606.22 | 0.98× |
| `sched1.dot` | 27 | 14.66 | 15.20 | 14.31 | 1.02× |
| `cargo-dependencies.dot` | 91 | 17.83 | 18.45 | 17.66 | 1.01× |
| `profile.gv` | 85 | 18.17 | 18.43 | 17.16 | 1.06× |
| `Linux_kernel_diagram.gv` | 68 | 23.86 | 23.95 | 22.91 | 1.04× |

Times are medians of 21 matched rounds after three warm-ups. Each round
rotates the starting implementation. The timer covers `create_svg()`,
including DOT serialization, temporary file I/O, and Graphviz. Both libraries
load and parse the input before timing. The diagnostic column disables
executable resolution in the current pydot-rs renderer to isolate its effect.
The [recorded results](benchmarks/data/render-svg.json) include the quartiles,
paired differences, and SHA-256 digests of every input and output.

Run [the SVG benchmark](benchmarks/render_svg.py) with the same inputs as the
five-file parsing benchmark below. The environment is the same as in the
operation benchmark above.

```bash
python benchmarks/render_svg.py --output /tmp/pydot-rs-render-svg.json \
  badvoro.dot sched1.dot benchmarks/data/cargo-dependencies.dot \
  profile.gv Linux_kernel_diagram.gv
```

## Tests and coverage

The run combined **24 project tests** and **252 upstream PyDOT 4.0.1 tests**,
including Graphviz rendering and the shape-file test. Measurements use Linux
x86-64 and CPython 3.12.16.

| Layer | Line or statement coverage | Other coverage |
| --- | ---: | --- |
| Rust extension | 94.3% (962/1020) | 77.7% (1160/1492) instrumented regions |
| Python compatibility layer | 91.1% (570/626) | 81.2% (138/170) branches |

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

Rust tokenizes and parses DOT, builds the graph records, runs the edge and
matrix factories, implements key graph edits, formats common node and edge
records, and launches Graphviz. Python supplies the public classes, their
mutable `obj_dict` state, formatting hooks, and compatibility helpers.
Graphviz computes the layout and writes the rendered formats. The optional
`legacy-parser` extra exposes pyparsing-shaped results for supported older
helper calls.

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
