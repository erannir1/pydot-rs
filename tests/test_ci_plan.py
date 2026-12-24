import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import plan_ci


class CiPlanTest(unittest.TestCase):
    def test_documentation_only_allowlist(self):
        for paths, expected in (
            (b"README.md\0docs/guide.md\0.github/ISSUE_TEMPLATE/bug.yml\0", True),
            (b"docs/guide.md\0python/pydot_rust/parser.py\0", False),
            (b"docs/generate.py\0", False),
            (b".github/workflows/ci.yml\0", False),
        ):
            with self.subTest(paths=paths), patch.object(plan_ci, "run", return_value=paths) as git:
                self.assertEqual(plan_ci.documentation_only("base", "head"), expected)
                self.assertIn("--no-renames", git.call_args.args)

    def test_reuse_requires_the_merge_commit_and_tested_tree(self):
        associated = [
            {"merge_commit_sha": "different-commit", "base": {"ref": "main"}, "head": {"sha": "unrelated"}},
            {"merge_commit_sha": "merged", "base": {"ref": "main"}, "head": {"sha": "pr-head"}},
        ]
        runs = {"workflow_runs": [{"id": 42}]}

        def download(*args):
            self.assertEqual(args[3], "42")
            (Path(args[-1]) / "tree").write_text("tested-tree\n")
            return b""

        for tree, expected in (("tested-tree", "42"), ("different-tree", None)):
            with self.subTest(tree=tree), patch.object(
                plan_ci, "github_api", side_effect=[associated, runs],
            ) as api, patch.object(plan_ci, "run", side_effect=download):
                self.assertEqual(plan_ci.previous_test_run("owner/repo", "merged", tree, "main"), expected)
                self.assertEqual(api.call_args.kwargs, {
                    "head_sha": "pr-head", "event": "pull_request", "status": "success",
                })

    def test_missing_artifact_requires_retesting(self):
        associated = [{"merge_commit_sha": "merged", "base": {"ref": "main"}, "head": {"sha": "pr-head"}}]
        runs = {"workflow_runs": [{"id": 42}]}
        with patch.object(plan_ci, "github_api", side_effect=[associated, runs]), patch.object(
            plan_ci, "run", side_effect=subprocess.CalledProcessError(1, ["gh", "run", "download"]),
        ):
            self.assertIsNone(plan_ci.previous_test_run("owner/repo", "merged", "tree", "main"))
