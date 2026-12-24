use pyo3::exceptions::{PyOverflowError, PyRecursionError};
use pyo3::prelude::*;
use pyo3::types::{PyAny, PyDict, PyList, PySet, PyString, PyTuple};
use std::borrow::Cow;

use crate::quote::{quote_attr, quoted_id};

#[pyfunction]
pub fn node_ref(value: &str) -> String {
    formatted_node_ref(value).into_owned()
}

fn formatted_node_ref(value: &str) -> Cow<'_, str> {
    if value.starts_with('"') && value.ends_with('"') {
        return Cow::Borrowed(value);
    }
    if let Some(port) = value.rfind(':').filter(|&port| port > 0) {
        if value.starts_with('"') && value.as_bytes()[port - 1] == b'"' {
            return Cow::Borrowed(value);
        }
        let mut text = quoted_id(&value[..port]).into_owned();
        text.push(':');
        text.push_str(&quoted_id(&value[port + 1..]));
        return Cow::Owned(text);
    }
    quoted_id(value)
}

#[pyfunction]
pub fn insert_edge_record<'py>(
    children: &Bound<'py, PyDict>,
    key: &Bound<'py, PyAny>,
    state: &Bound<'py, PyAny>,
) -> PyResult<()> {
    if let Some(entries) = children.get_item(key)? {
        entries.cast::<PyList>()?.append(state)
    } else {
        children.set_item(key, PyList::new(children.py(), [state])?)
    }
}

pub(crate) fn edge_record<'py>(
    points: &Bound<'py, PyTuple>,
    attrs: &Bound<'py, PyDict>,
    parent: &Bound<'py, PyAny>,
    sequence: usize,
) -> PyResult<Bound<'py, PyDict>> {
    let py = parent.py();
    let state = PyDict::new(py);
    state.set_item(pyo3::intern!(py, "points"), points)?;
    state.set_item(pyo3::intern!(py, "attributes"), attrs)?;
    state.set_item(pyo3::intern!(py, "type"), pyo3::intern!(py, "edge"))?;
    state.set_item(pyo3::intern!(py, "parent_graph"), parent)?;
    state.set_item(pyo3::intern!(py, "sequence"), sequence)?;
    Ok(state)
}

pub(crate) fn insert_edge_pairs<'py>(
    graph: &Bound<'py, PyAny>,
    pairs: Vec<(String, String)>,
) -> PyResult<()> {
    let py = graph.py();
    let state = graph.getattr(pyo3::intern!(py, "obj_dict"))?;
    let children = state
        .get_item(pyo3::intern!(py, "edges"))?
        .cast_into::<PyDict>()?;
    let sequence_key = pyo3::intern!(py, "current_child_sequence");
    let first = state.get_item(sequence_key)?.extract::<usize>()?;
    let count = pairs.len();
    for (offset, (source, destination)) in pairs.into_iter().enumerate() {
        let points = PyTuple::new(py, [source, destination])?;
        let record = edge_record(&points, &PyDict::new(py), graph, first + offset)?;
        insert_edge_record(&children, points.as_any(), record.as_any())?;
    }
    state.set_item(sequence_key, first + count)
}

#[pyfunction]
pub fn insert_child<'py>(
    graph: &Bound<'py, PyAny>,
    group: &str,
    key: &Bound<'py, PyAny>,
    child: &Bound<'py, PyAny>,
) -> PyResult<()> {
    let dict = graph.getattr("obj_dict")?;
    let children = dict.get_item(group)?.cast_into::<PyDict>()?;
    let state = child.getattr("obj_dict")?;
    let existing = children
        .get_item(key)?
        .filter(|entries| group != "nodes" || entries.len().map_or(true, |count| count > 0));
    if let Some(entries) = &existing {
        entries.cast::<PyList>()?.append(&state)?;
    } else {
        children.set_item(key, PyList::new(graph.py(), [&state])?)?;
    }
    if group == "nodes" {
        if existing.is_none() || child.call_method0("get_parent_graph")?.is_none() {
            child.call_method1(
                "set_parent_graph",
                (graph.call_method0("get_parent_graph")?,),
            )?;
        }
        child.call_method1(
            "set_sequence",
            (graph.call_method0("get_next_sequence_number")?,),
        )?;
    } else {
        child.call_method1(
            "set_sequence",
            (graph.call_method0("get_next_sequence_number")?,),
        )?;
        child.call_method1(
            "set_parent_graph",
            (graph.call_method0("get_parent_graph")?,),
        )?;
    }
    Ok(())
}

#[pyfunction]
#[pyo3(signature = (children, key, index=None))]
pub fn remove_child(
    children: &Bound<'_, PyDict>,
    key: &Bound<'_, PyAny>,
    index: Option<&Bound<'_, PyAny>>,
) -> PyResult<bool> {
    let Some(bucket) = children.get_item(key)? else {
        return Ok(false);
    };
    if let Some(index) = index {
        if index.lt(bucket.len()?)? {
            bucket.del_item(index)?;
            return Ok(true);
        }
    }
    children.del_item(key)?;
    Ok(true)
}

#[pyfunction]
pub fn next_sequence(state: &Bound<'_, PyDict>) -> PyResult<i64> {
    let sequence_key = pyo3::intern!(state.py(), "current_child_sequence");
    let current = match state.get_item(sequence_key)? {
        Some(value) => value.extract::<i64>()?,
        None => 1,
    };
    let next = current
        .checked_add(1)
        .ok_or_else(|| PyOverflowError::new_err("Graph sequence limit reached."))?;
    state.set_item(sequence_key, next)?;
    Ok(current)
}

#[pyfunction]
pub fn set_parent<'py>(state: &Bound<'py, PyAny>, parent: &Bound<'py, PyAny>) -> PyResult<()> {
    let mut pending = vec![state.clone()];
    let mut visited = std::collections::HashSet::new();
    while let Some(graph) = pending.pop() {
        if !visited.insert(graph.as_ptr()) {
            continue;
        }
        graph.set_item("parent_graph", parent)?;
        for group in ["nodes", "edges", "subgraphs"] {
            let children = graph.get_item(group)?.cast_into::<PyDict>()?;
            for (_, entries) in children.iter() {
                for child in entries.try_iter()? {
                    let child = child?;
                    if group == "subgraphs" {
                        pending.push(child);
                    } else {
                        child.set_item("parent_graph", parent)?;
                    }
                }
            }
        }
    }
    Ok(())
}

#[pyfunction]
pub fn node_text(
    node: &Bound<'_, PyAny>,
    indent: &Bound<'_, PyAny>,
    level: usize,
) -> PyResult<String> {
    let state = node.getattr("obj_dict")?;
    let module = node.py().import("pydot_rust.core")?;
    let name = module
        .getattr("quote_id_if_necessary")?
        .call1((state.get_item("name")?, ("graph", "node", "edge")))?;
    let label = name.str()?;
    let label = label.to_str()?;
    let attrs = state.call_method1("get", ("attributes", PyDict::new(node.py())))?;
    if matches!(label, "graph" | "node" | "edge") && attrs.len()? == 0 {
        return Ok(String::new());
    }
    let padding = node
        .call_method1("get_indent", (indent, level))?
        .extract::<String>()?;
    let attrs = node
        .call_method1("attrs_string", (" ",))?
        .extract::<String>()?;
    Ok(format!("{padding}{label}{attrs};"))
}

#[pyfunction]
pub fn edge_text(
    edge: &Bound<'_, PyAny>,
    indent: &Bound<'_, PyAny>,
    level: usize,
) -> PyResult<String> {
    let module = edge.py().import("pydot_rust.core")?;
    let frozen_dict = module.getattr("FrozenDict")?;
    let subgraph = module.getattr("Subgraph")?;
    let keyword_args = PyDict::new(edge.py());
    let mut parts = Vec::with_capacity(2);
    for side in ["get_source", "get_destination"] {
        let endpoint = edge.call_method0(side)?;
        let endpoint = edge.call_method1("parse_node_ref", (endpoint,))?;
        let text = if endpoint.is_instance(&frozen_dict)? {
            if endpoint.get_type().is(&frozen_dict) {
                let state = endpoint.cast::<PyDict>()?;
                if let Some(parent) = state.get_item("parent_graph")? {
                    if let Some(writer) = PlainWriter::new(parent, module.as_any(), indent)
                        .ok()
                        .flatten()
                    {
                        if let Some(text) = writer.subgraph(&endpoint, level, true) {
                            parts.push(text);
                            continue;
                        }
                    }
                }
            }
            keyword_args.set_item("obj_dict", &endpoint)?;
            subgraph
                .call((), Some(&keyword_args))?
                .call_method1("to_string", (indent, level, true))?
                .extract::<String>()?
        } else {
            endpoint.str()?.to_str()?.to_owned()
        };
        parts.push(text);
    }
    let direction = edge
        .call_method0("get_top_graph_type")?
        .extract::<String>()?;
    let operator = if direction == "digraph" { "->" } else { "--" };
    let padding = edge
        .call_method1("get_indent", (indent, level))?
        .extract::<String>()?;
    let attrs = edge
        .call_method1("attrs_string", (" ",))?
        .extract::<String>()?;
    Ok(format!(
        "{padding}{} {operator} {}{attrs};",
        parts[0], parts[1]
    ))
}

fn record_dict<'a, 'py>(
    value: &'a Bound<'py, PyAny>,
    frozen_dict: Option<&Bound<'py, PyAny>>,
) -> Option<&'a Bound<'py, PyDict>> {
    if let Ok(dict) = value.cast_exact::<PyDict>() {
        Some(dict)
    } else if frozen_dict.is_some_and(|frozen| value.get_type().is(frozen)) {
        value.cast::<PyDict>().ok()
    } else {
        None
    }
}

fn write_plain_attr(
    text: &mut String,
    key: &Bound<'_, PyAny>,
    value: &Bound<'_, PyAny>,
) -> Option<()> {
    text.push_str(key.cast_exact::<PyString>().ok()?.to_str().ok()?);
    if !value.is_none() {
        let value = value.cast_exact::<PyString>().ok()?.to_str().ok()?;
        text.push('=');
        text.push_str(&quote_attr(value.to_owned()));
    }
    Some(())
}

fn plain_attributes<'py>(
    state: &Bound<'py, PyDict>,
    frozen_dict: Option<&Bound<'py, PyAny>>,
) -> Option<String> {
    let attrs = state
        .get_item(pyo3::intern!(state.py(), "attributes"))
        .ok()??;
    let attrs = record_dict(&attrs, frozen_dict)?;
    let mut rendered_attrs = String::new();
    for (key, value) in attrs.iter() {
        if !rendered_attrs.is_empty() {
            rendered_attrs.push_str(", ");
        } else {
            rendered_attrs.push_str(" [");
        }
        write_plain_attr(&mut rendered_attrs, &key, &value)?;
    }
    if !rendered_attrs.is_empty() {
        rendered_attrs.push(']');
    }
    Some(rendered_attrs)
}

// Write ordinary records directly from their dictionaries. Leave the output
// untouched for values that require the Python compatibility methods.
fn write_plain_node<'py>(
    text: &mut String,
    obj: &Bound<'py, PyAny>,
    padding: &str,
    frozen_dict: Option<&Bound<'py, PyAny>>,
) -> Option<()> {
    let state = record_dict(obj, frozen_dict)?;
    let name = state.get_item(pyo3::intern!(obj.py(), "name")).ok()??;
    let name = name.cast_exact::<PyString>().ok()?.to_str().ok()?;
    let attrs = plain_attributes(state, frozen_dict)?;
    let default = ["graph", "node", "edge"];
    if !attrs.is_empty() || !default.contains(&name) {
        text.push_str(padding);
        if default.iter().any(|key| key.eq_ignore_ascii_case(name)) {
            text.push_str(name);
        } else {
            text.push_str(&quoted_id(name));
        }
        text.push_str(&attrs);
        text.push(';');
    }
    text.push('\n');
    Some(())
}

fn plain_indent(indent: &Bound<'_, PyAny>) -> bool {
    indent.is_exact_instance_of::<PyString>()
        || indent.is_exact_instance_of::<pyo3::types::PyInt>()
        || indent.is_exact_instance_of::<pyo3::types::PyFloat>()
        || indent.is_exact_instance_of::<pyo3::types::PyBool>()
}

fn builtin_graph(graph: &Bound<'_, PyAny>, classes: &Bound<'_, PyAny>) -> PyResult<bool> {
    let kind = graph.get_type();
    for name in ["Dot", "Graph", "Subgraph", "Cluster"] {
        if kind.is(&classes.getattr(name)?) {
            return Ok(true);
        }
    }
    Ok(false)
}

fn ordered_children<'py>(
    state: &Bound<'py, PyAny>,
    endpoints: Option<&Bound<'py, PySet>>,
) -> PyResult<Vec<(i64, Bound<'py, PyAny>)>> {
    let mut children = Vec::new();
    let sequence_key = pyo3::intern!(state.py(), "sequence");
    for group in ["edges", "nodes", "subgraphs"] {
        let buckets = state.get_item(group)?.cast_into::<PyDict>()?;
        for (_, entries) in buckets.iter() {
            for obj in entries.try_iter()? {
                let obj = obj?;
                if let Some(endpoints) = endpoints.filter(|_| group == "edges") {
                    for point in obj.get_item("points")?.try_iter()? {
                        endpoints.add(point?)?;
                    }
                }
                children.push((obj.get_item(sequence_key)?.extract::<i64>()?, obj));
            }
        }
    }
    children.sort_by_key(|(sequence, _)| *sequence);
    Ok(children)
}

struct PlainWriter<'py> {
    parent: Bound<'py, PyAny>,
    frozen_dict: Bound<'py, PyAny>,
    indent: String,
    operator: &'static str,
}

impl<'py> PlainWriter<'py> {
    fn new(
        parent: Bound<'py, PyAny>,
        classes: &Bound<'py, PyAny>,
        indent: &Bound<'py, PyAny>,
    ) -> PyResult<Option<Self>> {
        if !plain_indent(indent)
            || !builtin_graph(&parent, classes)?
            || !parent.call_method0("get_parent_graph")?.is(&parent)
        {
            return Ok(None);
        }
        let state = parent.getattr("obj_dict")?;
        let Ok(state) = state.cast_exact::<PyDict>() else {
            return Ok(None);
        };
        let Some(kind) = state.get_item("type")? else {
            return Ok(None);
        };
        let Ok(kind) = kind.cast_exact::<PyString>() else {
            return Ok(None);
        };
        let Ok(kind) = kind.to_str() else {
            return Ok(None);
        };
        let operator = if kind == "digraph" { " -> " } else { " -- " };
        let frozen_dict = classes.getattr("FrozenDict")?;
        let indent = classes
            .getattr("Edge")?
            .call_method1("get_indent", (indent, 1))?
            .extract()?;
        Ok(Some(Self {
            parent,
            frozen_dict,
            indent,
            operator,
        }))
    }

    fn endpoint<'a>(&self, value: &'a Bound<'py, PyAny>, level: usize) -> Option<Cow<'a, str>> {
        if let Ok(value) = value.cast_exact::<PyString>() {
            return Some(formatted_node_ref(value.to_str().ok()?));
        }
        if value.get_type().is(&self.frozen_dict) {
            return self.subgraph(value, level, true).map(Cow::Owned);
        }
        None
    }

    fn edge(
        &self,
        text: &mut String,
        obj: &Bound<'py, PyAny>,
        padding: &str,
        level: usize,
    ) -> Option<()> {
        let py = obj.py();
        let state = record_dict(obj, Some(&self.frozen_dict))?;
        if !state
            .get_item(pyo3::intern!(py, "parent_graph"))
            .ok()??
            .is(&self.parent)
        {
            return None;
        }
        let points = state.get_item(pyo3::intern!(py, "points")).ok()??;
        let points = points.cast_exact::<PyTuple>().ok()?;
        let source = points.get_item(0).ok()?;
        let destination = points.get_item(1).ok()?;
        let source = self.endpoint(&source, level)?;
        let destination = self.endpoint(&destination, level)?;
        let attrs = plain_attributes(state, Some(&self.frozen_dict))?;
        text.push_str(padding);
        text.push_str(&source);
        text.push_str(self.operator);
        text.push_str(&destination);
        text.push_str(&attrs);
        text.push_str(";\n");
        Some(())
    }

    // An entire ordinary subgraph can be written without creating a Python
    // wrapper. The caller falls back if any child needs compatibility hooks.
    fn subgraph(&self, state: &Bound<'py, PyAny>, level: usize, inline: bool) -> Option<String> {
        if level > 128 {
            return None;
        }
        let frozen = Some(&self.frozen_dict);
        let dict = record_dict(state, frozen)?;
        let kind = dict.get_item("type").ok()??;
        if kind.cast_exact::<PyString>().ok()?.to_str().ok()? != "subgraph"
            || !dict.get_item("parent_graph").ok()??.is(&self.parent)
        {
            return None;
        }
        for key in ["simplify", "suppress_disconnected"] {
            if let Some(value) = dict.get_item(key).ok()? {
                if !value.is_exact_instance_of::<pyo3::types::PyBool>() || value.is_truthy().ok()? {
                    return None;
                }
            }
        }
        let padding = self.indent.repeat(level);
        let child_padding = self.indent.repeat(level + 1);
        let mut text = String::new();
        if !inline {
            text.push_str(&padding);
        }
        let show_keyword = match dict.get_item("show_keyword").ok()? {
            Some(value) if value.is_exact_instance_of::<pyo3::types::PyBool>() => {
                value.is_truthy().ok()?
            }
            Some(_) => return None,
            None => true,
        };
        if show_keyword {
            text.push_str("subgraph ");
            if let Some(name) = dict.get_item("name").ok()? {
                let name = name.cast_exact::<PyString>().ok()?.to_str().ok()?;
                if !name.is_empty() {
                    text.push_str(&quoted_id(name));
                    text.push(' ');
                }
            }
        }
        text.push_str("{\n");
        let attrs = dict.get_item("attributes").ok()??;
        for (key, value) in record_dict(&attrs, frozen)?.iter() {
            text.push_str(&child_padding);
            write_plain_attr(&mut text, &key, &value)?;
            text.push_str(";\n");
        }
        for (_, child) in ordered_children(state, None).ok()? {
            let kind = child.get_item(pyo3::intern!(state.py(), "type")).ok()?;
            match kind.cast_exact::<PyString>().ok()?.to_str().ok()? {
                "node" => write_plain_node(&mut text, &child, &child_padding, frozen)?,
                "edge" => self.edge(&mut text, &child, &child_padding, level + 1)?,
                "subgraph" => text.push_str(&self.subgraph(&child, level + 1, false)?),
                _ => return None,
            }
        }
        text.push_str(&padding);
        text.push('}');
        if !inline {
            text.push('\n');
        }
        Some(text)
    }
}

#[pyfunction]
pub fn graph_text(
    graph: &Bound<'_, PyAny>,
    indent: &Bound<'_, PyAny>,
    level: usize,
    inline: bool,
) -> PyResult<String> {
    if level > 128 {
        return Err(PyRecursionError::new_err(
            "Graph serialization depth limit exceeded.",
        ));
    }
    let py = graph.py();
    let state = graph.getattr("obj_dict")?;
    let classes = py.import("pydot_rust.core")?;
    let node = classes.getattr("Node")?;
    let edge = classes.getattr("Edge")?;
    let subgraph = classes.getattr("Subgraph")?;
    let kwargs = PyDict::new(py);

    let padding = graph
        .call_method1("get_indent", (indent, level))?
        .extract::<String>()?;
    let child_padding = graph
        .call_method1("get_indent", (indent, level + 1))?
        .extract::<String>()?;
    let mut text = if inline {
        String::new()
    } else {
        padding.clone()
    };
    let parent = graph.call_method0("get_parent_graph")?;
    if graph.eq(&parent)? && graph.call_method0("get_strict")?.is_truthy()? {
        text.push_str("strict ");
    }
    let kind = state.get_item("type")?.extract::<String>()?;
    if kind != "subgraph"
        || state
            .call_method1("get", ("show_keyword", true))?
            .is_truthy()?
    {
        text.push_str(&kind);
        text.push(' ');
        let name = state.call_method1("get", ("name",))?;
        if name.is_truthy()? {
            let quoted = classes.getattr("quote_id_if_necessary")?.call1((name,))?;
            text.push_str(quoted.str()?.to_str()?);
            text.push(' ');
        }
    }
    text.push_str("{\n");
    for attr in graph.call_method0("formatted_attr_list")?.try_iter()? {
        text.push_str(&child_padding);
        text.push_str(attr?.extract::<String>()?.as_str());
        text.push_str(";\n");
    }

    let suppress = graph
        .call_method0("get_suppress_disconnected")?
        .is_truthy()?;
    let simplify = graph.call_method0("get_simplify")?.is_truthy()?;
    let plain_indent = plain_indent(indent);
    let writer = if plain_indent
        && !simplify
        && (parent.is(graph) || builtin_graph(graph, classes.as_any())?)
    {
        PlainWriter::new(parent, classes.as_any(), indent)?
    } else {
        None
    };
    let edge_padding = writer
        .as_ref()
        .map(|writer| writer.indent.repeat(level + 1));
    let endpoints = PySet::empty(py)?;
    let seen_edges = PySet::empty(py)?;
    let children = ordered_children(&state, suppress.then_some(&endpoints))?;
    let mut node_padding = None;

    for (_, obj) in children {
        let child_type = obj.get_item(pyo3::intern!(py, "type"))?;
        let kind = child_type.cast::<PyString>()?.to_str()?;
        if let Some((writer, padding)) = writer.as_ref().zip(edge_padding.as_ref()) {
            if kind == "edge" && writer.edge(&mut text, &obj, padding, level + 1).is_some() {
                continue;
            }
            if kind == "subgraph" {
                if let Some(rendered) = writer.subgraph(&obj, level + 1, false) {
                    text.push_str(&rendered);
                    continue;
                }
            }
        }
        if kind == "node" && plain_indent && !suppress {
            if node_padding.is_none() {
                node_padding = Some(
                    node.call_method1("get_indent", (indent, level + 1))?
                        .extract::<String>()?,
                );
            }
            if let Some(padding) = &node_padding {
                if write_plain_node(&mut text, &obj, padding, None).is_some() {
                    continue;
                }
            }
        }
        kwargs.set_item("obj_dict", obj)?;
        let class = match kind {
            "node" => &node,
            "edge" => &edge,
            _ => &subgraph,
        };
        let child = class.call((), Some(&kwargs))?;
        if kind == "node" && suppress && !endpoints.contains(child.call_method0("get_name")?)? {
            continue;
        }
        if kind == "edge" && simplify {
            if seen_edges.contains(&child)? {
                continue;
            }
            seen_edges.add(&child)?;
        }
        text.push_str(
            child
                .call_method1("to_string", (indent, level + 1))?
                .extract::<String>()?
                .as_str(),
        );
        if matches!(kind, "edge" | "node") {
            text.push('\n');
        }
    }
    text.push_str(&padding);
    text.push('}');
    if !inline {
        text.push('\n');
    }
    Ok(text)
}

#[pyfunction]
pub fn list_children<'py>(children: &Bound<'py, PyDict>) -> PyResult<Bound<'py, PyList>> {
    let all = PyList::empty(children.py());
    for (_, group) in children.iter() {
        for child in group.try_iter()? {
            all.append(child?)?;
        }
    }
    Ok(all)
}

#[pyfunction]
#[pyo3(signature = (children, key, reverse=None))]
pub fn lookup_children<'py>(
    children: &Bound<'py, PyDict>,
    key: &Bound<'py, PyAny>,
    reverse: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyList>> {
    let matched = match (children.get_item(key)?, reverse) {
        (Some(group), _) => Some(group),
        (None, Some(reverse)) => children.get_item(reverse)?,
        (None, None) => None,
    };
    let result = PyList::empty(children.py());
    if let Some(group) = matched {
        for value in group.try_iter()? {
            result.append(value?)?;
        }
    }
    Ok(result)
}
