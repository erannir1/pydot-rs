# Working with DOT graphs

## Read and edit

```python
import pydot_rust as pydot

graphs = pydot.graph_from_dot_file("input.dot", strict_input=True)
if graphs is None:
    raise ValueError("Expected a complete DOT document")
graph = graphs[0]

graph.set_node_defaults(shape="box")
graph.add_node(pydot.Node("report", color="blue", team="analytics"))
graph.add_edge(pydot.Edge("home", "report", label="Open report"))
graph.write_raw("updated.dot")
```

The file or string may contain several graphs. Loading and saving raw DOT
require only the Python package. Install Graphviz to call `create_svg()`,
`write_png()`, and other rendering methods. Available formats depend on the
Graphviz executable and plugins installed on your system.

Use `get("team")` and `set("team", "research")` for custom DOT attributes.
Use built-in convenience methods such as `set_shape("box")` for standard
attributes. Default attributes are emitted as DOT statements. Graphviz applies
them in statement order. A node's `get_shape()` reads its explicit attribute.

## DOT names and labels

DOT uses an unquoted colon to separate an edge endpoint's ID from a port.
Use quoted DOT syntax for a literal colon in an ID supplied to a constructor:

```python
graph.add_node(pydot.Node('"app:home"'))
graph.add_edge(pydot.Edge('"app:home":out:e', "report"))
```

Give a node an explicit name when using an HTML-like label, and provide a
well-formed Graphviz HTML-like value such as `<<B>Report</B>>`.

## When parsing fails

The default loading API follows PyDOT's permissive behavior. Pass
`strict_input=True` to require a complete document and `max_bytes` to limit the
input size. For other precautions with untrusted DOT, see [Security](../SECURITY.md).

## Rendering diagnostics and defaults

When debugging Graphviz, enable DEBUG logging on `pydot.core` and pass
`prog=["dot", "-v"]`. The log includes Graphviz's stderr; `create_svg()`
continues to return image bytes. For example:

```python
import logging

logging.basicConfig(level=logging.WARNING)
logging.getLogger("pydot.core").setLevel(logging.DEBUG)
svg = graph.create_svg(prog=["dot", "-v"])
```

If you need the effective shape after defaults and layout, use
`json.loads(graph.create(format="json"))`. Graphviz applies the defaults and
includes the shapes in the returned objects.
