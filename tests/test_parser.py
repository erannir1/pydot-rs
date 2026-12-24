import sys
import unittest
from unittest.mock import patch

import pydot_rust as dot


class ParserTest(unittest.TestCase):
    def test_read_and_edit_without_the_reference_package(self):
        with patch.dict(sys.modules, {"pydot": None}):
            [graph] = dot.graph_from_dot_data('digraph app { login -> home; home [label="Home"]; }')
            self.assertIsInstance(graph, dot.Dot)
            graph.get_node("home")[0].set_label("Welcome")
            graph.add_edge(dot.Edge("home", "logout"))
            self.assertEqual(
                graph.to_string(),
                'digraph app {\nlogin -> home;\nhome [label=Welcome];\nhome -> logout;\n}\n',
            )

    def test_load_multiple_graphs_with_defaults_and_endpoint_groups(self):
        src = """
            strict digraph app {
                node [shape=box];
                subgraph group { a -> b [weight=-2.5] }
                start -> { a; b; } -> end;
            }
            graph other { x:p:n -- y; }
        """
        first, second = dot.graph_from_dot_data(src)
        self.assertTrue(first.get_strict())
        self.assertEqual(first.get_node_defaults(), [{"shape": "box"}])
        self.assertEqual(first.get_subgraph("group")[0].get_edges()[0].get("weight"), "-2.5")
        self.assertEqual(len(first.get_edges()), 2)
        self.assertEqual(second.get_edges()[0].get_source(), "x:p:n")

    def test_attributes_are_data_not_constructor_arguments(self):
        [graph] = dot.graph_from_dot_data("digraph g { a [name=caption]; a -> b [src=label] }")
        self.assertEqual(graph.get_node("a")[0].get("name"), "caption")
        self.assertEqual(graph.get_edges()[0].get("src"), "label")

    def test_incomplete_graph_returns_none(self):
        self.assertIsNone(dot.graph_from_dot_data("digraph g { a -> b"))


if __name__ == "__main__":
    unittest.main()
