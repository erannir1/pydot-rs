# Security

Parsing DOT returns an editable graph. Rendering hands that graph to the
system Graphviz executable.

## Parse DOT from other people

Choose a size limit for your application and require a complete document.

```python
from pydot_rust import graph_from_dot_data

graphs = graph_from_dot_data(
    dot_text,
    strict_input=True,
    max_bytes=1_048_576,
)
if graphs is None:
    raise ValueError("Expected a complete DOT document")
```

`max_bytes` raises `ValueError` when the UTF-8 size exceeds the limit.
`graph_from_dot_file` also limits the bytes read from the file. Input limits
and strict parsing are optional to preserve compatibility with existing
PyDOT callers.

Use a resource-limited worker for unfamiliar DOT, especially before calling
`Dot.create` or writing a rendered format. Configure Graphviz and the allowed
output formats in the application. Keep executable paths, rendering arguments,
and shape-file paths under application control. Treat the rendered SVG as
untrusted content if it will be displayed in a web page. Graphviz supports
image file paths and links from DOT attributes.

- [Graphviz image paths](https://graphviz.org/docs/attrs/imagepath/)
- [Graphviz URL attributes](https://graphviz.org/docs/attrs/URL/)

## Reporting a vulnerability

Use private vulnerability reporting on GitHub when available. In a public
issue, ask for a private reporting channel and leave out sensitive input,
credentials, and vulnerability details.
