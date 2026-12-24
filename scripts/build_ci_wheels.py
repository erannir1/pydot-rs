"""Build the CI wheels while preparing the Graphviz integration tests."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import sys


def install_graphviz():
    if shutil.which("dot"):
        return
    if sys.platform == "win32":
        graphviz = Path(os.environ["ProgramFiles"]) / "Graphviz" / "bin"
        if not (graphviz / "dot.exe").is_file():
            subprocess.run(["choco", "install", "graphviz", "--yes", "--no-progress"], check=True)
        with open(os.environ["GITHUB_PATH"], "a", encoding="utf-8") as path:
            print(graphviz, file=path)
    else:
        subprocess.run(["sudo", "apt-get", "update"], check=True)
        subprocess.run(
            ["sudo", "apt-get", "install", "-y", "--no-install-recommends", "graphviz"],
            check=True,
        )


def build_wheels():
    subprocess.run([sys.executable, "-m", "pip", "install", "maturin>=1.9,<2"], check=True)
    interpreters = [sys.executable]
    if minimum_python := os.environ.get("MINIMUM_PYTHON"):
        interpreters.append(minimum_python)
    command = [
        sys.executable, "-m", "maturin", "build", "--locked", "--out", "dist",
        "--interpreter", *interpreters,
    ]
    build = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors="replace")
    print(build.stdout, end="", flush=True)
    if build.returncode:
        excerpt = "\n".join(build.stdout.splitlines()[-16:])
        escaped = excerpt.replace("%", "%25").replace("\n", "%0A")
        print(f"::error title=Wheel build failed::{escaped}", flush=True)
        build.check_returncode()


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=1) as workers:
        graphviz = workers.submit(install_graphviz)
        build_wheels()
        graphviz.result()
