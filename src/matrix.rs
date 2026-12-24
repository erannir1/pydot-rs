use pyo3::prelude::*;
use pyo3::types::PyList;

type Pairs = Vec<(String, String)>;

#[pyfunction]
pub fn edge_pairs(edges: &Bound<'_, PyAny>, prefix: &str) -> PyResult<Pairs> {
    edges
        .try_iter()?
        .map(|edge| {
            let edge = edge?;
            Ok((
                format!("{prefix}{}", edge.get_item(0)?.str()?),
                format!("{prefix}{}", edge.get_item(1)?.str()?),
            ))
        })
        .collect()
}

#[pyfunction]
pub fn adjacency_pairs(matrix: &Bound<'_, PyAny>, prefix: &str, directed: bool) -> PyResult<Pairs> {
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
    Ok(edges)
}

#[pyfunction]
pub fn incidence_pairs(matrix: &Bound<'_, PyAny>, prefix: &str) -> PyResult<Pairs> {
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
    Ok(edges)
}
