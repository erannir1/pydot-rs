"""Experimental DOT parsing for callers that use pydot graph objects."""

import pydot

from . import _native

__all__ = ["graph_from_dot_data"]


def graph_from_dot_data(source: str):
    """Return pydot graphs, using its reference parser outside the native subset."""
    if type(source) is not str:
        return pydot.graph_from_dot_data(source)

    parsed = _native.parse(source)
    if parsed is None:
        return pydot.graph_from_dot_data(source)

    name, kind, attributes, elements = parsed
    graph = pydot.Dot(name, graph_type=kind, strict=False)
    graph.set_parent_graph(graph)
    for key, value in attributes:
        graph.set(key, value)
    for start, end, element_attributes in elements:
        kwargs = dict(element_attributes)
        if end is None:
            graph.add_node(pydot.Node(start, **kwargs))
        else:
            graph.add_edge(pydot.Edge(start, end, **kwargs))
    return [graph]
