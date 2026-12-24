"""Skip native builds for documentation and for an already tested Git tree."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def run(*command):
    return subprocess.run(command, check=True, capture_output=True, timeout=15).stdout


def is_documentation(path):
    if path in {
        "README.md", "CHANGELOG.md", "COMPATIBILITY.md", "CONTRIBUTING.md",
        "SECURITY.md", ".github/pull_request_template.md",
    }:
        return True
    if path.startswith("docs/"):
        return Path(path).suffix in {".md", ".svg"}
    return path.startswith(".github/ISSUE_TEMPLATE/")


def documentation_only(base, head):
    if not base:
        return False
    changed = run("git", "diff", "--name-only", "--no-renames", "-z", base, head, "--")
    paths = changed.decode("utf-8", errors="surrogateescape").split("\0")[:-1]
    if "README.md" in paths:
        # The wheel metadata reads this file even when only its prose changed.
        try:
            Path("README.md").read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return False
    return all(is_documentation(path) for path in paths)


def github_api(path, **fields):
    return json.loads(run("gh", "api", "--method", "GET", path, *(
        argument for key, value in fields.items() for argument in ("-f", f"{key}={value}")
    )))


def previous_test_run(repository, commit, tree, branch):
    repo = f"repos/{repository}"
    pulls = github_api(f"{repo}/commits/{commit}/pulls")
    for pull in pulls:
        if pull["merge_commit_sha"] != commit or pull["base"]["ref"] != branch:
            continue
        runs = github_api(
            f"{repo}/actions/workflows/ci.yml/runs",
            head_sha=pull["head"]["sha"], event="pull_request", status="success",
        )
        if not runs["workflow_runs"]:
            continue
        run_id = str(runs["workflow_runs"][0]["id"])
        try:
            with TemporaryDirectory() as folder:
                run("gh", "run", "download", run_id, "--repo", repository,
                    "--name", "ci-tested-tree", "--dir", folder)
                if (Path(folder) / "tree").read_text().strip() == tree:
                    return run_id
        except (OSError, subprocess.SubprocessError):
            # Missing or expired evidence means this commit must be tested.
            continue
    return None


def main():
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    event_name = os.environ["GITHUB_EVENT_NAME"]
    head = os.environ["GITHUB_SHA"]
    tree = run("git", "rev-parse", "HEAD^{tree}").decode().strip()
    run_tests = True
    reason = "A new source tree needs tests."

    try:
        base = event["pull_request"]["base"]["sha"] if event_name == "pull_request" else event.get("before")
        if documentation_only(base, head):
            run_tests, reason = False, "Only documentation or issue templates changed."
    except (KeyError, OSError, subprocess.SubprocessError):
        pass
    if run_tests and event_name == "push":
        try:
            run_id = previous_test_run(
                os.environ["GITHUB_REPOSITORY"], head, tree, os.environ["GITHUB_REF_NAME"],
            )
            if run_id:
                run_tests, reason = False, f"The same tree passed pull request CI in run {run_id}."
        except (KeyError, ValueError, OSError, subprocess.SubprocessError):
            pass

    if run_tests and event_name == "pull_request":
        proof = Path(os.environ["RUNNER_TEMP"]) / "ci-tested-tree"
        proof.mkdir(exist_ok=True)
        (proof / "tree").write_text(f"{tree}\n")
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        print(f"run_tests={str(run_tests).lower()}", file=output)
    print(reason)


if __name__ == "__main__":
    main()
