use pyo3::prelude::*;
use pyo3::types::PyList;

use crate::model::insert_edge_pairs;

type Pairs = Vec<(String, String)>;

#[pyfunction]
pub fn build_from_edges<'py>(
    graph: &Bound<'py, PyAny>,
    edges: &Bound<'py, PyAny>,
    prefix: &str,
) -> PyResult<()> {
    let pairs = edges
        .try_iter()?
        .map(|edge| {
            let edge = edge?;
            Ok((
                format!("{prefix}{}", edge.get_item(0)?.str()?),
                format!("{prefix}{}", edge.get_item(1)?.str()?),
            ))
        })
        .collect::<PyResult<Pairs>>()?;
    insert_edge_pairs(graph, pairs)
}

#[pyfunction]
pub fn build_from_adjacency<'py>(
    graph: &Bound<'py, PyAny>,
    matrix: &Bound<'py, PyAny>,
    prefix: &str,
    directed: bool,
) -> PyResult<()> {
    let mut edges = Vec::new();
    for (origin, row) in matrix.try_iter()?.enumerate() {
        let row = row?;
        let skip = if directed {
            0
        } else {
            matrix.call_method1("index", (&row,))?.extract::<usize>()?
        };
        for (dest, value) in row.try_iter()?.enumerate().skip(skip) {
            if value?.is_truthy()? {
                edges.push((
                    format!("{prefix}{}", origin + 1),
                    format!("{prefix}{}", dest + 1),
                ));
            }
        }
    }
    insert_edge_pairs(graph, edges)
}

#[pyfunction]
pub fn build_from_incidence<'py>(
    graph: &Bound<'py, PyAny>,
    matrix: &Bound<'py, PyAny>,
    prefix: &str,
) -> PyResult<()> {
    let py = matrix.py();
    let absolute = py.import("builtins")?.getattr("abs")?;
    let mut edges = Vec::new();
    for row in matrix.try_iter()? {
        let nodes = PyList::empty(py);
        for (column, node) in row?.try_iter()?.enumerate() {
            let node = node?;
            if node.is_truthy()? {
                let position = (column + 1).into_pyobject(py)?;
                nodes.append(position.as_any().mul(node)?)?;
            }
        }
        if nodes.len() == 2 {
            nodes.sort()?;
            edges.push((
                format!("{prefix}{}", absolute.call1((nodes.get_item(0)?,))?.str()?),
                format!("{prefix}{}", nodes.get_item(1)?.str()?),
            ));
        }
    }
    insert_edge_pairs(graph, edges)
}
