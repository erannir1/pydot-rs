# pydot-rs

Read, edit, and serialize Graphviz DOT graphs from Python with a Rust-backed
implementation of the PyDOT 4.0.1 API. Graphviz renders SVG, PNG, and other
image formats.

[![CI](https://github.com/erannir1/pydot-rs/actions/workflows/ci.yml/badge.svg)](https://github.com/erannir1/pydot-rs/actions/workflows/ci.yml)
[Releases](https://github.com/erannir1/pydot-rs/releases) ·
[Compatibility](COMPATIBILITY.md) · [Benchmarks](docs/benchmarks.md)

## Install

Use Python 3.9 or later. The package is published as `pydot-rust` on
[PyPI](https://pypi.org/project/pydot-rust/).

```bash
python -m pip install pydot-rust
```

Wheels are also available from published [GitHub releases](https://github.com/erannir1/pydot-rs/releases).
To build the checkout, run `python -m pip install .` with stable Rust and a C
linker installed. Install [Graphviz](https://graphviz.org/download/) and put
`dot` on your PATH if you need rendered output.

## Quick start

```python
import pydot_rust as pydot

[graph] = pydot.graph_from_dot_data("digraph app { login -> home }")
graph.add_edge(pydot.Edge("home", "logout"))
graph.write_raw("app.dot")
graph.write_svg("app.svg")  # Requires Graphviz
```

Existing PyDOT code can start by changing the import to
`import pydot_rust as pydot`. See [the usage guide](docs/usage.md) for reading a
file, styling graphs, and handling parser errors.

## Performance

In the recorded Linux benchmark, parsing a synthetic DOT graph with 500 labeled
edges took **0.600 ms** with pydot-rs 0.2.0 and **473.043 ms** with PyDOT 4.0.1,
a **788.35×** speedup on that input. The timing includes creating the Python
graph objects. Serializing the 500-edge graph to DOT was **12.42×** as fast.
SVG rendering on five real graphs was **1.01–1.05×** as fast, with Graphviz
performing the layout. The [full benchmarks](docs/benchmarks.md) include the
per-operation timings, source inputs, and commands to reproduce the results.

## Project links

- [Compatibility with PyDOT and upstream issues](COMPATIBILITY.md)
- [Contributing and running tests](CONTRIBUTING.md)
- [Report a bug](https://github.com/erannir1/pydot-rs/issues/new/choose)
- [Security and untrusted input](SECURITY.md)
- [Changelog](CHANGELOG.md) and [MIT license and PyDOT attribution](LICENSE)
