"""Regression cases for behavior reported in the PyDOT issue tracker."""

from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

import pydot_rust as dot


class UpstreamIssuesTest(TestCase):
    def test_large_graph_loads(self):
        # pydot/pydot#183
        count = 100_001
        nodes = ";".join(f"n{i}" for i in range(count))
        [graph] = dot.graph_from_dot_data(f"digraph G {{ {nodes} }}", strict_input=True)
        self.assertEqual(len(graph.get_nodes()), count)

    def test_parallel_file_loads_keep_graphs_isolated(self):
        # pydot/pydot#401
        with TemporaryDirectory() as folder:
            paths = [Path(folder) / f"g{i}.dot" for i in range(24)]
            for path in paths:
                path.write_text(f"digraph {path.stem} {{ {path.stem} -> result }}")
            with ThreadPoolExecutor(max_workers=8) as workers:
                results = list(workers.map(dot.graph_from_dot_file, paths))
        for path, (graph,) in zip(paths, results):
            self.assertEqual(graph.get_name(), path.stem)
            self.assertEqual(graph.get_edges()[0].get_source(), path.stem)

    def test_semicolons_in_attribute_lists_and_nested_subgraphs(self):
        # pydot/pydot#171
        source = '''
            digraph qnet {
                subgraph cluster {
                    toolbox [target="_top"; tooltip="toolbox", href="../toolbox.html"];
                    graph [style=filled; fillcolor="#EEEEEE"];
                    toolbox -> library [weight=0; minlen=1];
                }
            }
        '''
        [graph] = dot.graph_from_dot_data(source, strict_input=True)
        [group] = graph.get_subgraphs()
        self.assertEqual(group.get_node("toolbox")[0].get("tooltip"), '"toolbox"')
        self.assertEqual(group.get_edges()[0].get_minlen(), "1")

    def test_decimal_ids_are_accepted_in_name_positions(self):
        # pydot/pydot#436
        [graph] = dot.graph_from_dot_data(
            "digraph -.5 { -1.5 -> 2.5 [weight=-.5]; 2.5 [label=1.]; }",
            strict_input=True,
        )
        self.assertEqual(graph.get_name(), "-.5")
        [edge] = graph.get_edges()
        self.assertEqual((edge.get_source(), edge.get_destination()), ("-1.5", "2.5"))
        self.assertEqual(edge.get_weight(), "-.5")
        self.assertIsNone(dot.graph_from_dot_data("digraph { -x; }", strict_input=True))

    def test_attribute_named_name_is_data(self):
        # pydot/pydot#83
        [graph] = dot.graph_from_dot_data("graph G { a [name=b] }", strict_input=True)
        [node] = graph.get_nodes()
        self.assertEqual(node.get_name(), "a")
        self.assertEqual(node.get("name"), "b")

    def test_double_quoted_attribute_values_round_trip(self):
        source = r'digraph { a [label="\"quoted\"", tooltip="two words"]; }'
        [graph] = dot.graph_from_dot_data(source, strict_input=True)
        [reparsed] = dot.graph_from_dot_data(graph.to_string(), strict_input=True)
        self.assertEqual(reparsed.get_node("a")[0].get_label(), r'"\"quoted\""')
        self.assertEqual(reparsed.get_node("a")[0].get("tooltip"), '"two words"')

    @skipUnless(shutil.which("dot"), "Graphviz is required")
    def test_layout_dot_round_trip(self):
        # pydot/pydot#413
        [graph] = dot.graph_from_dot_data("graph G { a -- b; b -- { c; d; } }")
        laid_out = graph.create(format="dot").decode()
        [parsed] = dot.graph_from_dot_data(laid_out, strict_input=True)
        self.assertEqual(len(parsed.get_edges()), 3)
        self.assertTrue(parsed.get_node("b")[0].get_pos())

    @skipUnless(shutil.which("dot"), "Graphviz is required")
    def test_graphviz_resolves_node_defaults_in_statement_order(self):
        # pydot/pydot#179
        [graph] = dot.graph_from_dot_data(
            "digraph { node [shape=doublecircle]; 3; node [shape=circle]; 1; 1 -> 3; }",
            strict_input=True,
        )
        layout = json.loads(graph.create(format="json"))
        shapes = {node["name"]: node["shape"] for node in layout["objects"]}
        self.assertEqual(shapes, {"3": "doublecircle", "1": "circle"})
