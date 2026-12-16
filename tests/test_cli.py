from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from git_fixtures import make_history
from repo_scope.cli import main

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.repo = make_history(Path(self.temporary.name) / "repo")

    def invoke(self, *args: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()

    def test_help(self) -> None:
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as raised:
            main(["--help"])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn("--format", stdout.getvalue())
        self.assertIn("--since", stdout.getvalue())

    def test_json_and_top(self) -> None:
        code, output, error = self.invoke(str(self.repo), "--format", "json", "--top", "1")
        self.assertEqual(code, 0, error)
        report = json.loads(output)
        self.assertEqual(report["summary"]["total_commits"], 3)
        self.assertEqual(len(report["authors"]), 1)
        self.assertEqual(report["summary"]["binary_changes"], 1)
        self.assertEqual(report["summary"]["renames"], 1)

    def test_text_and_markdown(self) -> None:
        for format_name, marker in (("text", "作者排行"), ("markdown", "| 作者 |")):
            with self.subTest(format=format_name):
                code, output, error = self.invoke(str(self.repo), "--format", format_name)
                self.assertEqual(code, 0, error)
                self.assertIn(marker, output)

    def test_output_file(self) -> None:
        destination = Path(self.temporary.name) / "report.json"
        code, output, error = self.invoke(
            str(self.repo), "--format", "json", "--output", str(destination)
        )
        self.assertEqual(code, 0, error)
        self.assertEqual(output, "")
        self.assertEqual(json.loads(destination.read_text(encoding="utf-8"))["schema_version"], 1)

    def test_since(self) -> None:
        code, output, error = self.invoke(
            str(self.repo), "--format", "json", "--since", "2024-01-03T00:00:00+00:00"
        )
        self.assertEqual(code, 0, error)
        self.assertEqual(json.loads(output)["summary"]["total_commits"], 1)

    def test_non_repository_error(self) -> None:
        code, output, error = self.invoke(self.temporary.name)
        self.assertEqual(code, 1)
        self.assertEqual(output, "")
        self.assertIn("不是 Git 仓库", error)

    def test_invalid_options(self) -> None:
        for args in (["--top", "0"], ["--since", "yesterday"]):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    main(args)
                self.assertEqual(raised.exception.code, 2)

    def test_python_module_entry_point(self) -> None:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
        result = subprocess.run(
            [sys.executable, "-m", "repo_scope", str(self.repo), "--format", "json", "--top", "2"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode())
        self.assertEqual(json.loads(result.stdout)["summary"]["total_commits"], 3)


if __name__ == "__main__":
    unittest.main()
