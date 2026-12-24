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

The benchmark covers the public operations for loading and building graphs,
editing and querying their contents, serializing DOT, and rendering files.
Format-specific helpers such as `create_svg()` and `write_svg()` dispatch to
the measured `create()` and `write()` methods.

![Log-scale comparison of 27 public API workloads. DOT loading shows the largest speedup. The two simplify workloads each show a roughly elevenfold speedup over PyDOT.](docs/speedup.svg)

| Public API | Workload | PyDOT 4.0.1 (ms) | pydot-rs (ms) | Speedup vs. PyDOT |
| --- | --- | ---: | ---: | ---: |
| `graph_from_dot_data` | 500 labeled edges | 473.043 | 0.600 | 788.35× |
| `graph_from_dot_file` | 500 labeled edges, UTF-8 file | 489.081 | 0.673 | 727.20× |
| `graph_from_edges` | 500 endpoint pairs | 0.759 | 0.314 | 2.42× |
| `graph_from_adjacency_matrix` | 80 × 80 directed matrix | 0.220 | 0.131 | 1.68× |
| `graph_from_incidence_matrix` | 79 × 80 directed matrix | 0.349 | 0.145 | 2.41× |
| `Graph.add_node` | 500 prebuilt nodes | 0.254 | 0.237 | 1.07× |
| `Graph.add_edge` | 500 prebuilt Edge objects | 0.369 | 0.316 | 1.17× |
| `Graph.add_subgraph` | 25 subgraphs, 100 edges total | 0.035 | 0.031 | 1.12× |
| `Graph.set_parent_graph` | 25 subgraphs, 100 edges total | 0.033 | 0.018 | 1.82× |
| `Graph.get_node` | 500 existing node names | 0.231 | 0.198 | 1.17× |
| `Graph.get_edge` | 500 existing endpoint pairs | 0.320 | 0.273 | 1.17× |
| `Graph.get_subgraph` | 25 existing subgraph names | 0.023 | 0.022 | 1.04× |
| `Graph.get_nodes` | List 500 nodes | 0.170 | 0.132 | 1.28× |
| `Graph.get_edges` | List 500 edges | 0.174 | 0.151 | 1.15× |
| `Graph.get_subgraphs` | List 25 subgraphs | 0.020 | 0.021 | 0.98× |
| `Graph.del_node` | Remove 500 node names | 0.118 | 0.117 | 1.01× |
| `Graph.del_edge` | Remove 500 endpoint pairs | 0.180 | 0.149 | 1.21× |
| `Node.to_string` | 500 standalone labeled nodes | 0.733 | 0.279 | 2.63× |
| `Edge.to_string` | 500 standalone edges with ports | 1.721 | 1.354 | 1.27× |
| `Graph.to_string` | 500-edge graph | 1.940 | 0.156 | 12.42× |
| `Graph.to_string (compound)` | 100 subgraph endpoints with ports | 1.889 | 0.295 | 6.41× |
| `Graph.to_string (simplify directed)` | 12,000 edges, 3,000 unique directed arcs | 30.981 | 3.003 | 10.32× |
| `Graph.to_string (simplify undirected)` | 12,000 edges, 3,000 unique undirected pairs | 33.433 | 3.113 | 10.74× |
| `Dot.create(svg)` | 60-edge graph, Graphviz subprocess | 17.631 | 16.650 | 1.06× |
| `Dot.create(png)` | 60-edge graph, Graphviz subprocess | 48.288 | 48.007 | 1.01× |
| `Dot.write(raw)` | 500-edge graph, write a DOT file | 1.929 | 0.215 | 8.98× |
| `Dot.write(svg)` | 60-edge graph, write an SVG file | 15.693 | 15.836 | 0.99× |

Times are medians of 21 paired runs after two warm-ups. The script alternates
which library goes first. Input generation and graph setup are outside the
timer. File-reading, preprocessing and output I/O are timed when they are part
of the measured API call. For each operation, the script checks the return
values, serialized graph state, or output files for equality before timing.
The [earlier 25-operation benchmark](https://github.com/erannir1/pydot-rs/blob/efa00f57cc63af4669d99113a3fee05161e7bd74/benchmarks/data/operations.json)
records the timings before the single-item graph operations were optimized.
All eight operations that trailed PyDOT in that run improved. For example,
inserting 500 prebuilt nodes went from 0.574 ms to 0.239 ms, and formatting
500 standalone nodes went from 1.265 ms to 0.310 ms. The smallest differences
against PyDOT in the current run are within typical timing variation.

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
- **Editing and lookup.** Rust inserts node, edge, and subgraph records.
  The public methods invoke the overridable parent and sequence methods
  directly. Single-key lookups read the existing buckets, and deleting a
  whole bucket uses one dictionary operation. Edge lookup checks the parent
  graph only when it needs to try the reverse direction. Indexed deletion
  uses the Rust implementation.
- **Serializing.** Rust writes ordinary node records, edge ports, and
  nested subgraphs directly, including subgraphs used as edge endpoints.
  The native formatter preserves quoted names, compass points, indentation,
  and the root graph's edge direction. Standalone nodes with standard
  formatting use the same native formatter. Custom values and formatting
  hooks are handled by the compatibility methods. In a separate 101-run comparison
  per pydot-rs version, serializing `Linux_kernel_diagram.gv` with
  `indent=2` took **0.092 ms**, down from **0.382 ms**. The DOT matched byte
  for byte.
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

### Duplicate edges with simplify enabled

Rust filters ordinary string-endpoint edges in serialization order. Directed
graphs keep opposite arcs distinct. Undirected graphs match either endpoint
order and keep the orientation and attributes of the first serialized edge.
Records with custom equality, mixed endpoint types, or custom formatters use
the compatibility path.

![DOT serialization time before and after native deduplication. Directed graphs fell from 25.22 to 2.86 milliseconds, and undirected graphs from 27.39 to 3.02 milliseconds.](docs/simplify-speedup.svg)

| Workload | PyDOT 4.0.1 (ms) | Previous pydot-rs (ms) | Native deduplication (ms) | Speedup vs. previous pydot-rs |
| --- | ---: | ---: | ---: | ---: |
| Directed, 12,000 edges | 31.132 | 25.223 | 2.863 | 8.81× |
| Undirected, 12,000 edges | 34.445 | 27.388 | 3.015 | 9.08× |

The [focused results](benchmarks/data/simplify.json) report medians of 25
paired runs per version after three warm-ups. The graph is built before
timing. Both workloads retain 3,000 edges and produce identical DOT to PyDOT.
The undirected input includes repeated pairs in reverse order.

### SVG rendering on five real DOT files

**Every measured DOT string and SVG file matched across the libraries.**
SVG rendering medians were close. On `badvoro.dot`, the middle half of the
paired differences ranged from pydot-rs being **29 ms faster to 38 ms
slower**. On the four smaller files, resolving the Graphviz executable saved
about **1.3–1.9 ms** per render, using the median of the paired differences.

| Input | Edges | PyDOT 4.0.1 (ms) | pydot-rs without launcher optimization (ms) | pydot-rs (ms) | PyDOT time ÷ pydot-rs time |
| --- | ---: | ---: | ---: | ---: | ---: |
| `badvoro.dot` | 1,616 | 616.47 | 605.85 | 606.19 | 1.02× |
| `sched1.dot` | 27 | 14.86 | 16.61 | 14.72 | 1.01× |
| `cargo-dependencies.dot` | 91 | 19.21 | 20.47 | 18.22 | 1.05× |
| `profile.gv` | 85 | 18.54 | 19.19 | 17.76 | 1.04× |
| `Linux_kernel_diagram.gv` | 68 | 25.41 | 26.32 | 24.26 | 1.05× |

Times are medians of 21 matched rounds after three warm-ups. Each round
rotates the starting implementation. The timer covers `create_svg()`,
including DOT serialization, temporary file I/O, and Graphviz. Both libraries
load and parse the input before timing. The diagnostic column disables
executable resolution in the current pydot-rs renderer to isolate its effect.

#### DOT serialization on the same inputs

| Input | PyDOT 4.0.1 (ms) | pydot-rs (ms) | Speedup |
| --- | ---: | ---: | ---: |
| `badvoro.dot` | 5.904 | 0.352 | 16.80× |
| `sched1.dot` | 0.193 | 0.024 | 7.95× |
| `cargo-dependencies.dot` | 0.429 | 0.033 | 13.05× |
| `profile.gv` | 0.736 | 0.064 | 11.52× |
| `Linux_kernel_diagram.gv` | 1.080 | 0.121 | 8.92× |

These medians time `Graph.to_string()` on the already parsed graphs over
21 paired rounds after three warm-ups. The
[recorded results](benchmarks/data/render-svg.json) include the quartiles,
paired SVG differences, and SHA-256 digests of the inputs and SVG outputs.

Run [the serialization and rendering benchmark](benchmarks/render_svg.py)
with the same inputs as the five-file parsing benchmark below. The environment
is the same as in the operation benchmark above.

```bash
python benchmarks/render_svg.py --output /tmp/pydot-rs-render-svg.json \
  badvoro.dot sched1.dot benchmarks/data/cargo-dependencies.dot \
  profile.gv Linux_kernel_diagram.gv
```

### Multiple formats in one Graphviz process

```python
outputs = graph.create_many(["svg", "plain"], encoding="utf-8")
svg_bytes = outputs["svg"]
coordinates = outputs["plain"].decode("utf-8")
```

`create_many()` serializes DOT and stages shape files once, runs the Rust
Graphviz launcher once, and returns an ordered dictionary of format names to
bytes. Duplicate names share an entry. The optional `prog` argument selects
the Graphviz executable and its layout options. The method manages format
selection and output paths.

![Before-and-after SVG and Plain rendering on five files. A single Graphviz launch cuts the total time by roughly half on every file.](docs/render-many-speedup.svg)

| Input | Two `create()` calls (ms) | One `create_many()` call (ms) | Speedup |
| --- | ---: | ---: | ---: |
| `badvoro.dot` | 1,247.71 | 614.10 | 2.03× |
| `sched1.dot` | 28.86 | 15.04 | 1.92× |
| `cargo-dependencies.dot` | 35.38 | 18.60 | 1.90× |
| `profile.gv` | 35.13 | 18.02 | 1.95× |
| `Linux_kernel_diagram.gv` | 45.42 | 22.52 | 2.02× |

The [recorded results](benchmarks/data/render-many.json) use medians of 15
paired runs after three warm-ups. Parsing happens before timing. Each timed
call includes serialization, the Graphviz process or processes, and reading
the rendered bytes. For every run, both pydot-rs paths produced SVG and Plain
bytes identical to PyDOT's separate renders. The report records the hashes of
the inputs and both outputs.

```bash
python benchmarks/render_many.py --output /tmp/pydot-rs-render-many.json \
  badvoro.dot sched1.dot benchmarks/data/cargo-dependencies.dot \
  profile.gv Linux_kernel_diagram.gv
python benchmarks/plot.py --render-many /tmp/pydot-rs-render-many.json docs/render-many-speedup.svg
```

## Tests and coverage

The run combined **48 project tests** and **252 upstream PyDOT 4.0.1 tests**,
including Graphviz rendering and the shape-file test. Measurements use Linux
x86-64 and CPython 3.12.16.

| Layer | Line or statement coverage | Other coverage |
| --- | ---: | --- |
| Rust extension | 95.5% (1177/1232) | 80.4% (1423/1771) instrumented regions |
| Python compatibility layer | 91.6% (635/693) | 83.8% (166/198) branches |

The native coverage report comes from an LLVM-instrumented wheel loaded by the
Python test processes. Coverage.py measures the Python layer. The Linux run
covers the Linux rendering path. The Windows-specific path needs Windows tests.

The port and subgraph formatter added compatibility paths for custom
indentation, unusual record types, nested graph options, reparented subgraphs,
and the serialization depth limit. The suite also covers duplicate and
reinserted nodes, precedence for direct edge hits, indexed removal, reparenting,
and standalone node formatting hooks. Simplification tests cover edge order,
attributes, self-loops, effective graph direction, and compatibility fallback.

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
matrix factories, implements key graph edits, formats nodes, edges and
subgraphs, and launches Graphviz. Python supplies the public classes, their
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
