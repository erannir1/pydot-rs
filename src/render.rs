#[cfg(unix)]
use pyo3::exceptions::PyOSError;
use pyo3::prelude::*;
use pyo3::types::PyBytes;
use std::{
    env,
    ffi::OsStr,
    process::{Command, Stdio},
};

#[cfg(all(target_os = "linux", target_env = "gnu"))]
fn find_program(program: &str, path: &OsStr) -> Option<std::path::PathBuf> {
    for directory in env::split_paths(path) {
        // Relative PATH entries are resolved in the child's working directory.
        if !directory.is_absolute() {
            return None;
        }
        let executable = directory.join(program);
        match executable.metadata() {
            Ok(metadata) if metadata.is_file() => return Some(executable),
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => {}
            _ => return None,
        }
    }
    None
}

#[pyfunction]
#[pyo3(signature = (program, arguments, working_dir, *, resolve_path=false))]
pub fn render<'py>(
    py: Python<'py>,
    program: String,
    arguments: Vec<String>,
    working_dir: String,
    resolve_path: bool,
) -> PyResult<(Bound<'py, PyBytes>, Bound<'py, PyBytes>, i32)> {
    let result = py.detach(move || {
        let keys = ["PATH", "LD_LIBRARY_PATH", "SYSTEMROOT"];
        let inherited = keys.map(env::var_os);
        let spawn = |executable: &OsStr| {
            let mut command = Command::new(executable);
            command
                .args(&arguments)
                .current_dir(&working_dir)
                .env_clear()
                .stdin(Stdio::null())
                .stdout(Stdio::piped())
                .stderr(Stdio::piped())
                .envs(
                    keys.into_iter()
                        .zip(&inherited)
                        .filter_map(|(key, value)| value.as_ref().map(|value| (key, value))),
                );
            #[cfg(all(target_os = "linux", target_env = "gnu"))]
            {
                use std::os::unix::process::CommandExt;
                command.arg0(&program);
            }
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                command.creation_flags(0x0800_0000);
            }
            command.spawn()
        };
        #[cfg(all(target_os = "linux", target_env = "gnu"))]
        if resolve_path {
            // An explicit executable lets Rust use posix_spawn even when the
            // command has a child working directory and a filtered PATH.
            if let Some(executable) = inherited[0]
                .as_deref()
                .and_then(|path| find_program(&program, path))
            {
                if let Ok(child) = spawn(executable.as_os_str()) {
                    return child.wait_with_output();
                }
            }
        }
        let _ = resolve_path;
        spawn(OsStr::new(&program))?.wait_with_output()
    });
    let output = result.map_err(|error| {
        #[cfg(unix)]
        if let Some(code) = error.raw_os_error() {
            return PyOSError::new_err((code, error.to_string()));
        }
        PyErr::from(error)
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
