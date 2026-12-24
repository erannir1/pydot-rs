"""Public API regression tests for graph editing and rendering."""

from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import pydot_rust as dot


class GraphOperationsTest(unittest.TestCase):
    def test_indexed_node_and_edge_removal(self):
        graph = dot.Dot()
        graph.add_node(dot.Node("a", label="first"))
        graph.add_node(dot.Node("a", label="second"))
        graph.add_edge(dot.Edge("a", "b", color="red"))
        graph.add_edge(dot.Edge("a", "b", color="blue"))

        self.assertTrue(graph.del_node("a", index=0))
        self.assertEqual([n.get_label() for n in graph.get_node("a")], ["second"])
        self.assertTrue(graph.del_edge(("a", "b"), index=0))
        self.assertEqual([e.get_color() for e in graph.get_edge("a", "b")], ["blue"])
        self.assertTrue(graph.del_edge("a", "b"))
        self.assertFalse(graph.del_edge("a", "b"))
        self.assertFalse(graph.del_node("missing"))

    def test_reverse_lookup_for_undirected_edges(self):
        graph = dot.Dot(graph_type="graph")
        graph.add_edge(dot.Edge("west", "east"))
        [edge] = graph.get_edge(("east", "west"))
        self.assertEqual(edge.get_source(), "west")

    def test_build_from_named_and_numeric_endpoints(self):
        graph = dot.graph_from_edges([("first", 2), (2, "last")], node_prefix="n", directed=True)
        self.assertEqual(
            [(edge.get_source(), edge.get_destination()) for edge in graph.get_edges()],
            [("nfirst", "n2"), ("n2", "nlast")],
        )

    def test_undirected_adjacency_keeps_one_half_of_a_symmetric_matrix(self):
        graph = dot.graph_from_adjacency_matrix([[0, 1], [1, 0]], directed=False)
        self.assertEqual(graph.to_string(), "graph G {\n1 -- 2;\n}\n")

    def test_batch_edges_preserve_duplicate_records_and_sequence(self):
        graph = dot.graph_from_edges(
            iter([("a", "b"), ("b", "c"), ("a", "b")]), directed=True
        )
        first, duplicate = graph.get_edge("a", "b")
        self.assertIs(first.get_parent_graph(), graph)
        self.assertEqual([first.get_sequence(), duplicate.get_sequence()], [1, 3])
        duplicate.set_label("second")
        graph.add_edge(dot.Edge("c", "d"))
        self.assertEqual(
            graph.to_string(),
            "digraph G {\na -> b;\nb -> c;\na -> b [label=second];\nc -> d;\n}\n",
        )
        self.assertEqual(graph.get_edge("c", "d")[0].get_sequence(), 4)

    def test_adjacency_accepts_python_truthiness(self):
        class Enabled:
            def __bool__(self):
                return True

        graph = dot.graph_from_adjacency_matrix(((0, Enabled()), ([], 0)), directed=True)
        self.assertEqual(graph.to_string(), "digraph G {\n1 -> 2;\n}\n")

    def test_add_edge_preserves_subclass_callbacks(self):
        class Graph(dot.Dot):
            def get_next_sequence_number(self):
                return 42

        class Edge(dot.Edge):
            def get_source(self):
                return "alias"

            def set_parent_graph(self, parent_graph):
                self.called_with = parent_graph
                super().set_parent_graph(parent_graph)

        graph = Graph()
        edge = Edge("a", "b")
        graph.add_edge(edge)
        self.assertEqual(edge.get_sequence(), 42)
        self.assertIs(edge.called_with, graph)
        self.assertEqual(graph.get_edge("alias", "b")[0].get_sequence(), 42)

    def test_direct_serialization_matches_individual_edges(self):
        graph = dot.Dot()
        edges = [
            dot.Edge("graph", "two words", label="", custom=None, comment="x\ny"),
            dot.Edge('"quoted"', "edge", label="A label"),
            dot.Edge("node:port", "other", weight=2),
            dot.Edge("c", "d"),
        ]
        for edge in edges:
            graph.add_edge(edge)
        edges[-1].set_parent_graph(dot.Dot(graph_type="graph"))
        self.assertEqual(
            graph.to_string(indent=2, indent_level=1),
            "  digraph G {\n" + "".join(edge.to_string(2, 2) + "\n" for edge in edges) + "  }\n",
        )

    def test_direct_serialization_matches_individual_nodes(self):
        graph = dot.Dot()
        nodes = [
            dot.Node("node"),
            dot.Node("GRAPH", color="orange"),
            dot.Node("two words", label="", empty=None),
            dot.Node("custom", width=2.5),
        ]
        for node in nodes:
            graph.add_node(node)
        self.assertEqual(
            graph.to_string(indent=2),
            "digraph G {\n" + "".join(node.to_string(2, 1) + "\n" for node in nodes) + "}\n",
        )

    def test_native_ports_and_nested_subgraph_endpoints(self):
        [graph] = dot.graph_from_dot_data(
            'strict digraph G { source:out:n -> { subgraph inner { a:p -> b:q; }; c; }'
            ' -> "a:b":in; subgraph group { d:r -> e:s; } }'
        )
        first, _ = graph.get_edges()
        first_line = (
            "  source:out:n -> {\n    subgraph inner {\n      a:p -> b:q;\n    }\n    c;\n  };"
        )
        expected = (
            "strict digraph G {\n" + first_line + "\n"
            '  {\n    subgraph inner {\n      a:p -> b:q;\n    }\n    c;\n  } -> "a:b":in;\n'
            "  subgraph group {\n    d:r -> e:s;\n  }\n}\n"
        )
        with patch.object(dot.Subgraph, "to_string", side_effect=AssertionError):
            self.assertEqual(first.to_string(indent=2), first_line)
            with patch.object(dot.Edge, "parse_node_ref", side_effect=AssertionError):
                self.assertEqual(graph.to_string(indent=2), expected)

    def test_undirected_subgraph_endpoint_and_quoted_port(self):
        [graph] = dot.graph_from_dot_data(
            'graph G { "left:node":"port name" -- { subgraph inner { a:p -- b:q; }; c; } }'
        )
        self.assertEqual(
            graph.to_string(indent=2),
            'graph G {\n  "left:node":"port name" -- {\n    subgraph inner {\n'
            "      a:p -- b:q;\n    }\n    c;\n  };\n}\n",
        )

    def test_quoted_port_reference_can_preserve_a_lone_surrogate(self):
        reference = '"\ud800":port'
        self.assertEqual(dot.Edge().parse_node_ref(reference), reference)

    def test_subgraph_with_custom_values_uses_compatibility_formatter(self):
        graph = dot.Dot()
        group = dot.Subgraph("group")
        group.add_edge(dot.Edge("start:p", "end:q", weight=2))
        graph.add_subgraph(group)
        self.assertEqual(
            graph.to_string(indent=2),
            "digraph G {\n  subgraph group {\n    start:p -> end:q [weight=2];\n  }\n}\n",
        )

    def test_file_round_trip(self):
        graph = dot.Dot("app")
        graph.add_edge(dot.Edge("login", "home"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "graph.dot"
            self.assertTrue(graph.write(path, format="raw", encoding="utf-8"))
            [restored] = dot.graph_from_dot_file(path, encoding="utf-8", strict_input=True)
        self.assertEqual(restored.to_string(), graph.to_string())

    @unittest.skipUnless(shutil.which("dot"), "Graphviz is required")
    def test_render_to_bytes_and_file(self):
        graph = dot.Dot()
        graph.add_edge(dot.Edge("login", "home"))
        self.assertIn(b"<svg", graph.create_svg())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "graph.svg"
            self.assertTrue(graph.write(path, format="svg"))
            self.assertIn(b"<svg", path.read_bytes())

    @unittest.skipUnless(sys.platform == "linux", "Linux executable search")
    def test_default_renderer_preserves_path_order_and_launch_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp, "first")
            second = Path(tmp, "second")
            for directory, marker in ((first, "first"), (second, "second")):
                directory.mkdir()
                program = directory / "dot"
                program.write_text(
                    f"#!/bin/sh\nprintf '{marker} %s' \"$1\"\n", encoding="utf-8"
                )
                program.chmod(0o700)
            with patch.dict(os.environ, PATH=os.pathsep.join(map(str, (first, second)))):
                self.assertEqual(dot.Dot().create_svg(), b"first -Tsvg")
                (first / "dot").chmod(0o600)
                self.assertEqual(dot.Dot().create_svg(), b"second -Tsvg")


    @unittest.skipUnless(shutil.which("dot"), "Graphviz is required")
    def test_render_reports_rejected_output_format(self):
        graph = dot.Dot()
        output = StringIO()
        with redirect_stdout(output), self.assertRaisesRegex(AssertionError, "returned code"):
            graph.create(format="pydot-rs-invalid-format")


if __name__ == "__main__":
    unittest.main()
