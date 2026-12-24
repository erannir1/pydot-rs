"""Translate native DOT parse results into PyDOT-compatible objects."""

import logging

from . import _native
from .classes import FrozenDict
from .core import Dot, Edge, Node, Subgraph

logging.getLogger("pydot.dot_parser").debug("pydot dot_parser module initializing")


def _load_subgraph(plan, parent):
    name, keyword, statements = plan
    graph = Subgraph(name)
    graph.obj_dict["show_keyword"] = keyword
    graph.set_parent_graph(parent)
    _populate(graph, statements)
    return graph


def _populate(graph, statements):
    parent = graph.get_parent_graph()
    for statement in statements:
        kind, *values = statement
        if kind == "attr":
            graph.set(*values)
        elif kind == "node":
            name, attrs = values
            node = Node(name)
            node.get_attributes().update(attrs)
            graph.add_node(node)
        elif kind == "subgraph":
            graph.add_subgraph(_load_subgraph(values[0], parent))
        else:
            endpoints, attrs = values
            points = [
                point if isinstance(point, str) else FrozenDict(_load_subgraph(point, parent).obj_dict)
                for point in endpoints
            ]
            for start, end in zip(points, points[1:]):
                edge = Edge(start, end)
                edge.get_attributes().update(attrs)
                graph.add_edge(edge)


def parse_dot_data(source, *, strict_input=False, max_bytes=None):
    """Read DOT text using the thread-safe Rust parser."""
    plans = _native.parse(source, strict_input=strict_input, max_bytes=max_bytes)
    if plans is None:
        return None

    graphs = []
    for name, directed, strict, statements in plans:
        graph = Dot(name, graph_type="digraph" if directed else "graph", strict=strict)
        _populate(graph, statements)
        graphs.append(graph)
    return graphs


def __getattr__(name):
    """Load the optional legacy result types only for callers that request them."""
    if name in {"HTML", "GraphParser", "P_AttrList", "DefaultStatement", "graphparser"}:
        from . import _legacy_parser

        return getattr(_legacy_parser, name)
    raise AttributeError(name)
