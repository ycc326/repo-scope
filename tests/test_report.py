from __future__ import annotations

import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from repo_scope.git import Commit, FileChange
from repo_scope.report import build_report, render_json, render_markdown, render_text


def timestamp(value: str) -> int:
    return int(datetime.fromisoformat(value).astimezone().timestamp())


def sample_commits() -> list[Commit]:
    return [
        Commit(
            "3",
            "Bob",
            "bob@example.com",
            timestamp("2024-01-03T12:00:00"),
            (FileChange(1, 1, "new name.txt", "old name.md"),),
        ),
        Commit(
            "2",
            "Alice | A",
            "alice@example.com",
            timestamp("2024-01-02T12:00:00"),
            (FileChange(2, 0, ".gitignore"),),
        ),
        Commit(
            "1",
            "Alice | A",
            "alice@example.com",
            timestamp("2024-01-01T12:00:00"),
            (FileChange(3, 1, "src/a.py"), FileChange(None, None, "raw.bin")),
        ),
    ]


class ReportTests(unittest.TestCase):
    def build(self, **overrides: object) -> dict[str, object]:
        options = {
            "repository": "demo",
            "path": "/tmp/demo",
            "generated_at": "2024-01-04T00:00:00+00:00",
        }
        options.update(overrides)
        return build_report(sample_commits(), **options)  # type: ignore[arg-type]

    def test_aggregation_counts_and_stable_rankings(self) -> None:
        report = self.build()
        self.assertEqual(
            report["summary"],
            {
                "total_commits": 3,
                "total_authors": 2,
                "active_days": 3,
                "span_days": 3,
                "commits_per_day": 1.0,
                "insertions": 6,
                "deletions": 2,
                "file_changes": 4,
                "binary_changes": 1,
                "renames": 1,
            },
        )
        self.assertEqual(report["authors"][0]["commits"], 2)
        self.assertEqual(report["authors"][0]["insertions"], 5)
        self.assertEqual(report["authors"][1]["name"], "Bob")
        self.assertEqual(report["active_days"][0]["date"], "2024-01-01")
        self.assertEqual({row["extension"] for row in report["file_types"]}, {".py", ".bin", ".txt", "[no extension]"})
        self.assertTrue(all(row["percentage"] == 25.0 for row in report["file_types"]))

    def test_top_limits_rankings_but_not_summary(self) -> None:
        report = self.build(top=1)
        self.assertEqual(len(report["authors"]), 1)
        self.assertEqual(len(report["active_days"]), 1)
        self.assertEqual(len(report["file_types"]), 1)
        self.assertEqual(report["summary"]["total_commits"], 3)
        self.assertEqual(report["summary"]["total_authors"], 2)

    def test_empty_history(self) -> None:
        report = build_report([], repository="empty", path="/tmp/empty", generated_at="now")
        self.assertEqual(report["summary"]["total_commits"], 0)
        self.assertEqual(report["summary"]["span_days"], 0)
        self.assertEqual(report["summary"]["commits_per_day"], 0.0)
        self.assertEqual(report["authors"], [])
        self.assertIn("暂无数据", render_markdown(report))

    def test_invalid_top(self) -> None:
        with self.assertRaises(ValueError):
            self.build(top=0)

    def test_json_schema_and_stable_content(self) -> None:
        report = self.build()
        encoded = render_json(report)
        decoded = json.loads(encoded)
        self.assertEqual(decoded, report)
        self.assertEqual(decoded["schema_version"], 1)
        self.assertEqual(decoded["filters"], {"since": None, "top": 10})
        self.assertTrue(encoded.endswith("\n"))

    def test_markdown_tables_escape_author_pipes(self) -> None:
        rendered = render_markdown(self.build())
        self.assertIn("| 作者 | 邮箱 | 提交 | 插入 | 删除 |", rendered)
        self.assertIn("Alice \\| A", rendered)
        self.assertIn("25.00%", rendered)

    def test_text_contains_core_metrics(self) -> None:
        rendered = render_text(self.build(since="2024-01-01"))
        self.assertIn("提交：3", rendered)
        self.assertIn("平均每日提交：1.00", rendered)
        self.assertIn("since=2024-01-01", rendered)
        self.assertIn("二进制变更：1；重命名：1", rendered)


if __name__ == "__main__":
    unittest.main()
