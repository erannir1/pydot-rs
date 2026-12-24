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
from pydot_rust import _native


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

    def test_direct_edge_lookup_takes_priority_over_reverse_lookup(self):
        class Graph(dot.Dot):
            def get_top_graph_type(self):
                raise AssertionError("A direct hit does not need the parent graph")

        graph = Graph(graph_type="graph")
        graph.add_edge(dot.Edge("west", "east", label="forward"))
        graph.add_edge(dot.Edge("east", "west", label="reverse"))
        self.assertEqual(graph.get_edge("west", "east")[0].get_label(), "forward")
        self.assertEqual(graph.get_edge(("east", "west"))[0].get_label(), "reverse")
        self.assertTrue(graph.del_edge("east", "west", index=0))
        self.assertEqual(graph.get_edge("east", "west"), [])

    def test_duplicate_node_parent_and_empty_bucket_reinsertion(self):
        graph = dot.Dot()
        other = dot.Dot()
        occupied = dot.Node("a")
        existing = dot.Node("a", label="keep parent")
        graph.add_node(occupied)
        other.add_node(existing)
        graph.add_node(existing)
        self.assertIs(graph.get_node("a")[1].get_parent_graph(), other)

        graph.del_node("a", index=0)
        graph.del_node("a", index=0)
        empty_bucket = graph.obj_dict["nodes"]["a"]
        graph.add_node(existing)
        self.assertEqual(empty_bucket, [])
        self.assertIs(graph.get_node("a")[0].get_parent_graph(), graph)
        self.assertEqual(existing.get_sequence(), 3)

    def test_add_subgraph_preserves_callbacks_and_tuple_backed_children(self):
        calls = []

        class Group(dot.Subgraph):
            def set_sequence(self, sequence):
                calls.append("sequence")
                super().set_sequence(sequence)

            def set_parent_graph(self, parent):
                calls.append("parent")
                super().set_parent_graph(parent)

        graph = dot.Dot()
        group = Group("group")
        edge = dot.Edge("a", "b")
        group.add_edge(edge)
        group.obj_dict["edges"][("a", "b")] = (edge.obj_dict,)
        calls.clear()
        graph.add_subgraph(group)
        self.assertEqual(calls, ["sequence", "parent"])
        self.assertIs(graph.get_subgraph("group")[0].get_edges()[0].get_parent_graph(), graph)

    def test_delete_edge_accepts_node_objects_and_positional_index(self):
        graph = dot.Dot()
        origin, destination = dot.Node("a"), dot.Node("b")
        graph.add_edge(dot.Edge(origin, destination, label="first"))
        graph.add_edge(dot.Edge(origin, destination, label="second"))
        self.assertTrue(graph.del_edge((origin, destination), -1))
        self.assertEqual([edge.get_label() for edge in graph.get_edges()], ["first"])
        self.assertFalse(graph.del_edge(origin, destination, index=10))
        self.assertEqual([edge.get_label() for edge in graph.get_edges()], ["first"])
        self.assertTrue(graph.del_edge(origin, destination))
        self.assertFalse(graph.del_edge(origin, destination))

    def test_out_of_range_child_indexes_preserve_records(self):
        graph = dot.Dot()
        graph.add_node(dot.Node("item"))
        graph.add_edge(dot.Edge("item", "report"))
        for index in (-2, 1, 10**100):
            with self.subTest(index=index):
                self.assertFalse(graph.del_node("item", index=index))
                self.assertFalse(graph.del_edge("item", "report", index=index))
                self.assertEqual(len(graph.get_node("item")), 1)
                self.assertEqual(len(graph.get_edge("item", "report")), 1)

    def test_atomic_names_and_quoted_port_references(self):
        graph = dot.Dot("app:main")
        node = dot.Node("before", color="red")
        node.set_name("after:port")
        graph.add_node(node)
        with_port = dot.Node('"target:1":out:n')
        self.assertEqual(with_port.get_name(), '"target:1"')
        self.assertEqual(with_port.get_port(), ":out:n")
        graph.add_edge(dot.Edge('"after:port":"out:1":e', "target"))
        self.assertIn('digraph "app:main" {', graph.to_string())
        self.assertIn('"after:port" [color=red];', graph.to_string())
        self.assertIn('"after:port":"out:1":e -> target;', graph.to_string())
        self.assertEqual(node.to_string(indent=2), '  "after:port" [color=red];')
        [parsed] = dot.graph_from_dot_data(graph.to_string(), strict_input=True)
        self.assertEqual(parsed.get_nodes()[0].get_name(), '"after:port"')

    def test_suppress_disconnected_preserves_default_statements(self):
        graph = dot.Dot(suppress_disconnected=True)
        graph.set_node_defaults(color="green")
        graph.set_edge_defaults(style="bold")
        graph.set_graph_defaults(rankdir="LR")
        graph.add_node(dot.Node("unused"))
        graph.add_edge(dot.Edge("a", "b"))
        rendered = graph.to_string()
        self.assertIn("node [color=green];", rendered)
        self.assertIn("edge [style=bold];", rendered)
        self.assertIn("graph [rankdir=LR];", rendered)
        self.assertNotIn("unused", rendered)

    def test_subgraph_objects_as_inline_endpoints(self):
        for graph_type, operator in (("digraph", "->"), ("graph", "--")):
            for group in (dot.Subgraph("group"), dot.Cluster("target")):
                with self.subTest(graph_type=graph_type, kind=type(group)):
                    graph = dot.Dot(graph_type=graph_type)
                    group.add_edge(dot.Edge("a", "b"))
                    edge = dot.Edge("source", group)
                    graph.add_edge(edge)
                    group.add_node(dot.Node("after_snapshot"))
                    rendered = graph.to_string()
                    self.assertIn(f"source {operator} subgraph {group.get_name()}", rendered)
                    self.assertIn(f"a {operator} b;", rendered)
                    self.assertNotIn("after_snapshot", rendered)
                    [parsed] = dot.graph_from_dot_data(rendered, strict_input=True)
                    self.assertEqual(len(parsed.get_edges()), 1)

    def test_none_is_not_a_node_or_edge_endpoint(self):
        with self.assertRaises(TypeError):
            dot.Node(None)
        for args in ((None, "b"), ("a", None), (("a", None),)):
            with self.subTest(args=args), self.assertRaises(TypeError):
                dot.Edge(*args)

    def test_graphviz_diagnostics_are_available_in_logs(self):
        with patch.object(_native, "render", return_value=(b"svg", b"verbose message", 0)):
            with self.assertLogs("pydot.core", level="DEBUG") as log:
                image = dot.Dot().create_svg(prog=["dot", "-v"])
        self.assertEqual(image, b"svg")
        self.assertIn("verbose message", log.output[-1])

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

    def test_standalone_nodes_keep_indentation_and_formatting_hooks(self):
        node = dot.Node("two words", label="plain")
        self.assertEqual(node.to_string(indent="..", indent_level=2), '...."two words" [label=plain];')
        self.assertEqual(dot.Node("node").to_string(), "")
        self.assertEqual(dot.Node("x", width=2.5).to_string(), "x [width=2.5];")
        with patch.object(dot.Node, "_format_attr", return_value="label=custom"):
            self.assertEqual(node.to_string(), '"two words" [label=custom];')
        with patch.object(node, "get_indent", return_value=">>"):
            self.assertEqual(node.to_string(), '>>"two words" [label=plain];')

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

    def test_subgraph_endpoint_keeps_custom_and_numeric_indentation(self):
        class Indent:
            def __str__(self):
                return ".."

        [graph] = dot.graph_from_dot_data("digraph G { a:p -> { b; } }")
        [edge] = graph.get_edges()
        with patch.object(
            dot.Subgraph, "to_string", autospec=True, side_effect=dot.Subgraph.to_string
        ) as format_subgraph:
            self.assertEqual(edge.to_string(indent=Indent()), "..a:p -> {\n....b;\n..};")
            format_subgraph.assert_called_once()
        for indent in (1.5, True):
            with self.subTest(indent=indent):
                self.assertEqual(edge.to_string(indent=indent), " a:p -> {\n  b;\n };")

    def test_nested_reparenting_preserves_direction_and_subgraph_options(self):
        graph = dot.Dot(graph_type="graph")
        outer = dot.Subgraph("outer")
        inner = dot.Subgraph("inner", simplify=True, suppress_disconnected=True)
        inner.add_node(dot.Node("lonely"))
        inner.add_edge(dot.Edge("x", "y"))
        inner.add_edge(dot.Edge("y", "x"))
        outer.add_subgraph(inner)
        graph.add_subgraph(outer)

        self.assertIs(inner.get_edges()[0].get_parent_graph(), graph)
        self.assertEqual(
            graph.to_string(indent=2),
            "graph G {\n  subgraph outer {\n    subgraph inner {\n      x -- y;\n    }\n  }\n}\n",
        )

    def test_simplify_preserves_order_direction_and_first_edge_attributes(self):
        for kind, operator in (("digraph", "->"), ("graph", "--")):
            with self.subTest(kind=kind):
                graph = dot.Dot(graph_type=kind, simplify=True)
                later = dot.Edge("a:p", "b:q", label="later")
                first = dot.Edge("a:p", "b:q", label="first")
                graph.add_edge(later)
                graph.add_node(dot.Node("middle"))
                graph.add_edge(first)
                graph.add_edge(dot.Edge("b:q", "a:p", label="reverse"))
                graph.add_edge(dot.Edge("b", "b"))
                graph.add_edge(dot.Edge("b", "b", color="blue"))
                later.set_sequence(3)
                first.set_sequence(1)

                reverse = "b:q -> a:p [label=reverse];\n" if kind == "digraph" else ""
                self.assertEqual(
                    graph.to_string(),
                    f"{kind} G {{\na:p {operator} b:q [label=first];\nmiddle;\n"
                    f"{reverse}b {operator} b;\n}}\n",
                )
                self.assertEqual(len(graph.get_edges()), 5)

    def test_simplify_uses_shared_root_direction_inside_a_subgraph(self):
        graph = dot.Dot(graph_type="graph")
        group = dot.Subgraph("group", simplify=True)
        group.add_edge(dot.Edge("a:p", "b:q", label="first"))
        group.add_edge(dot.Edge("b:q", "a:p", label="reverse"))
        graph.add_subgraph(group)
        self.assertEqual(
            graph.to_string(indent=2),
            "graph G {\n  subgraph group {\n    a:p -- b:q [label=first];\n  }\n}\n",
        )

    def test_simplify_handles_mixed_records_without_partial_output(self):
        graph = dot.Dot(simplify=True)
        graph.add_edge(dot.Edge("a", "b"))
        graph.add_edge(dot.Edge(1, 2, weight=2))
        graph.add_edge(dot.Edge(1.0, 2.0, weight=3))
        graph.add_edge(dot.Edge(2, 1, weight=4))
        self.assertEqual(
            graph.to_string(),
            "digraph G {\na -> b;\n1 -> 2 [weight=2];\n2 -> 1 [weight=4];\n}\n",
        )

        mixed_attrs = dot.Dot(simplify=True)
        mixed_attrs.add_edge(dot.Edge("a", "b"))
        mixed_attrs.add_edge(dot.Edge("b", "c", weight=2))
        mixed_attrs.add_edge(dot.Edge("b", "c", weight=3))
        self.assertEqual(
            mixed_attrs.to_string(),
            "digraph G {\na -> b;\nb -> c [weight=2];\n}\n",
        )

    def test_simplify_respects_custom_edge_comparison(self):
        graph = dot.Dot(simplify=True)
        graph.add_edge(dot.Edge("a", "b", label="first"))
        graph.add_edge(dot.Edge("a", "b", label="second"))
        with patch.object(dot.Edge, "__eq__", return_value=False):
            self.assertEqual(
                graph.to_string(),
                "digraph G {\na -> b [label=first];\na -> b [label=second];\n}\n",
            )

    def test_plain_subgraph_preserves_attributes_and_truthy_show_keyword(self):
        graph = dot.Dot()
        group = dot.Subgraph("group", rank="same")
        group.set("label", "two words")
        group.add_edge(dot.Edge("a:p", "b:q"))
        graph.add_subgraph(group)
        expected = (
            'digraph G {\n  subgraph group {\n    rank=same;\n    label="two words";\n'
            "    a:p -> b:q;\n  }\n}\n"
        )
        self.assertEqual(graph.to_string(indent=2), expected)
        group.obj_dict["show_keyword"] = 1
        self.assertEqual(graph.to_string(indent=2), expected)

    def test_serialization_preserves_custom_graph_and_record_types(self):
        class Graph(dot.Dot):
            @staticmethod
            def get_indent(indent, indent_level):
                return ">" * indent_level

        class State(dict):
            pass

        class Kind(str):
            pass

        graph = Graph()
        graph.add_edge(dot.Edge(1, 2.5))
        self.assertEqual(graph.to_string(indent=2), "digraph G {\n  1 -> 2.5;\n}\n")
        self.assertEqual(
            graph.to_string(indent=2, indent_level=1), ">digraph G {\n    1 -> 2.5;\n>}\n"
        )
        plain = dot.Dot()
        plain.add_edge(dot.Edge(1, 2.5))
        self.assertEqual(plain.to_string(indent=2), graph.to_string(indent=2))

        [parsed] = dot.graph_from_dot_data("digraph G { a:p -> { b; }; 1 -> 2.5; }")
        expected = parsed.to_string(indent=2)
        original = parsed.obj_dict
        for state in (State(original), dict(original, type=Kind("digraph"))):
            with self.subTest(state_type=type(state), graph_type=type(state["type"])):
                parsed.obj_dict = state
                self.assertEqual(parsed.to_string(indent=2), expected)

    def test_subgraph_uses_its_current_top_graph_direction(self):
        graph = dot.Dot()
        group = dot.Subgraph("group")
        group.add_edge(dot.Edge("x:p", "y:q"))
        graph.add_subgraph(group)
        group.set_parent_graph(dot.Dot(graph_type="graph"))
        self.assertEqual(
            graph.to_string(), "digraph G {\nsubgraph group {\nx:p -- y:q;\n}\n}\n"
        )

    def test_subgraph_respects_serialization_depth_limit(self):
        graph = dot.Dot()
        graph.add_subgraph(dot.Subgraph("inner"))
        self.assertIn("subgraph inner", graph.to_string(indent_level=127))
        with self.assertRaisesRegex(RecursionError, "Graph serialization depth limit exceeded"):
            graph.to_string(indent_level=128)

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
    def test_create_many_renders_equal_bytes_with_one_launch_and_one_write(self):
        graph = dot.Dot("demo")
        graph.add_edge(dot.Edge("a", "b", label="café"))
        formats = ("svg", "plain")
        prog = ("dot", "-Gbgcolor=lavender")
        expected = {
            name: graph.create(prog=prog, format=name, encoding="utf-8")
            for name in formats
        }
        with tempfile.TemporaryDirectory() as directory:
            asset = Path(directory, "asset")
            asset.write_bytes(b"data")
            graph.set_shape_files(str(asset))
            original_render = _native.render

            def render(program, arguments, working_dir, **kwargs):
                self.assertEqual(Path(working_dir, "asset").read_bytes(), b"data")
                return original_render(program, arguments, working_dir, **kwargs)

            with patch.object(_native, "render", side_effect=render) as launch:
                with patch.object(graph, "write", wraps=graph.write) as write:
                    actual = graph.create_many((*formats, "svg"), prog=prog, encoding="utf-8")
            launch.assert_called_once()
            write.assert_called_once()
        self.assertEqual(actual, expected)
        self.assertEqual(tuple(actual), formats)

    def test_create_many_validates_formats_and_output_options(self):
        graph = dot.Dot()
        with patch.object(_native, "render") as render:
            self.assertEqual(graph.create_many([]), {})
            for formats in ("svg", ["svg", 5]):
                with self.subTest(formats=formats), self.assertRaises(TypeError):
                    graph.create_many(formats)
            with self.assertRaisesRegex(ValueError, "non-empty"):
                graph.create_many([""])
            for argument in ("-Tpng", "-o", "-oelsewhere", "-O"):
                with self.subTest(argument=argument), self.assertRaisesRegex(ValueError, "manages"):
                    graph.create_many(["svg", "plain"], prog=["dot", argument])
            render.assert_not_called()

    def test_create_many_reports_a_missing_output_and_cleans_up(self):
        graph = dot.Dot()
        with patch.object(_native, "render", return_value=(b"", b"", 0)) as render:
            with self.assertRaisesRegex(RuntimeError, 'did not produce output for "svg"'):
                graph.create_many(["svg", "plain"])
        self.assertFalse(Path(render.call_args.args[2]).exists())

    @unittest.skipUnless(shutil.which("dot"), "Graphviz is required")
    def test_create_many_propagates_renderer_errors(self):
        output = StringIO()
        with redirect_stdout(output), self.assertRaisesRegex(AssertionError, "returned code"):
            dot.Dot().create_many(["svg", "pydot-rs-invalid-format"])
        self.assertIn("pydot-rs-invalid-format", output.getvalue())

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
                (first / "dot").unlink()
                (first / "dot").mkdir()
                self.assertEqual(dot.Dot().create_svg(), b"second -Tsvg")
            with patch.dict(os.environ, PATH=str(first / "missing")):
                with self.assertRaisesRegex(FileNotFoundError, 'dot.*not found in path'):
                    dot.Dot().create_svg()


    @unittest.skipUnless(shutil.which("dot"), "Graphviz is required")
    def test_render_reports_rejected_output_format(self):
        graph = dot.Dot()
        output = StringIO()
        with redirect_stdout(output), self.assertRaisesRegex(AssertionError, "returned code"):
            graph.create(format="pydot-rs-invalid-format")


if __name__ == "__main__":
    unittest.main()
