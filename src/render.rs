use pyo3::prelude::*;
use pyo3::types::PyBytes;
use std::{
    env,
    process::{Command, Stdio},
};

#[pyfunction]
pub fn render<'py>(
    py: Python<'py>,
    program: String,
    arguments: Vec<String>,
    working_dir: String,
) -> PyResult<(Bound<'py, PyBytes>, Bound<'py, PyBytes>, i32)> {
    let output = py.detach(move || {
        let mut command = Command::new(program);
        command
            .args(arguments)
            .current_dir(working_dir)
            .env_clear()
            .stdin(Stdio::null());
        for key in ["PATH", "LD_LIBRARY_PATH", "SYSTEMROOT"] {
            if let Some(value) = env::var_os(key) {
                command.env(key, value);
            }
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            command.creation_flags(0x0800_0000);
        }
        command.output()
    })?;

    #[cfg(unix)]
    let code = {
        use std::os::unix::process::ExitStatusExt;
        output
            .status
            .code()
            .or_else(|| output.status.signal().map(|signal| -signal))
    };
    #[cfg(not(unix))]
    let code = output.status.code();
    Ok((
        PyBytes::new(py, &output.stdout),
        PyBytes::new(py, &output.stderr),
        code.unwrap_or(-1),
    ))
}
