# Changelog

## 0.2.0

- Rust-backed DOT parsing, editing, and serialization for the PyDOT 4.0.1 API.
- Out-of-range node and edge deletion indexes preserve graph contents.
- DOT accepts semicolon-separated attributes and signed numeric IDs. Graph or
  node names with literal colons are serialized separately from edge ports.
- Subgraph and cluster objects used as edge endpoints are serialized inline.
  Explicit `None` is rejected as a node name or edge endpoint.
- Disconnected-node filtering retains graph, node, and edge defaults.
  Successful Graphviz diagnostics are available through debug logging.
- Added compatibility regressions, CI, release wheels, and contributor guides.

See [COMPATIBILITY.md](COMPATIBILITY.md) for test coverage and API differences.
