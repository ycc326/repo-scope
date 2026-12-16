from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from git_fixtures import make_history, make_repository
from repo_scope.git import GitError, GitRepository, parse_numstat
from repo_scope.report import build_report


class NumstatParserTests(unittest.TestCase):
    def test_multiple_commits_rows_rename_binary_and_empty_commit(self) -> None:
        data = (
            b"\x1eaaa\0Alice\0a@example.com\0" b"1700000000\0"
            b"\n-\t-\timage.bin\0"
            b"2\t1\tspace name.py\0"
            b"0\t0\t\0old name.md\0new name.md\0"
            b"\x1ebbb\0Bob\0b@example.com\0" b"1700000001\0"
        )
        commits = list(parse_numstat(data))
        self.assertEqual([commit.oid for commit in commits], ["aaa", "bbb"])
        self.assertEqual(len(commits[0].files), 3)
        self.assertTrue(commits[0].files[0].is_binary)
        self.assertEqual(commits[0].files[1].path, "space name.py")
        self.assertEqual(commits[0].files[2].old_path, "old name.md")
        self.assertEqual(commits[0].files[2].path, "new name.md")
        self.assertEqual(commits[0].files[2].insertions, 0)
        self.assertEqual(commits[1].files, ())

    def test_malformed_metadata_has_friendly_error(self) -> None:
        with self.assertRaisesRegex(GitError, "元数据"):
            list(parse_numstat(b"\x1eaaa\0Alice\0"))


class GitRepositoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "fixture"

    def test_real_history_handles_special_paths_rename_binary_and_untracked(self) -> None:
        make_history(self.root)
        repository = GitRepository(self.root)
        commits = list(repository.commits())
        self.assertEqual(len(commits), 3)
        changes = [change for commit in commits for change in commit.files]
        paths = {change.path for change in changes}
        self.assertIn("文档 | 草稿.md", paths)
        self.assertIn("tab\tname.TXT", paths)
        self.assertIn("line\nbreak.md", paths)
        self.assertIn("new dir/renamed file.py", paths)
        self.assertNotIn("untracked.log", paths)
        self.assertTrue(any(change.path == "image.bin" and change.is_binary for change in changes))
        renamed = next(change for change in changes if change.is_rename)
        self.assertEqual(renamed.old_path, "space name.py")
        self.assertEqual(renamed.path, "new dir/renamed file.py")
        report = build_report(commits, repository="fixture", path=str(self.root))
        extensions = {row["extension"]: row["changes"] for row in report["file_types"]}
        self.assertEqual(extensions[".py"], 2)
        self.assertEqual(extensions[".txt"], 2)
        self.assertEqual(extensions[".md"], 2)

    def test_since_and_report_extension_aggregation(self) -> None:
        make_history(self.root)
        repository = GitRepository(self.root)
        commits = list(repository.commits("2024-01-03T00:00:00+00:00"))
        self.assertEqual(len(commits), 1)
        report = build_report(
            commits,
            repository="fixture",
            path=str(self.root),
            since="2024-01-03T00:00:00+00:00",
            generated_at="2024-01-05T00:00:00+00:00",
        )
        self.assertEqual(report["summary"]["total_commits"], 1)
        self.assertEqual(report["file_types"], [{"extension": ".txt", "changes": 1, "percentage": 100.0}])

    def test_subdirectory_discovers_worktree_root(self) -> None:
        make_history(self.root)
        repository = GitRepository(self.root / "new dir")
        self.assertEqual(repository.root, self.root.resolve())

    def test_empty_repository_is_an_empty_history(self) -> None:
        make_repository(self.root)
        self.assertEqual(list(GitRepository(self.root).commits()), [])

    def test_non_repository_is_rejected(self) -> None:
        self.root.mkdir()
        with self.assertRaisesRegex(GitError, "不是 Git 仓库"):
            GitRepository(self.root)

    def test_missing_directory_is_rejected(self) -> None:
        with self.assertRaisesRegex(GitError, "不是目录"):
            GitRepository(self.root)


if __name__ == "__main__":
    unittest.main()
