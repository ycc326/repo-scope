"""Deterministic aggregation and text, JSON, and Markdown rendering."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from datetime import date, datetime
from pathlib import PurePosixPath
from typing import Any

from .git import Commit

SCHEMA_VERSION = 1
NO_EXTENSION = "[no extension]"


def _extension(path: str) -> str:
    return PurePosixPath(path).suffix.lower() or NO_EXTENSION


def _round(number: float) -> float:
    return round(number, 2)


def build_report(
    commits: Iterable[Commit],
    *,
    repository: str,
    path: str,
    since: str | None = None,
    top: int = 10,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Aggregate commits using local author dates and per-commit file changes."""

    if top < 1:
        raise ValueError("top 必须大于等于 1")
    authors: dict[tuple[str, str], dict[str, Any]] = {}
    days: Counter[str] = Counter()
    extensions: Counter[str] = Counter()
    insertions = deletions = file_changes = binary_changes = renames = 0
    total = 0
    for commit in commits:
        total += 1
        key = (commit.author_name, commit.author_email)
        author = authors.setdefault(
            key,
            {
                "name": commit.author_name,
                "email": commit.author_email,
                "commits": 0,
                "insertions": 0,
                "deletions": 0,
            },
        )
        author["commits"] += 1
        days[commit.local_date] += 1
        for change in commit.files:
            file_changes += 1
            extensions[_extension(change.path)] += 1
            if change.is_binary:
                binary_changes += 1
            else:
                added = change.insertions or 0
                deleted = change.deletions or 0
                insertions += added
                deletions += deleted
                author["insertions"] += added
                author["deletions"] += deleted
            if change.is_rename:
                renames += 1

    author_rows = sorted(
        authors.values(),
        key=lambda row: (-row["commits"], -row["insertions"], row["name"], row["email"]),
    )[:top]
    day_rows = [
        {"date": date, "commits": count}
        for date, count in sorted(days.items(), key=lambda item: (-item[1], item[0]))[:top]
    ]
    extension_rows = [
        {
            "extension": extension,
            "changes": count,
            "percentage": _round(count * 100 / file_changes) if file_changes else 0.0,
        }
        for extension, count in sorted(extensions.items(), key=lambda item: (-item[1], item[0]))[
            :top
        ]
    ]
    span_days = 0
    if days:
        dates = [date.fromisoformat(value) for value in days]
        span_days = (max(dates) - min(dates)).days + 1
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": generated_at or datetime.now().astimezone().isoformat(timespec="seconds"),
        "repository": repository,
        "path": path,
        "filters": {"since": since, "top": top},
        "summary": {
            "total_commits": total,
            "total_authors": len(authors),
            "active_days": len(days),
            "span_days": span_days,
            "commits_per_day": _round(total / span_days) if span_days else 0.0,
            "insertions": insertions,
            "deletions": deletions,
            "file_changes": file_changes,
            "binary_changes": binary_changes,
            "renames": renames,
        },
        "authors": author_rows,
        "active_days": day_rows,
        "file_types": extension_rows,
    }


def render_json(report: dict[str, Any]) -> str:
    return json.dumps(report, ensure_ascii=True, indent=2) + "\n"


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\r", "").replace("\n", "<br>")


def _table(headers: list[str], rows: list[list[object]]) -> str:
    if not rows:
        return "暂无数据。\n"
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    lines.extend("| " + " | ".join(_cell(value) for value in row) + " |" for row in rows)
    return "\n".join(lines) + "\n"


def render_markdown(report: dict[str, Any]) -> str:
    summary = report["summary"]
    result = [f"# {_cell(report['repository'])} 仓库报告\n"]
    result.append(f"- 路径：`{report['path']}`")
    result.append(f"- 生成时间：{report['generated_at']}")
    result.append(f"- 起始时间：{report['filters']['since'] or '不限'}")
    result.append(f"- 榜单上限：{report['filters']['top']}\n")
    result.append("## 总览\n")
    result.append(
        _table(
            ["指标", "值"],
            [[key, value] for key, value in summary.items()],
        )
    )
    result.append("\n## 作者排行\n")
    result.append(
        _table(
            ["作者", "邮箱", "提交", "插入", "删除"],
            [
                [row["name"], row["email"], row["commits"], row["insertions"], row["deletions"]]
                for row in report["authors"]
            ],
        )
    )
    result.append("\n## 活跃日（本地日期）\n")
    result.append(
        _table(
            ["日期", "提交"],
            [[row["date"], row["commits"]] for row in report["active_days"]],
        )
    )
    result.append("\n## 文件类型\n")
    result.append(
        _table(
            ["扩展名", "变更数", "占比"],
            [
                [row["extension"], row["changes"], f"{row['percentage']:.2f}%"]
                for row in report["file_types"]
            ],
        )
    )
    return "\n".join(result)


def render_text(report: dict[str, Any]) -> str:
    summary = report["summary"]
    lines = [
        f"仓库：{report['repository']}",
        f"路径：{report['path']}",
        f"筛选：since={report['filters']['since'] or '不限'}, top={report['filters']['top']}",
        (
            f"提交：{summary['total_commits']}；作者：{summary['total_authors']}；"
            f"活跃日：{summary['active_days']}；时间跨度：{summary['span_days']} 天"
        ),
        (
            f"平均每日提交：{summary['commits_per_day']:.2f}；"
            f"插入：{summary['insertions']}；删除：{summary['deletions']}；"
            f"文件变更：{summary['file_changes']}"
        ),
        f"二进制变更：{summary['binary_changes']}；重命名：{summary['renames']}",
        "",
        "作者排行",
    ]
    for index, row in enumerate(report["authors"], 1):
        lines.append(
            f"{index}. {row['name']} <{row['email']}>: {row['commits']} commits, "
            f"+{row['insertions']}/-{row['deletions']}"
        )
    lines.extend(["", "活跃日（本地日期）"])
    lines.extend(f"{row['date']}: {row['commits']}" for row in report["active_days"])
    lines.extend(["", "文件类型"])
    lines.extend(
        f"{row['extension']}: {row['changes']} ({row['percentage']:.2f}%)"
        for row in report["file_types"]
    )
    return "\n".join(lines) + "\n"


def render(report: dict[str, Any], format_name: str) -> str:
    renderers = {"text": render_text, "json": render_json, "markdown": render_markdown}
    return renderers[format_name](report)
