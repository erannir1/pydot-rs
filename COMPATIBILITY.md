# Compatibility with PyDOT

The reference is PyDOT 4.0.1. The port supplies its Python classes and DOT
operations. Python callers import `pydot_rust`, and rendering uses the system
Graphviz executable. The optional `legacy-parser` extra exposes supported
pyparsing-shaped helper results.

## Upstream issue audit

This is the set of 29 [open PyDOT issues](https://github.com/pydot/pydot/issues?q=is%3Aissue+is%3Aopen)
reviewed on 2026-12-24. “Regression” means the behavior has an automated test
here. Graphviz issues are tracked separately because available formats and
HTML-like label support depend on the installed executable.

| Upstream issue | Status | Behavior in pydot-rs and how to verify it |
| --- | --- | --- |
| [#601](https://github.com/pydot/pydot/issues/601) | Fixed with regression | Graph names and names set with `Node.set_name()` containing colons are quoted as atomic IDs. Edge endpoints still support ports. |
| [#599](https://github.com/pydot/pydot/issues/599) | Fixed with regression | Out-of-range indexes for `del_node` and `del_edge` return `False` and leave existing records in place. Valid negative indexes and delete-all without an index remain supported. |
| [#578](https://github.com/pydot/pydot/issues/578) | Regression for valid references | Edge serialization preserves valid `id:port:compass` references and quotes each component independently. Graphviz resolves the meaning of a single suffix such as `:ne` using the node's ports. |
| [#501](https://github.com/pydot/pydot/issues/501) | Graphviz-dependent | `create(format="jpe")` uses the JPEG encoder provided by Graphviz. For the reported platform, reproduce with the same Graphviz binary and try `dot -Tjpe` directly. |
| [#493](https://github.com/pydot/pydot/issues/493) | API proposal | `get_nodes()` exposes stored declarations, including repeated declarations. Graphviz materializes implicit nodes and merges declarations by ID. |
| [#489](https://github.com/pydot/pydot/issues/489) | Fixed with regression | Quoted IDs followed by ports keep the quoted ID as the node name and store the port separately, including when the ID itself contains a colon. |
| [#444](https://github.com/pydot/pydot/issues/444) | API proposal | Keep the PyDOT `get_*` and `set_*_defaults` methods for compatibility. They represent ordered DOT defaults. |
| [#436](https://github.com/pydot/pydot/issues/436) | Fixed with regression | The parser accepts signed decimal numerals in ID positions and in attribute values, including `-.5`. |
| [#413](https://github.com/pydot/pydot/issues/413) | Regression | The layout round-trip test serializes through `dot -Tdot`, then reloads the result and verifies the expanded edges and layout attributes. |
| [#401](https://github.com/pydot/pydot/issues/401) | Regression | Concurrent native parses use separate state. The test loads different DOT files through a thread pool and verifies each graph's name and edges. |
| [#400](https://github.com/pydot/pydot/issues/400) | Fixed with regression | Explicit `None` for a node name or an edge endpoint raises `TypeError`, including through a two-item edge argument. |
| [#389](https://github.com/pydot/pydot/issues/389) | Fixed with regression | `Subgraph` and `Cluster` objects used as endpoints serialize as inline DOT subgraphs with the containing graph's direction. This intentionally changes two upstream assertions about bare endpoint names. |
| [#366](https://github.com/pydot/pydot/issues/366) | Documented input | Use a named node and a well-formed value such as `<<B>Report</B>>`. The reported example omits the node name and uses malformed markup. [Usage guide](docs/usage.md) |
| [#352](https://github.com/pydot/pydot/issues/352) | API proposal | Graphviz's attribute set varies with the renderer and graph type. The open-ended attribute mapping and standard convenience methods remain available. |
| [#273](https://github.com/pydot/pydot/issues/273) | Graphviz-dependent | DIA requires an installed Graphviz build with that output plugin. Unsupported formats surface the renderer error. |
| [#252](https://github.com/pydot/pydot/issues/252) | Fixed with regression | Graphviz stderr on successful renders is available at DEBUG on the `pydot.core` logger. Returned image bytes are unchanged. |
| [#250](https://github.com/pydot/pydot/issues/250) | API proposal | Keep convenience getters and setters, plus `get()` and `set()` for arbitrary attributes. Python properties would change this interface. |
| [#224](https://github.com/pydot/pydot/issues/224) | Documented ambiguity | Callers generating DOT references, including NetworkX integrations, can quote an ID such as `"thing:sample"` to preserve a literal colon. The unquoted spelling can denote a port. |
| [#215](https://github.com/pydot/pydot/issues/215) | Graphviz-dependent | The parser handles DOT's HTML-like string delimiters. Graphviz validates its supported tags and label semantics when rendering. |
| [#183](https://github.com/pydot/pydot/issues/183) | Regression | The test loads and counts 100,001 node declarations using the Rust parser. |
| [#179](https://github.com/pydot/pydot/issues/179) | Graphviz semantics with regression | `get_shape()` returns the explicit attribute. To see effective defaults, render using `create(format="json")`; the test checks shapes across ordered defaults. |
| [#171](https://github.com/pydot/pydot/issues/171) | Fixed with regression | Semicolon-separated attributes parse in nested graphs. The full DOT example from the upstream report was also checked. |
| [#170](https://github.com/pydot/pydot/issues/170) | Duplicate with regression | The issue points to NetworkX's double-quoted value report. Regression coverage round-trips an escaped quoted label and an ordinary quoted tooltip. |
| [#151](https://github.com/pydot/pydot/issues/151) | Existing API documented | Use `node.get("custom")` or `edge.set("custom", value)`. Arbitrary attribute names can collide with public methods and therefore do not generate convenience methods. |
| [#140](https://github.com/pydot/pydot/issues/140) | Fixed with regression | Suppressing disconnected nodes preserves the graph, edge, and node defaults. |
| [#130](https://github.com/pydot/pydot/issues/130) | Documented | The [usage guide](docs/usage.md) covers loading, editing, rendering, custom attributes, and parser options. |
| [#118](https://github.com/pydot/pydot/issues/118) | Documented ambiguity | `Node('"foo:bar"')` is a literal ID. `Node("foo:bar")` keeps PyDOT's interpretation of an unquoted port separator. See #224 and #601. |
| [#83](https://github.com/pydot/pydot/issues/83) | Regression | `a [name=b]` keeps `a` as the node name and exposes `b` as the `name` DOT attribute. |
| [#72](https://github.com/pydot/pydot/issues/72) | Compatibility decision | Preserve the stored spelling and separate declarations for PyDOT-compatible lookups. For Graphviz's merged graph, render to canonical DOT or JSON. |

Run the regressions with `python -m unittest discover -s tests -v`. The full
PyDOT 4.0.1 suite and the two deliberate differences are handled by
[`tests/run_upstream.py`](tests/run_upstream.py). See [CONTRIBUTING.md](CONTRIBUTING.md)
for setup.
