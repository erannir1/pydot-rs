# SPDX-FileCopyrightText: 2024 pydot contributors
#
# SPDX-License-Identifier: MIT

"""An interface to GraphViz."""

from __future__ import annotations

import copy
import errno
import io
import logging
import os
import re
import subprocess
import sys
import warnings
from typing import Any, Sequence, Union, cast

from . import _native
from . import exceptions as pydot
import tempfile
from pydot_rust.classes import AttributeDict, EdgeEndpoint, FrozenDict

_logger = logging.getLogger("pydot.core")
_logger.debug("pydot core module initializing")
_MISSING = object()

# fmt: off
GRAPH_ATTRIBUTES = {
    "Damping", "K", "URL", "aspect", "bb", "bgcolor",
    "center", "charset", "clusterrank", "colorscheme", "comment", "compound",
    "concentrate", "defaultdist", "dim", "dimen", "diredgeconstraints",
    "dpi", "epsilon", "esep", "fontcolor", "fontname", "fontnames",
    "fontpath", "fontsize", "id", "label", "labeljust", "labelloc",
    "landscape", "layers", "layersep", "layout", "levels", "levelsgap",
    "lheight", "lp", "lwidth", "margin", "maxiter", "mclimit", "mindist",
    "mode", "model", "mosek", "nodesep", "nojustify", "normalize", "nslimit",
    "nslimit1", "ordering", "orientation", "outputorder", "overlap",
    "overlap_scaling", "pack", "packmode", "pad", "page", "pagedir",
    "quadtree", "quantum", "rankdir", "ranksep", "ratio", "remincross",
    "repulsiveforce", "resolution", "root", "rotate", "searchsize", "sep",
    "showboxes", "size", "smoothing", "sortv", "splines", "start",
    "stylesheet", "target", "truecolor", "viewport", "voro_margin",
    # for subgraphs
    "rank"
}


EDGE_ATTRIBUTES = {
    "URL", "arrowhead", "arrowsize", "arrowtail",
    "color", "colorscheme", "comment", "constraint", "decorate", "dir",
    "edgeURL", "edgehref", "edgetarget", "edgetooltip", "fontcolor",
    "fontname", "fontsize", "headURL", "headclip", "headhref", "headlabel",
    "headport", "headtarget", "headtooltip", "href", "id", "label",
    "labelURL", "labelangle", "labeldistance", "labelfloat", "labelfontcolor",
    "labelfontname", "labelfontsize", "labelhref", "labeltarget",
    "labeltooltip", "layer", "len", "lhead", "lp", "ltail", "minlen",
    "nojustify", "penwidth", "pos", "samehead", "sametail", "showboxes",
    "style", "tailURL", "tailclip", "tailhref", "taillabel", "tailport",
    "tailtarget", "tailtooltip", "target", "tooltip", "weight",
    "rank"
}


NODE_ATTRIBUTES = {
    "URL", "color", "colorscheme", "comment",
    "distortion", "fillcolor", "fixedsize", "fontcolor", "fontname",
    "fontsize", "group", "height", "id", "image", "imagescale", "label",
    "labelloc", "layer", "margin", "nojustify", "orientation", "penwidth",
    "peripheries", "pin", "pos", "rects", "regular", "root", "samplepoints",
    "shape", "shapefile", "showboxes", "sides", "skew", "sortv", "style",
    "target", "tooltip", "vertices", "width", "z",
    # The following are attributes dot2tex
    "texlbl",  "texmode"
}


CLUSTER_ATTRIBUTES = {
    "K", "URL", "bgcolor", "color", "colorscheme",
    "fillcolor", "fontcolor", "fontname", "fontsize", "label", "labeljust",
    "labelloc", "lheight", "lp", "lwidth", "nojustify", "pencolor",
    "penwidth", "peripheries", "sortv", "style", "target", "tooltip"
}
# fmt: on


OUTPUT_FORMATS = {
    "canon",
    "cmap",
    "cmapx",
    "cmapx_np",
    "dia",
    "dot",
    "fig",
    "gd",
    "gd2",
    "gif",
    "hpgl",
    "imap",
    "imap_np",
    "ismap",
    "jpe",
    "jpeg",
    "jpg",
    "mif",
    "mp",
    "pcl",
    "pdf",
    "pic",
    "plain",
    "plain-ext",
    "png",
    "ps",
    "ps2",
    "svg",
    "svgz",
    "vml",
    "vmlz",
    "vrml",
    "vtx",
    "wbmp",
    "xdot",
    "xlib",
}


DEFAULT_PROGRAMS = {
    "dot",
    "twopi",
    "neato",
    "circo",
    "fdp",
    "sfdp",
}


class frozendict(FrozenDict):
    """Deprecated alias for pydot.classes.FrozenDict."""

    def __init__(self, *args: Any, **kwargs: Any):
        warnings.warn(
            f"{self.__class__.__name__} is deprecated. "
            "Use pydot.classes.FrozenDict instead.",
            category=DeprecationWarning,
            stacklevel=2,
        )
        super().__init__(self, *args, **kwargs)


def __generate_attribute_methods(Klass: type[Common], attrs: set[str]) -> None:
    """Generate setter and getter methods for attributes."""
    for attr in attrs:
        # Generate all the Getter methods.
        #
        def __getter(self: Any, _attr: str = attr) -> Any:
            return self.get(_attr)

        setattr(Klass, f"get_{attr}", __getter)

        # Generate all the Setter methods.
        #
        def __setter(self: Any, *args: Any, _attr: str = attr) -> Any:
            return self.set(_attr, *args)

        setattr(Klass, f"set_{attr}", __setter)


def __generate_format_methods(Klass: type) -> None:
    """Generate create_ and write_ methods for formats."""
    # Automatically creates all
    # the methods enabling the creation
    # of output in any of the supported formats.
    for frmt in OUTPUT_FORMATS:

        def __create_method(
            self: Any,
            f: str = frmt,
            prog: str | None = None,
            encoding: str | None = None,
        ) -> Any:
            """Refer to docstring of method `create`."""
            return self.create(format=f, prog=prog, encoding=encoding)

        setattr(Klass, f"create_{frmt}", __create_method)

    for frmt in OUTPUT_FORMATS ^ {"raw"}:

        def __write_method(
            self: Any,
            path: str,
            f: str = frmt,
            prog: str | None = None,
            encoding: str | None = None,
        ) -> None:
            """Refer to docstring of method `write`."""
            self.write(path, format=f, prog=prog, encoding=encoding)

        setattr(Klass, f"write_{frmt}", __write_method)


def is_windows() -> bool:
    return os.name == "nt"


def is_anaconda() -> bool:
    import glob

    conda_pattern = os.path.join(sys.prefix, "conda-meta\\graphviz*.json")
    return glob.glob(conda_pattern) != []


def get_executable_extension() -> str:
    if is_windows():
        return ".bat" if is_anaconda() else ".exe"
    else:
        return ""


def call_graphviz(
    program: str,
    arguments: list[str],
    working_dir: str | bytes,
    **kwargs: Any,
) -> tuple[str, str, subprocess.Popen[str]]:
    # explicitly inherit `$PATH`, on Windows too,
    # with `shell=False`

    if program in DEFAULT_PROGRAMS:
        extension = get_executable_extension()
        program += extension

    if arguments is None:
        arguments = []

    if "creationflags" not in kwargs and hasattr(
        subprocess, "CREATE_NO_WINDOW"
    ):
        # Only on Windows OS:
        # specify that the new process shall not create a new window
        kwargs.update(creationflags=subprocess.CREATE_NO_WINDOW)

    env = {
        "PATH": os.environ.get("PATH", ""),
        "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
    }

    program_with_args = [program] + arguments

    process = subprocess.Popen(
        program_with_args,
        env=env,
        cwd=working_dir,
        shell=False,
        stderr=subprocess.PIPE,
        stdout=subprocess.PIPE,
        **kwargs,
    )
    stdout_data, stderr_data = process.communicate()

    return stdout_data, stderr_data, process


def make_quoted(s: str) -> str:
    """Transform a string into a quoted string, escaping specials."""
    return _native.make_quoted(s)


dot_keywords = ["graph", "subgraph", "digraph", "node", "edge", "strict"]

re_numeric = re.compile(r"^([0-9]+\.?[0-9]*|[0-9]*\.[0-9]+)$")
re_dbl_quoted = re.compile(r'^".*"$', re.S)
re_html = re.compile(r"^<.*>$", re.S)

id_re_alpha_nums = re.compile(r"^[_a-zA-Z][a-zA-Z0-9_]*$")
id_re_alpha_nums_with_ports = re.compile(
    r'^[_a-zA-Z][a-zA-Z0-9_:"]*[a-zA-Z0-9_"]+$'
)
id_re_with_port = re.compile(r"^([^:]*):([^:]*)$")


def any_needs_quotes(s: str) -> bool | None:
    """Determine if a string needs to be quoted.

    Returns True, False, or None if the result is indeterminate.
    """

    # Strings consisting _only_ of digits are safe unquoted
    return _native.any_needs_quotes(s)


def id_needs_quotes(s: str) -> bool:
    """Checks whether a string is a dot language ID.

    It will check whether the string is solely composed
    by the characters allowed in an ID or not.
    If the string is one of the reserved keywords it will
    need quotes too but the user will need to add them
    manually.
    """

    # If the name is a reserved keyword it will need quotes but pydot
    # can't tell when it's being used as a keyword or when it's simply
    # a name. Hence the user needs to supply the quotes when an element
    # would use a reserved keyword as name. This function will return
    # false indicating that a keyword string, if provided as-is, won't
    # need quotes.
    return _native.id_needs_quotes(s)


def quote_id_if_necessary(
    s: str, unquoted_keywords: Sequence[str] | None = None
) -> str:
    """Enclose identifier in quotes, if needed."""
    if isinstance(s, bool):
        return str(s).lower()
    if not isinstance(s, str):
        return s
    return _native.quote_id(s, list(unquoted_keywords or ()))


def _quote_name_if_necessary(
    name: str, unquoted_keywords: Sequence[str] | None = None
) -> str:
    if isinstance(name, str) and ":" in name and _native.any_needs_quotes(name) is not False:
        return _native.make_quoted(name)
    return quote_id_if_necessary(name, unquoted_keywords)


def quote_attr_if_necessary(s: str) -> str:
    """Enclose attribute value in quotes, if needed."""
    if isinstance(s, bool):
        return str(s).lower()
    if not isinstance(s, str):
        return s
    return _native.quote_attr(s)


def _validate_dot_budget(max_bytes: int) -> None:
    if not isinstance(max_bytes, int) or not 0 <= max_bytes <= sys.maxsize:
        raise ValueError("max_bytes must be a non-negative integer no larger than sys.maxsize.")


def graph_from_dot_data(
    s: str, *, strict_input: bool = False, max_bytes: int | None = None
) -> list[Dot] | None:
    """Load graphs from DOT description in string `s`.

    With strict_input, malformed trailing input causes the whole parse to
    return None. Set max_bytes to cap the UTF-8 size before tokenization.

    @param s: string in [DOT language](
        https://en.wikipedia.org/wiki/DOT_(graph_description_language))

    @return: Graphs that result from parsing.
    @rtype: `list` of `pydot.Dot`
    """
    from .dot_parser import parse_dot_data

    if max_bytes is not None:
        _validate_dot_budget(max_bytes)
    return parse_dot_data(s, strict_input=strict_input, max_bytes=max_bytes)


def graph_from_dot_file(
    path: str | bytes,
    encoding: str | None = None,
    *,
    strict_input: bool = False,
    max_bytes: int | None = None,
) -> list[Dot] | None:
    """Load graphs from DOT file at `path`.

    DOT parsing runs in the native extension.

    @param path: to DOT file
    @param encoding: as passed to `io.open`.
        For example, `'utf-8'`.
    @param strict_input: require the entire input to parse successfully.
    @param max_bytes: cap both file size and decoded UTF-8 size.

    @return: Graphs that result from parsing.
    @rtype: `list` of `pydot.Dot`
    """
    if max_bytes is None:
        with open(path, encoding=encoding) as f:
            source = f.read()
    else:
        _validate_dot_budget(max_bytes)
        with open(path, "rb") as f:
            data = f.read(min(max_bytes + 1, sys.maxsize))
        if len(data) > max_bytes:
            raise ValueError("DOT file exceeds max_bytes.")
        with io.TextIOWrapper(io.BytesIO(data), encoding=encoding) as f:
            source = f.read()
    return graph_from_dot_data(source, strict_input=strict_input, max_bytes=max_bytes)


def graph_from_edges(
    edge_list: Sequence[Any], node_prefix: str = "", directed: bool = False
) -> Dot:
    """Creates a basic graph out of an edge list.

    The edge list has to be a list of tuples representing
    the nodes connected by the edge.
    The values can be anything: bool, int, float, str.

    If the graph is undirected by default, it is only
    calculated from one of the symmetric halves of the matrix.
    """

    graph = Dot(graph_type="digraph" if directed else "graph")
    _native.build_from_edges(graph, edge_list, node_prefix)
    return graph


def graph_from_adjacency_matrix(
    matrix: Sequence[Sequence[Any]],
    node_prefix: str = "",
    directed: bool = False,
) -> Dot:
    """Creates a basic graph out of an adjacency matrix.

    The matrix has to be a list of rows of values
    representing an adjacency matrix.
    The values can be anything: bool, int, float, as long
    as they can evaluate to True or False.
    """

    graph = Dot(graph_type="digraph" if directed else "graph")
    _native.build_from_adjacency(graph, matrix, node_prefix, directed)
    return graph


def graph_from_incidence_matrix(
    matrix: Sequence[Sequence[Any]],
    node_prefix: str = "",
    directed: bool = False,
) -> Dot:
    """Creates a basic graph out of an incidence matrix.

    The matrix has to be a list of rows of values
    representing an incidence matrix.
    The values can be anything: bool, int, float, as long
    as they can evaluate to True or False.
    """

    graph = Dot(graph_type="digraph" if directed else "graph")
    _native.build_from_incidence(graph, matrix, node_prefix)
    if not directed:
        graph.set_simplify(True)
    return graph


class Common:
    """Common information to several classes.

    Should not be directly used, several classes are derived from
    this one.
    """

    def __init__(self, obj_dict: AttributeDict | None = None) -> None:
        self.obj_dict: AttributeDict = obj_dict or {}

    def __getstate__(self) -> AttributeDict:
        _dict = copy.copy(self.obj_dict)
        return _dict

    def __setstate__(self, state: AttributeDict) -> None:
        self.obj_dict = state

    def set_parent_graph(self, parent_graph: Common | None) -> None:
        self.obj_dict["parent_graph"] = parent_graph

    def get_parent_graph(self) -> Graph | None:
        return self.obj_dict.get("parent_graph", None)

    def get_top_graph_type(self, default: str = "graph") -> str:
        """Find the topmost parent graph type for the current object."""
        parent = self.get_parent_graph()
        while parent is not None:
            parent_ = parent.get_parent_graph()
            if parent_ == parent:
                break
            parent = parent_
        if parent is None:
            return default
        return cast("str", parent.obj_dict.get("type", default))

    def set(self, name: str, value: Any) -> None:
        """Set an attribute value by name.

        Given an attribute 'name' it will set its value to 'value'.
        There's always the possibility of using the methods:

            set_'name'(value)

        which are defined for standard graphviz attributes.
        """
        self.obj_dict["attributes"][name] = value

    def get(self, name: str) -> Any:
        """Get an attribute value by name.

        Given an attribute 'name' it will get its value.
        There's always the possibility of using the methods:

            get_'name'()

        which are defined for standard graphviz attributes.
        """
        return self.obj_dict["attributes"].get(name, None)

    def get_attributes(self) -> AttributeDict:
        """Get attributes of the object"""
        return cast(AttributeDict, self.obj_dict.get("attributes", {}))

    def set_sequence(self, seq: int) -> None:
        """Set sequence"""
        self.obj_dict["sequence"] = seq

    def get_sequence(self) -> int | None:
        """Get sequence"""
        seq = self.obj_dict.get("sequence")
        if seq is None:
            return seq
        return int(seq)

    @staticmethod
    def get_indent(indent: Any, indent_level: int) -> str:
        if isinstance(indent, (int, float)):
            indent_str = " " * int(indent)
        else:
            indent_str = str(indent)
        return indent_str * indent_level

    @staticmethod
    def _format_attr(key: str, value: Any) -> str:
        """Turn a key-value pair into an attribute, properly quoted."""
        if value == "":
            value = '""'
        if value is not None:
            return f"{key}={quote_attr_if_necessary(value)}"
        return key

    def formatted_attr_list(self) -> list[str]:
        """Return a list of the class's attributes as formatted strings."""
        return [
            self._format_attr(k, v)
            for k, v in self.obj_dict["attributes"].items()
        ]

    def attrs_string(self, prefix: str = "") -> str:
        """Format the current attributes list for output.

        The `prefix` string will be prepended if and only if some
        output is generated."""
        attrs = self.formatted_attr_list()
        if not attrs:
            return ""
        return f"{prefix}[{', '.join(attrs)}]"


class Node(Common):
    """A graph node.

    This class represents a graph's node with all its attributes.

    node(name, attribute=value, ...)

    name: node's name

    All the attributes defined in the Graphviz dot language should
    be supported.
    """

    def __init__(
        self,
        name: str = "",
        obj_dict: AttributeDict | None = None,
        **attrs: Any,
    ) -> None:
        super().__init__(obj_dict)
        if obj_dict is None:
            if name is None:
                raise TypeError("Node name must not be None")
            # Copy the attributes
            #
            self.obj_dict["attributes"] = dict(attrs)
            self.obj_dict["type"] = "node"
            self.obj_dict["parent_graph"] = None
            self.obj_dict["sequence"] = None

            port = None
            if isinstance(name, str) and ":" in name:
                try:
                    name, port = _native.split_node_name(name)
                except UnicodeEncodeError:
                    # Preserve Python strings that cannot pass through UTF-8.
                    if not name.startswith('"'):
                        index = name.find(":")
                        if 0 < index < len(name) - 1:
                            name, port = name[:index], name[index:]

            if isinstance(name, int):
                name = str(name)

            self.obj_dict["name"] = name
            self.obj_dict["port"] = port

    def __str__(self) -> str:
        return self.to_string()

    def set_name(self, node_name: str | None) -> None:
        """Set the node's name."""
        self.obj_dict["name"] = node_name

    def get_name(self) -> str:
        """Get the node's name."""
        return self.obj_dict["name"]  # type: ignore

    def get_port(self) -> str | None:
        """Get the node's port."""
        return self.obj_dict["port"]  # type: ignore

    def add_style(self, style: str) -> None:
        styles = self.obj_dict["attributes"].get("style", None)
        if not styles and style:
            styles = [style]
        else:
            styles = styles.split(",")
            styles.append(style)

        self.obj_dict["attributes"]["style"] = ",".join(styles)

    def to_string(self, indent: Any = "", indent_level: int = 1) -> str:
        """Return string representation of node in DOT language."""
        plain = (
            type(self) is Node
            and len(self.__dict__) == 1
            and (Node.get_indent, Node.attrs_string, Node.formatted_attr_list, Node._format_attr)
            == _NODE_FORMAT_METHODS
        )
        return _native.node_text(self, indent, indent_level, plain)


__generate_attribute_methods(Node, NODE_ATTRIBUTES)
_NODE_FORMAT_METHODS = (Node.get_indent, Node.attrs_string, Node.formatted_attr_list, Node._format_attr)


class Edge(Common):
    """A graph edge.

    This class represents a graph's edge with all its attributes.

    edge(src, dst, attribute=value, ...)

    src: source node, subgraph or cluster
    dst: destination node, subgraph or cluster

    `src` and `dst` can be specified as node names, `Node` objects, or
    `Subgraph` or `Cluster` objects. Subgraphs and clusters are captured as
    inline DOT subgraphs rather than treated as node names.

    All the attributes defined in the Graphviz dot language should
    be supported.

    Attributes can be set through the dynamically generated methods:

     set_[attribute name], i.e. set_label, set_fontname

    or directly by using the instance's special dictionary:

     Edge.obj_dict['attributes'][attribute name], i.e.

        edge_instance.obj_dict['attributes']['label']
        edge_instance.obj_dict['attributes']['fontname']

    """

    def __init__(
        self,
        src: EdgeDefinition | Sequence[EdgeDefinition] = "",
        dst: EdgeDefinition = "",
        obj_dict: AttributeDict | None = None,
        **attrs: Any,
    ) -> None:
        super().__init__(obj_dict)
        if obj_dict is None:
            if isinstance(src, (list, tuple)):
                _src, _dst = src[0:2]
            else:
                _src, _dst = src, dst

            self.obj_dict["points"] = (
                self._coerce_endpoint(_src), self._coerce_endpoint(_dst)
            )
            self.obj_dict["attributes"] = dict(attrs)
            self.obj_dict["type"] = "edge"
            self.obj_dict["parent_graph"] = None
            self.obj_dict["sequence"] = None

    @staticmethod
    def _coerce_endpoint(endpoint: EdgeDefinition) -> EdgeEndpoint:
        if endpoint is None:
            raise TypeError("Edge endpoint must not be None")
        if isinstance(endpoint, (Subgraph, Cluster)):
            return FrozenDict(endpoint.obj_dict, _inline_endpoint=True)
        if isinstance(endpoint, Node):
            return str(endpoint.get_name())
        if isinstance(endpoint, (FrozenDict, int, float)):
            return endpoint
        return str(endpoint)

    def __str__(self) -> str:
        return self.to_string()

    def _get_endpoint(self, position: int) -> EdgeEndpoint:
        ep = self.obj_dict["points"][position]
        if type(ep) is str:
            return ep
        if isinstance(ep, (FrozenDict, int, float)):
            return ep
        return str(ep)

    def get_source(self) -> EdgeEndpoint:
        """Get the edge's source endpoint."""
        return self._get_endpoint(0)

    def get_destination(self) -> EdgeEndpoint:
        """Get the edge's destination endpoint."""
        return self._get_endpoint(1)

    def __hash__(self) -> int:
        return hash(hash(self.get_source()) + hash(self.get_destination()))

    def __eq__(self, edge: object) -> bool:
        """Compare two edges.

        If the parent graph is directed, arcs linking
        node A to B are considered equal and A->B != B->A

        If the parent graph is undirected, any edge
        connecting two nodes is equal to any other
        edge connecting the same nodes, A->B == B->A
        """

        if not isinstance(edge, Edge):
            raise pydot.Error("Can not compare an edge to a non-edge object.")

        if self.get_top_graph_type() == "graph":
            # If the graph is undirected, the edge has neither
            # source nor destination.
            #
            if (
                self.get_source() == edge.get_source()
                and self.get_destination() == edge.get_destination()
            ) or (
                edge.get_source() == self.get_destination()
                and edge.get_destination() == self.get_source()
            ):
                return True

        else:
            if (
                self.get_source() == edge.get_source()
                and self.get_destination() == edge.get_destination()
            ):
                return True

        return False

    def parse_node_ref(self, node_ref: EdgeEndpoint) -> EdgeEndpoint:
        if type(node_ref) is str:
            try:
                return _native.node_ref(node_ref)
            except UnicodeEncodeError:
                # Preserve quoted references that need no UTF-8 conversion.
                pass
        if not isinstance(node_ref, str):
            return node_ref

        if node_ref.startswith('"') and node_ref.endswith('"'):
            return node_ref

        node_port_idx = node_ref.rfind(":")

        if (
            node_port_idx > 0
            and node_ref[0] == '"'
            and node_ref[node_port_idx - 1] == '"'
        ):
            return node_ref

        if node_port_idx > 0:
            a = node_ref[:node_port_idx]
            b = node_ref[node_port_idx + 1 :]

            node = quote_id_if_necessary(a)
            node += ":" + quote_id_if_necessary(b)

            return node

        return quote_id_if_necessary(node_ref)

    def to_string(self, indent: Any = "", indent_level: int = 1) -> str:
        """Return string representation of edge in DOT language."""
        return _native.edge_text(self, indent, indent_level)


__generate_attribute_methods(Edge, EDGE_ATTRIBUTES)


class Graph(Common):
    """Class representing a graph in Graphviz's dot language.

    This class implements the methods to work on a representation
    of a graph in Graphviz's dot language.

    graph(  graph_name='G', graph_type='digraph',
        strict=False, suppress_disconnected=False, attribute=value, ...)

    graph_name:
        the graph's name
    graph_type:
        can be 'graph' or 'digraph'
    suppress_disconnected:
        defaults to False, which will remove from the
        graph any disconnected nodes.
    simplify:
        if True it will avoid displaying equal edges, i.e.
        only one edge between two nodes. removing the
        duplicated ones.

    All the attributes defined in the Graphviz dot language should
    be supported.

    Attributes can be set through the dynamically generated methods:

     set_[attribute name], i.e. set_size, set_fontname

    or using the instance's attributes:

     Graph.obj_dict['attributes'][attribute name], i.e.

        graph_instance.obj_dict['attributes']['label']
        graph_instance.obj_dict['attributes']['fontname']
    """

    def __init__(
        self,
        graph_name: str = "G",
        obj_dict: AttributeDict | None = None,
        graph_type: str = "digraph",
        strict: bool = False,
        suppress_disconnected: bool = False,
        simplify: bool = False,
        **attrs: Any,
    ) -> None:
        super().__init__(obj_dict)
        if obj_dict is None:
            self.obj_dict["attributes"] = dict(attrs)

            if graph_type not in ["graph", "digraph"]:
                raise pydot.Error(
                    f'Invalid type "{graph_type}". '
                    "Accepted graph types are: graph, digraph"
                )

            self.obj_dict["name"] = graph_name
            self.obj_dict["type"] = graph_type

            self.obj_dict["strict"] = strict
            self.obj_dict["suppress_disconnected"] = suppress_disconnected
            self.obj_dict["simplify"] = simplify

            self.obj_dict["current_child_sequence"] = 1
            self.obj_dict["nodes"] = {}
            self.obj_dict["edges"] = {}
            self.obj_dict["subgraphs"] = {}

            self.set_parent_graph(self)

    def __str__(self) -> str:
        return self.to_string()

    def get_graph_type(self) -> str | None:
        return self.obj_dict["type"]  # type: ignore

    def set_graph_defaults(self, **attrs: Any) -> None:
        self.add_node(Node("graph", **attrs))

    def get_graph_defaults(self) -> Any:
        graph_nodes = self.get_node("graph")
        return [node.get_attributes() for node in graph_nodes]

    def set_node_defaults(self, **attrs: Any) -> None:
        """Define default node attributes.

        These attributes only apply to nodes added to the graph after
        calling this method.
        """
        self.add_node(Node("node", **attrs))

    def get_node_defaults(self) -> Any:
        graph_nodes = self.get_node("node")
        return [node.get_attributes() for node in graph_nodes]

    def set_edge_defaults(self, **attrs: Any) -> None:
        self.add_node(Node("edge", **attrs))

    def get_edge_defaults(self) -> Any:
        graph_nodes = self.get_node("edge")
        return [node.get_attributes() for node in graph_nodes]

    def set_simplify(self, simplify: bool) -> None:
        """Set whether to simplify or not.

        If True it will avoid displaying equal edges, i.e.
        only one edge between two nodes. removing the
        duplicated ones.
        """
        self.obj_dict["simplify"] = simplify

    def get_simplify(self) -> bool:
        """Get whether to simplify or not.

        Refer to set_simplify for more information.
        """
        return bool(self.obj_dict.get("simplify", False))

    def set_type(self, graph_type: str) -> None:
        """Set the graph's type, 'graph' or 'digraph'."""
        self.obj_dict["type"] = graph_type

    def get_type(self) -> str | None:
        """Get the graph's type, 'graph' or 'digraph'."""
        return self.obj_dict["type"]  # type: ignore

    def set_name(self, graph_name: str) -> None:
        """Set the graph's name."""
        self.obj_dict["name"] = graph_name

    def get_name(self) -> str | None:
        """Get the graph's name."""
        return self.obj_dict["name"]  # type: ignore

    def set_strict(self, val: bool) -> None:
        """Set graph to 'strict' mode.

        This option is only valid for top level graphs.
        """
        self.obj_dict["strict"] = val

    def get_strict(self) -> bool:
        """Get graph's 'strict' mode (True, False).

        This option is only valid for top level graphs.
        """
        return bool(self.obj_dict.get("strict", False))

    def set_suppress_disconnected(self, val: bool) -> None:
        """Suppress disconnected nodes in the output graph.

        This option will skip nodes in
        the graph with no incoming or outgoing
        edges. This option works also
        for subgraphs and has effect only in the
        current graph/subgraph.
        """
        self.obj_dict["suppress_disconnected"] = val

    def get_suppress_disconnected(self) -> bool:
        """Get if suppress disconnected is set.

        Refer to set_suppress_disconnected for more information.
        """
        return bool(self.obj_dict.get("suppress_disconnected", False))

    def get_next_sequence_number(self) -> int:
        return _native.next_sequence(self.obj_dict)

    def add_node(self, graph_node: Node) -> None:
        """Adds a node object to the graph.

        It takes a node object as its only argument and returns
        None.
        """
        if not isinstance(graph_node, Node):
            raise TypeError("add_node() received a non node class object: " + str(graph_node))
        name = graph_node.get_name()
        first = _native.insert_record(self.obj_dict["nodes"], name, graph_node.obj_dict, True)
        if first or graph_node.get_parent_graph() is None:
            graph_node.set_parent_graph(self.get_parent_graph())
        graph_node.set_sequence(self.get_next_sequence_number())

    def del_node(self, name: str | Node, index: int | None = None) -> bool:
        """Delete a node from the graph.

        Given a node's name all node(s) with that same name
        will be deleted if 'index' is not specified or set
        to None.
        If there are several nodes with that same name and
        'index' is given, only the node in that position
        will be deleted.

        'index' should be an integer specifying the position
        of the node to delete. If index is larger than the
        number of nodes with that name, no action is taken.

        If nodes are deleted it returns True. If no action
        is taken it returns False.
        """
        if isinstance(name, Node):
            name = name.get_name()
        children = self.obj_dict["nodes"]
        if index is None:
            return dict.pop(children, name, _MISSING) is not _MISSING
        return _native.remove_child(children, name, index)

    def get_node(self, name: str) -> list[Node]:
        """Retrieve a node from the graph.

        Given a node's name the corresponding Node
        instance will be returned.

        If one or more nodes exist with that name a list of
        Node instances is returned.
        An empty list is returned otherwise.
        """
        return [Node(obj_dict=state) for state in dict.get(self.obj_dict["nodes"], name, ())]

    def get_nodes(self) -> list[Node]:
        """Get the list of Node instances."""
        return self.get_node_list()

    def get_node_list(self) -> list[Node]:
        """Get the list of Node instances.

        This method returns the list of Node instances
        composing the graph.
        """
        return [Node(obj_dict=state) for state in _native.list_children(self.obj_dict["nodes"])]

    def add_edge(self, graph_edge: Edge) -> None:
        """Adds an edge object to the graph.

        It takes a edge object as its only argument and returns
        None.
        """
        if not isinstance(graph_edge, Edge):
            raise TypeError("add_edge() received a non edge class object: " + str(graph_edge))
        key = (graph_edge.get_source(), graph_edge.get_destination())
        _native.insert_record(self.obj_dict["edges"], key, graph_edge.obj_dict)
        graph_edge.set_sequence(self.get_next_sequence_number())
        graph_edge.set_parent_graph(self.get_parent_graph())

    def del_edge(
        self, src_or_list: Any, dst: Any = None, index: int | None = None
    ) -> bool:
        """Delete an edge from the graph.

        Given an edge's (source, destination) node names all
        matching edges(s) will be deleted if 'index' is not
        specified or set to None.
        If there are several matching edges and 'index' is
        given, only the edge in that position will be deleted.

        'index' should be an integer specifying the position
        of the edge to delete. If index is larger than the
        number of matching edges, no action is taken.

        If edges are deleted it returns True. If no action
        is taken it returns False.
        """
        if type(src_or_list) is str and type(dst) is str:
            key = (src_or_list, dst)
        else:
            if isinstance(src_or_list, (list, tuple)):
                if isinstance(dst, int):
                    index = dst
                src, dst = src_or_list
            else:
                src = src_or_list
            if isinstance(src, Node):
                src = src.get_name()
            if isinstance(dst, Node):
                dst = dst.get_name()
            key = (src, dst)
        children = self.obj_dict["edges"]
        if index is None:
            return dict.pop(children, key, _MISSING) is not _MISSING
        return _native.remove_child(children, key, index)

    def get_edge(self, src_or_list: Any, dst: Any = None) -> list[Edge]:
        """Retrieved an edge from the graph.

        Given an edge's source and destination the corresponding
        Edge instance(s) will be returned.

        If one or more edges exist with that source and destination
        a list of Edge instances is returned.
        An empty list is returned otherwise.
        """
        if dst is None and isinstance(src_or_list, (list, tuple)):
            points = tuple(src_or_list)
        else:
            points = (src_or_list, dst)
        children = self.obj_dict["edges"]
        groups = dict.get(children, points, _MISSING)
        if groups is _MISSING:
            if self.get_top_graph_type() != "graph":
                return []
            groups = dict.get(children, (points[1], points[0]), ())
        return [Edge(obj_dict=state) for state in groups]

    def get_edges(self) -> list[Edge]:
        return self.get_edge_list()

    def get_edge_list(self) -> list[Edge]:
        """Get the list of Edge instances.

        This method returns the list of Edge instances
        composing the graph.
        """
        return [Edge(obj_dict=state) for state in _native.list_children(self.obj_dict["edges"])]

    def add_subgraph(self, sgraph: Subgraph) -> None:
        """Adds an subgraph object to the graph.

        It takes a subgraph object as its only argument and returns
        None.
        """
        if not isinstance(sgraph, (Subgraph, Cluster)):
            raise TypeError("add_subgraph() received a non subgraph class object:" + str(sgraph))
        name = sgraph.get_name()
        _native.insert_record(self.obj_dict["subgraphs"], name, sgraph.obj_dict)
        sgraph.set_sequence(self.get_next_sequence_number())
        sgraph.set_parent_graph(self.get_parent_graph())

    def get_subgraph(self, name: str) -> list[Subgraph]:
        """Retrieved a subgraph from the graph.

        Given a subgraph's name the corresponding
        Subgraph instance will be returned.

        If one or more subgraphs exist with the same name, a list of
        Subgraph instances is returned.
        An empty list is returned otherwise.
        """
        return [Subgraph(obj_dict=state) for state in dict.get(self.obj_dict["subgraphs"], name, ())]

    def get_subgraphs(self) -> list[Subgraph]:
        return self.get_subgraph_list()

    def get_subgraph_list(self) -> list[Subgraph]:
        """Get the list of Subgraph instances.

        This method returns the list of Subgraph instances
        in the graph.
        """
        return [Subgraph(obj_dict=state) for state in _native.list_children(self.obj_dict["subgraphs"])]

    def set_parent_graph(self, parent_graph: Common | None) -> None:
        _native.set_parent(self.obj_dict, parent_graph)

    def to_string(
        self, indent: Any = "", indent_level: int = 0, inline: bool = False
    ) -> str:
        """Return string representation of graph in DOT language.

        @return: graph and subelements
        @rtype: `str`
        """
        return _native.graph_text(self, indent, indent_level, inline)


__generate_attribute_methods(Graph, GRAPH_ATTRIBUTES)


class Subgraph(Graph):
    """Class representing a subgraph in Graphviz's dot language.

    This class implements the methods to work on a representation
    of a subgraph in Graphviz's dot language.

    subgraph(graph_name='subG',
             suppress_disconnected=False,
             attribute=value,
             ...)

    graph_name:
        the subgraph's name
    suppress_disconnected:
        defaults to false, which will remove from the
        subgraph any disconnected nodes.
    All the attributes defined in the Graphviz dot language should
    be supported.

    Attributes can be set through the dynamically generated methods:

     set_[attribute name], i.e. set_size, set_fontname

    or using the instance's attributes:

     Subgraph.obj_dict['attributes'][attribute name], i.e.

        subgraph_instance.obj_dict['attributes']['label']
        subgraph_instance.obj_dict['attributes']['fontname']
    """

    # RMF: subgraph should have all the
    # attributes of graph so it can be passed
    # as a graph to all methods
    #
    def __init__(
        self,
        graph_name: str = "",
        obj_dict: AttributeDict | None = None,
        suppress_disconnected: bool = False,
        simplify: bool = False,
        **attrs: Any,
    ) -> None:
        super().__init__(
            graph_name=graph_name,
            obj_dict=obj_dict,
            suppress_disconnected=suppress_disconnected,
            simplify=simplify,
            **attrs,
        )
        if obj_dict is None:
            self.obj_dict["type"] = "subgraph"


class Cluster(Graph):
    """Class representing a cluster in Graphviz's dot language.

    This class implements the methods to work on a representation
    of a cluster in Graphviz's dot language.

    cluster(graph_name='subG',
            suppress_disconnected=False,
            attribute=value,
            ...)

    graph_name:
        the cluster's name
        (the string 'cluster' will be always prepended)
    suppress_disconnected:
        defaults to false, which will remove from the
        cluster any disconnected nodes.
    All the attributes defined in the Graphviz dot language should
    be supported.

    Attributes can be set through the dynamically generated methods:

     set_[attribute name], i.e. set_color, set_fontname

    or using the instance's attributes:

     Cluster.obj_dict['attributes'][attribute name], i.e.

        cluster_instance.obj_dict['attributes']['label']
        cluster_instance.obj_dict['attributes']['fontname']
    """

    def __init__(
        self,
        graph_name: str = "subG",
        obj_dict: AttributeDict | None = None,
        suppress_disconnected: bool = False,
        simplify: bool = False,
        **attrs: Any,
    ) -> None:
        super().__init__(
            graph_name=graph_name,
            obj_dict=obj_dict,
            suppress_disconnected=suppress_disconnected,
            simplify=simplify,
            **attrs,
        )
        if obj_dict is None:
            self.obj_dict["type"] = "subgraph"
            self.obj_dict["name"] = quote_id_if_necessary(
                "cluster_" + graph_name
            )


__generate_attribute_methods(Cluster, CLUSTER_ATTRIBUTES)


def _inline_subgraph_state(state: FrozenDict, parent: Graph | None) -> AttributeDict:
    """Give a subgraph snapshot the direction of the graph containing the edge."""
    bound_state = dict(state, parent_graph=parent)
    for group in ("nodes", "edges", "subgraphs"):
        children = state[group]
        bound_state[group] = {
            key: [
                _inline_subgraph_state(child, parent)
                if group == "subgraphs" else dict(child, parent_graph=parent)
                for child in records
            ]
            for key, records in children.items()
        }
    return bound_state


class Dot(Graph):
    """A container for handling a dot language file.

    This class implements methods to write and process
    a dot language file. It is a derived class of
    the base class 'Graph'.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

        self.shape_files: list[str] = []
        self.formats = OUTPUT_FORMATS
        self.prog = "dot"

    def __getstate__(self) -> AttributeDict:
        state = {
            "obj_dict": copy.copy(self.obj_dict),
            "prog": self.prog,
            "shape_files": copy.deepcopy(self.shape_files),
            "formats": copy.copy(self.formats),
        }
        return state

    def __setstate__(self, state: AttributeDict) -> None:
        if "obj_dict" not in state:
            # Backwards compatibility for old picklings
            state = {"obj_dict": state}
        self.obj_dict = state.get("obj_dict", {})
        self.prog = state.get("prog", "dot")
        self.shape_files = state.get("shape_files", [])
        self.formats = state.get("formats", OUTPUT_FORMATS)

    def set_shape_files(self, file_paths: str | Sequence[str]) -> None:
        """Add the paths of the required image files.

        If the graph needs graphic objects to
        be used as shapes or otherwise
        those need to be in the same folder as
        the graph is going to be rendered
        from. Alternatively the absolute path to
        the files can be specified when
        including the graphics in the graph.

        The files in the location pointed to by
        the path(s) specified as arguments
        to this method will be copied to
        the same temporary location where the
        graph is going to be rendered.
        """
        if isinstance(file_paths, str):
            self.shape_files.append(file_paths)

        if isinstance(file_paths, (list, tuple)):
            self.shape_files.extend(file_paths)

    def set_prog(self, prog: str) -> None:
        """Sets the default program.

        Sets the default program in charge of processing
        the dot file into a graph.
        """
        self.prog = prog

    def _graphviz_program(
        self, prog: list[str] | tuple[str, ...] | str | None
    ) -> tuple[str, list[str]]:
        if prog is None:
            prog = self.prog
        assert prog is not None
        if isinstance(prog, (list, tuple)):
            return prog[0], list(prog[1:])
        return prog, []

    def _prepare_graphviz_input(self, directory: str, encoding: str | None) -> str:
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as source:
            path = source.name
        self.write(path, encoding=encoding)

        for image in self.shape_files:
            target = os.path.join(directory, os.path.basename(image))
            with open(image, "rb") as incoming, open(target, "wb") as outgoing:
                outgoing.write(incoming.read())
        return path

    @staticmethod
    def _run_graphviz(prog: str, arguments: list[str], directory: str) -> bytes:
        default_program = prog in DEFAULT_PROGRAMS
        executable = prog + get_executable_extension() if default_program else prog
        try:
            stdout, stderr, code = _native.render(
                executable, arguments, directory, resolve_path=default_program
            )
        except OSError as error:
            if error.errno == errno.ENOENT:
                args = list(error.args)
                args[1] = f'"{prog}" not found in path.'
                raise OSError(*args)
            raise

        if code != 0:
            print(
                f'"{prog}" with args {arguments} returned code: {code}\n\n'
                f"stdout, stderr:\n {stdout}\n{stderr}\n"
            )
            raise AssertionError(f'"{prog}" with args {arguments} returned code: {code}')
        if stderr and _logger.isEnabledFor(logging.DEBUG):
            _logger.debug("Graphviz %s stderr: %s", prog, stderr.decode(errors="replace"))
        return stdout

    def write(
        self,
        path: str | bytes,
        prog: str | None = None,
        format: str = "raw",
        encoding: str | None = None,
    ) -> bool:
        """Writes a graph to a file.

        Given a filename 'path' it will open/create and truncate
        such file and write on it a representation of the graph
        defined by the dot object in the format specified by
        'format' and using the encoding specified by `encoding` for text.
        The format 'raw' is used to dump the string representation
        of the Dot object, without further processing.
        The output can be processed by any of graphviz tools, defined
        in 'prog', which defaults to 'dot'
        Returns True or False according to the success of the write
        operation.

        There's also the preferred possibility of using:

            write_'format'(path, prog='program')

        which are automatically defined for all the supported formats.
        [write_ps(), write_gif(), write_dia(), ...]

        The encoding is passed to `open` [1].

        [1] https://docs.python.org/3/library/functions.html#open
        """
        if prog is None:
            prog = self.prog
        if format == "raw":
            s = self.to_string()
            with open(path, mode="w", encoding=encoding) as f:
                f.write(s)
        else:
            s = self.create(prog, format, encoding=encoding)
            with open(path, mode="wb") as f:
                f.write(s)
        return True

    def create(
        self,
        prog: list[str] | tuple[str, ...] | str | None = None,
        format: str = "ps",
        encoding: str | None = None,
    ) -> bytes:
        """Creates and returns a binary image for the graph.

        create will write the graph to a tempworary dot file in the
        encoding specified by `encoding` and process it with the
        program given by 'prog' (which defaults to 'twopi'), reading
        the binary image output and return it as `bytes`.

        There's also the preferred possibility of using:

            create_'format'(prog='program')

        which are automatically defined for all the supported formats,
        for example:

          - `create_ps()`
          - `create_gif()`
          - `create_dia()`

        If 'prog' is a list, instead of a string,
        then the fist item is expected to be the program name,
        followed by any optional command-line arguments for it:

            [ 'twopi', '-Tdot', '-s10' ]


        @param prog: either:

          - name of GraphViz executable that
            can be found in the `$PATH`, or

          - absolute path to GraphViz executable.

          If you have added GraphViz to the `$PATH` and
          use its executables as installed
          (without renaming any of them)
          then their names are:

            - `'dot'`
            - `'twopi'`
            - `'neato'`
            - `'circo'`
            - `'fdp'`
            - `'sfdp'`

          On Windows, these have the notorious ".exe" extension that,
          only for the above strings, will be added automatically.

          The `$PATH` is inherited from `os.env['PATH']` and
          passed to `subprocess.Popen` using the `env` argument.

          If you haven't added GraphViz to your `$PATH` on Windows,
          then you may want to give the absolute path to the
          executable (for example, to `dot.exe`) in `prog`.
        """
        executable, options = self._graphviz_program(prog)
        with tempfile.TemporaryDirectory() as tmp_dir:
            source = self._prepare_graphviz_input(tmp_dir, encoding)
            return self._run_graphviz(executable, [f"-T{format}", *options, source], tmp_dir)

    def create_many(
        self,
        formats: Sequence[str],
        prog: list[str] | tuple[str, ...] | str | None = None,
        encoding: str | None = None,
    ) -> dict[str, bytes]:
        """Render several formats with one Graphviz invocation.

        Return one byte string per distinct format, in request order. An
        empty sequence returns an empty dictionary. The formats are passed
        to Graphviz as `-T` values, including renderer selectors such as
        `svg:cairo`. Use `prog` for layout and attribute options. This
        method manages the format and output options itself.
        """
        if isinstance(formats, str):
            raise TypeError("formats must be a sequence of format strings")
        requested = tuple(formats)
        if any(not isinstance(format_name, str) for format_name in requested):
            raise TypeError("formats must contain only strings")
        if any(not format_name for format_name in requested):
            raise ValueError("format names must be non-empty")
        if not requested:
            return {}

        executable, options = self._graphviz_program(prog)
        if any(option.startswith(("-T", "-o", "-O")) for option in options):
            raise ValueError("create_many manages Graphviz -T, -o, and -O options")
        with tempfile.TemporaryDirectory() as tmp_dir:
            source = self._prepare_graphviz_input(tmp_dir, encoding)
            output_dir = tempfile.mkdtemp(dir=tmp_dir)
            paths = {
                format_name: os.path.join(output_dir, str(index))
                for index, format_name in enumerate(dict.fromkeys(requested))
            }
            arguments = []
            for format_name, path in paths.items():
                arguments.extend((f"-T{format_name}", "-o", path))
            self._run_graphviz(executable, [*arguments, *options, source], tmp_dir)

            outputs = {}
            for format_name, path in paths.items():
                try:
                    with open(path, "rb") as output:
                        outputs[format_name] = output.read()
                except FileNotFoundError as error:
                    raise RuntimeError(
                        f'Graphviz did not produce output for "{format_name}".'
                    ) from error
            return outputs


__generate_format_methods(Dot)


_SIMPLIFY_HOOKS = {
    Edge: (
        "__hash__", "__eq__", "_get_endpoint", "get_source", "get_destination",
        "get_top_graph_type", "get_parent_graph", "parse_node_ref", "to_string",
        "get_indent", "attrs_string", "formatted_attr_list", "_format_attr",
    ),
    Node: ("to_string", "get_indent", "attrs_string", "formatted_attr_list", "_format_attr"),
    Subgraph: (
        "to_string", "get_indent", "formatted_attr_list", "_format_attr",
        "get_strict", "get_parent_graph", "get_simplify", "get_suppress_disconnected",
    ),
}
_DEFAULT_SIMPLIFY_HOOKS = {
    cls: {name: getattr(cls, name) for name in names}
    for cls, names in _SIMPLIFY_HOOKS.items()
}


def _uses_default_simplify_hooks() -> bool:
    return all(
        globals()[cls.__name__] is cls
        and all(getattr(cls, name) is method for name, method in methods.items())
        for cls, methods in _DEFAULT_SIMPLIFY_HOOKS.items()
    )


# Type alias for forward-referenced type
EdgeDefinition = Union[EdgeEndpoint, Node, Subgraph, Cluster]
