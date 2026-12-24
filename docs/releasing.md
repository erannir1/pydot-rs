# Releasing pydot-rs

1. Update the versions in `Cargo.toml`, `Cargo.lock`, and `pyproject.toml`.
   Add a changelog entry and release notes in `docs/releases/vX.Y.Z.md`.
2. Merge after **CI passed**, then push `vX.Y.Z` from the tested commit. The GitHub
   release workflow builds wheels for CPython 3.9–3.14 on Linux x86-64, macOS
   Apple Silicon and Intel, and Windows x86-64. It installs each wheel, runs the
   smoke test, checks the source distribution, and attaches them to the release.
   Each platform uses one runner to build and test its six versions. The macOS
   suite renders with Graphviz on Apple Silicon and on Intel when Graphviz is
   available. A release that already has all 24 wheels and the source archive
   skips rebuilding them.
   To restart a release from its existing tag, manually run **GitHub release**
   from `main` with that tag as `release_tag`.
3. Once per project, configure PyPI Trusted Publishing. For the first upload
   create a [pending publisher](https://pypi.org/manage/account/publishing/).
   Use project `pydot-rust`, owner `erannir1`, repository `pydot-rs`,
   workflow `publish.yml`, and environment `pypi`.
4. From `main`, run **Publish to PyPI** with the published tag. The workflow uses
   the same distributions as the GitHub release and verifies a fresh wheel
   installation from PyPI.
