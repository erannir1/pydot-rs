"""Regression tests for the optional input-safety controls."""

from pathlib import Path
import tempfile
import unittest

import pydot_rust as dot


class InputSafetyTest(unittest.TestCase):
    def test_complete_document_accepts_multiple_graphs_and_trailing_comments(self):
        source = "digraph a { x -> y }\ngraph b { q -- r }\n// Finished\n"
        result = dot.graph_from_dot_data(source, strict_input=True)
        self.assertEqual([graph.get_name() for graph in result], ["a", "b"])

    def test_strict_mode_requires_the_entire_input(self):
        first_graph = "digraph a { x -> y }"
        for remainder in (" graph b { z", " unexpected", " /* unfinished"):
            with self.subTest(remainder=remainder):
                source = first_graph + remainder
                self.assertEqual(len(dot.graph_from_dot_data(source)), 1)
                self.assertIsNone(dot.graph_from_dot_data(source, strict_input=True))

    def test_text_budget_counts_utf8_bytes(self):
        source = 'digraph a { "café" }'
        size = len(source.encode("utf-8"))
        self.assertEqual(len(dot.graph_from_dot_data(source, max_bytes=size)), 1)
        with self.assertRaisesRegex(ValueError, "exceeds max_bytes"):
            dot.graph_from_dot_data(source, max_bytes=size - 1)

    def test_file_budget_checks_raw_and_decoded_size(self):
        source = 'digraph a { "café" }\r\n'
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "graph.dot"
            data = source.encode("latin-1")
            path.write_bytes(data)
            self.assertEqual(
                len(dot.graph_from_dot_file(path, encoding="latin-1", max_bytes=len(data))),
                1,
            )
            with self.assertRaisesRegex(ValueError, "file exceeds max_bytes"):
                dot.graph_from_dot_file(path, encoding="latin-1", max_bytes=len(data) - 1)

            data = source.rstrip().encode("latin-1")
            path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "input exceeds max_bytes"):
                dot.graph_from_dot_file(path, encoding="latin-1", max_bytes=len(data))

    def test_rejects_invalid_budget_before_loading_the_file(self):
        for limit in (-1, 1.5):
            with self.subTest(limit=limit):
                with self.assertRaisesRegex(ValueError, "non-negative integer"):
                    dot.graph_from_dot_file("unused.dot", max_bytes=limit)
                with self.assertRaisesRegex(ValueError, "non-negative integer"):
                    dot.graph_from_dot_data("graph a { x }", max_bytes=limit)

    def test_strict_mode_applies_to_file_inputs(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "graph.dot"
            path.write_text("graph a { x } graph unfinished {", encoding="utf-8")
            self.assertIsNone(dot.graph_from_dot_file(path, strict_input=True, encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
