# Contributing

## Set up a development environment

You'll need Python 3.9 or later, stable Rust with `rustfmt`, a C linker, and
Graphviz on your PATH for rendering tests. Create and activate a virtual
environment, then run:

```bash
python -m pip install "maturin>=1.9,<2" ".[test]"
maturin develop --locked
python -m unittest discover -s tests -v
cargo fmt --all --check
```

The Python API is in `python/pydot_rust/`, the Rust extension in `src/`, and
regression tests in `tests/`. Rerun `maturin develop --locked` after changing
native code.

## Test a PyDOT compatibility case

Put a minimal failing example in a regression test. Record the behavior of
PyDOT 4.0.1 and pydot-rs. When PyDOT's behavior conflicts with Graphviz's DOT
syntax, check the relevant syntax or the output of Graphviz, and describe the
intentional difference in [COMPATIBILITY.md](COMPATIBILITY.md).

GitHub Actions runs the upstream suite using the full PyDOT 4.0.1 source tree,
including the test images. To reproduce that locally:

```bash
git clone --depth 1 --branch v4.0.1 https://github.com/pydot/pydot.git /tmp/pydot-4.0.1
python tests/run_upstream.py /tmp/pydot-4.0.1
```

Use [the benchmark scripts](docs/benchmarks.md) for performance changes.
Include matching outputs and the command, environment, and measured workload
in your pull request.

## Submit a change

Open a branch with one focused change, link the issue in your pull request,
and include the tests you ran. The **CI passed** check covers Linux and
Windows. Documentation-only changes still get the check without starting
native builds. A push to `main` reuses pull request CI when the checked tree
matches exactly. Without that evidence, CI runs the tests again.

Use **CI → Run workflow** to run the full suite on a branch when needed.

Report bugs with a small DOT or Python example and the Python, pydot-rs, and
Graphviz versions. For private security reports, follow [SECURITY.md](SECURITY.md).
