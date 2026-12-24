#!/usr/bin/env bash
set -euo pipefail

repo=$(cd "$(dirname "$0")/.." && pwd)
upstream=${1:-}
if [[ -n "$upstream" ]]; then
    upstream=$(cd "$upstream" && pwd)
fi
output=${2:-"$repo/target/coverage"}
mkdir -p "$output"
run=$(mktemp -d "$(cd "$output" && pwd)/run.XXXXXX")
python=$(command -v python)
llvm="$(dirname "$(rustc --print target-libdir)")/bin"

cd "$repo"
mkdir "$run/profiles"
CARGO_TARGET_DIR="$run/target" RUSTFLAGS="${RUSTFLAGS:+$RUSTFLAGS }-C instrument-coverage" \
    maturin build --release --locked --out "$run/wheels" --interpreter "$python"
wheels=("$run"/wheels/*.whl)
"$python" -m zipfile -e "${wheels[0]}" "$run/site"

export PYTHONPATH="$run/site${PYTHONPATH:+:$PYTHONPATH}"
export LLVM_PROFILE_FILE="$run/profiles/python-%p-%m.profraw"
export COVERAGE_FILE="$run/python.coverage"

"$python" -m coverage run --branch --source=pydot_rust -m unittest discover -s tests -v
if [[ -n "$upstream" ]]; then
    "$python" -m coverage run --append --branch --source=pydot_rust tests/run_upstream.py "$upstream"
fi
"$python" -m coverage report
"$python" -m coverage json -o "$run/python.json"

native=$("$python" -c 'from pydot_rust import _native; print(_native.__file__)')
"$llvm/llvm-profdata" merge -sparse "$run"/profiles/*.profraw -o "$run/rust.profdata"
"$llvm/llvm-cov" report "$native" -instr-profile="$run/rust.profdata" "$repo"/src/*.rs
"$llvm/llvm-cov" export "$native" -instr-profile="$run/rust.profdata" -summary-only "$repo"/src/*.rs > "$run/rust.json"
printf '\nCoverage JSON reports: %s\n' "$run"
