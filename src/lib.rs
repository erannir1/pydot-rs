use pyo3::prelude::*;

mod matrix;
mod model;
mod parser;
mod quote;
mod render;

#[pymodule]
fn _native(module: &Bound<'_, PyModule>) -> PyResult<()> {
    module.add_function(wrap_pyfunction!(parser::parse, module)?)?;
    module.add_function(wrap_pyfunction!(parser::html_fragment, module)?)?;
    module.add_function(wrap_pyfunction!(parser::attr_fragment, module)?)?;
    module.add_function(wrap_pyfunction!(model::node_text, module)?)?;
    module.add_function(wrap_pyfunction!(model::edge_text, module)?)?;
    module.add_function(wrap_pyfunction!(model::graph_text, module)?)?;
    module.add_function(wrap_pyfunction!(model::node_ref, module)?)?;
    module.add_function(wrap_pyfunction!(model::insert_child, module)?)?;
    module.add_function(wrap_pyfunction!(model::insert_edge_record, module)?)?;
    module.add_function(wrap_pyfunction!(model::remove_child, module)?)?;
    module.add_function(wrap_pyfunction!(model::next_sequence, module)?)?;
    module.add_function(wrap_pyfunction!(model::list_children, module)?)?;
    module.add_function(wrap_pyfunction!(model::lookup_children, module)?)?;
    module.add_function(wrap_pyfunction!(model::set_parent, module)?)?;
    module.add_function(wrap_pyfunction!(quote::make_quoted, module)?)?;
    module.add_function(wrap_pyfunction!(quote::any_needs_quotes, module)?)?;
    module.add_function(wrap_pyfunction!(quote::id_needs_quotes, module)?)?;
    module.add_function(wrap_pyfunction!(quote::quote_id, module)?)?;
    module.add_function(wrap_pyfunction!(quote::quote_attr, module)?)?;
    module.add_function(wrap_pyfunction!(matrix::build_from_edges, module)?)?;
    module.add_function(wrap_pyfunction!(matrix::build_from_adjacency, module)?)?;
    module.add_function(wrap_pyfunction!(matrix::build_from_incidence, module)?)?;
    module.add_function(wrap_pyfunction!(render::render, module)?)
}
