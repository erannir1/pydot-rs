use graphviz_rust::dot_structures::{Attribute, EdgeTy, Graph, Id, NodeId, Stmt, Vertex};
use pyo3::prelude::*;

type Attributes = Vec<(String, String)>;
type Element = (String, Option<String>, Attributes);
type DotGraph = (String, String, Attributes, Vec<Element>);

// Keep the native path to one flat graph and DOT tokens with straightforward
// pydot equivalents. The Python parser handles all other inputs.
fn graph_kind(source: &str) -> Option<&'static str> {
    let source = source.trim_matches(|c: char| c.is_ascii_whitespace());
    let kind = match source.split_ascii_whitespace().next()? {
        "graph" => "graph",
        "digraph" => "digraph",
        _ => return None,
    };
    if !source.ends_with('}') {
        return None;
    }

    let mut quoted = false;
    let mut braces = 0;
    let mut bytes = source.bytes().peekable();
    while let Some(byte) = bytes.next() {
        match byte {
            b'"' => quoted = !quoted,
            b'\\' | 0..=8 | 11..=12 | 14..=31 | 127..=255 => return None,
            b'\n' | b'\r' if quoted => return None,
            _ if quoted => {}
            b'{' | b'}' => braces += 1,
            b'-' => {
                let expected = if kind == "digraph" { b'>' } else { b'-' };
                if bytes.next() != Some(expected) {
                    return None;
                }
            }
            b'0'..=b'9'
            | b'a'..=b'z'
            | b'A'..=b'Z'
            | b'_'
            | b'['
            | b']'
            | b'='
            | b','
            | b';'
            | b' '
            | b'\t'
            | b'\r'
            | b'\n' => {}
            _ => return None,
        }
    }
    (!quoted && braces == 2).then_some(kind)
}

fn raw_id(id: Id) -> Option<String> {
    match id {
        Id::Plain(value) | Id::Escaped(value) => Some(value),
        Id::Anonymous(_) | Id::Html(_) => None,
    }
}

fn attributes(values: Vec<Attribute>) -> Option<Attributes> {
    values
        .into_iter()
        .map(|Attribute(key, value)| Some((raw_id(key)?, raw_id(value)?)))
        .collect()
}

fn node_id(NodeId(id, port): NodeId) -> Option<String> {
    if port.is_some() {
        return None;
    }
    raw_id(id)
}

fn vertex_id(vertex: Vertex) -> Option<String> {
    match vertex {
        Vertex::N(id) => node_id(id),
        Vertex::S(_) => None,
    }
}

fn parse_graph(source: &str) -> Option<DotGraph> {
    let kind = graph_kind(source)?;
    let (id, statements) = match graphviz_rust::parse(source).ok()? {
        Graph::Graph {
            id,
            strict: false,
            stmts,
        } if kind == "graph" => (id, stmts),
        Graph::DiGraph {
            id,
            strict: false,
            stmts,
        } if kind == "digraph" => (id, stmts),
        _ => return None,
    };
    let mut graph_attrs = Vec::new();
    let mut elements = Vec::new();
    for statement in statements {
        match statement {
            Stmt::Node(node) => {
                elements.push((node_id(node.id)?, None, attributes(node.attributes)?))
            }
            Stmt::Edge(edge) => {
                // Leave chained edges on the reference parser for the first release.
                let EdgeTy::Pair(start, end) = edge.ty else {
                    return None;
                };
                elements.push((
                    vertex_id(start)?,
                    Some(vertex_id(end)?),
                    attributes(edge.attributes)?,
                ));
            }
            Stmt::Attribute(Attribute(key, value)) => {
                graph_attrs.push((raw_id(key)?, raw_id(value)?))
            }
            Stmt::GAttribute(_) | Stmt::Subgraph(_) => return None,
        }
    }
    Some((raw_id(id)?, kind.to_owned(), graph_attrs, elements))
}

#[pyfunction]
fn parse(py: Python<'_>, source: String) -> Option<DotGraph> {
    py.detach(|| parse_graph(&source))
}

#[pymodule]
fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(parse, module)?)
}
