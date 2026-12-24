# pydot-rs

Read, edit, and serialize Graphviz DOT graphs from Python with a Rust-backed
implementation of the PyDOT 4.0.1 API. Graphviz renders SVG, PNG, and other
image formats.

[![CI](https://github.com/erannir1/pydot-rs/actions/workflows/ci.yml/badge.svg)](https://github.com/erannir1/pydot-rs/actions/workflows/ci.yml)
[Releases](https://github.com/erannir1/pydot-rs/releases) ·
[Compatibility](COMPATIBILITY.md) · [Benchmarks](docs/benchmarks.md)

## Install

Use Python 3.9 or later. Once the package is available on PyPI, install a wheel
with:

```bash
python -m pip install --only-binary=:all: pydot-rust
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

On the recorded Linux benchmark, parsing a synthetic graph with 500 labeled
edges took **0.624 ms**, versus **496.604 ms** with PyDOT 4.0.1
(**795.55×** on that input). The timing includes the creation of the Python
graph objects. SVG rendering on five real graphs was **1.01–1.05×** as fast
because Graphviz performs the layout. The [full benchmarks](docs/benchmarks.md)
include slower operations, the source inputs, and the commands to reproduce
the results.

## Project links

- [Compatibility with PyDOT and upstream issues](COMPATIBILITY.md)
- [Contributing and running tests](CONTRIBUTING.md)
- [Report a bug](https://github.com/erannir1/pydot-rs/issues/new/choose)
- [Security and untrusted input](SECURITY.md)
- [Changelog](CHANGELOG.md) and [MIT license and PyDOT attribution](LICENSE)
