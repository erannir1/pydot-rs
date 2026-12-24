"""Public API regression tests for graph editing and rendering."""

from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import shutil
import tempfile
import unittest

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


    @unittest.skipUnless(shutil.which("dot"), "Graphviz is required")
    def test_render_reports_rejected_output_format(self):
        graph = dot.Dot()
        output = StringIO()
        with redirect_stdout(output), self.assertRaisesRegex(AssertionError, "returned code"):
            graph.create(format="pydot-rs-invalid-format")


if __name__ == "__main__":
    unittest.main()
