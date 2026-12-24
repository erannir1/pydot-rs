import unittest
from unittest.mock import patch

import pydot
import pydot_rust


class ParserTest(unittest.TestCase):
    def test_native_graphs_serialize_like_pydot(self):
        cases = [
            'digraph app { login -> home; home [label="Home"]; login; }',
            'graph g { label="Example"; a -- b [color=blue]; a [shape=box]; }',
            'digraph "My graph" { "first page" -> "last page" [label="go now"]; }',
            'digraph g { a [label=old, label=new]; a -> b; a -> b [color=red]; }',
            'graph g { a -- b; b -- a; b; b [label="there"]; }',
            'digraph g {}',
        ]
        for source in cases:
            with self.subTest(source=source):
                expected = pydot.graph_from_dot_data(source)[0].to_string()
                with patch.object(pydot, "graph_from_dot_data", side_effect=AssertionError("fallback")):
                    [graph] = pydot_rust.graph_from_dot_data(source)
                self.assertIsInstance(graph, pydot.Dot)
                self.assertEqual(graph.to_string(), expected)

    def test_unsupported_inputs_use_the_reference_parser(self):
        cases = [
            'strict digraph g { a -> b; }',
            'digraph g { a -> b -> c; }',
            'digraph g { subgraph cluster_x { a; } }',
            'digraph g { a:out -> b:in; }',
            'digraph g { node [shape=box]; a; }',
            'digraph first { a; } digraph second { b; }',
            'digraph g { a -> b; // comment\n }',
            'digraph g { a [label="first" + "second"]; }',
            'digraph g { a ->',
        ]
        for source in cases:
            with self.subTest(source=source):
                with patch.object(pydot, "graph_from_dot_data") as fallback:
                    self.assertIs(pydot_rust.graph_from_dot_data(source), fallback.return_value)
                    fallback.assert_called_once_with(source)


if __name__ == "__main__":
    unittest.main()
