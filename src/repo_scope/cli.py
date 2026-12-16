"""Command-line interface for repo-scope."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Sequence

from . import __version__
from .git import GitError, GitRepository
from .report import build_report, render


def _positive(value: str) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("必须是整数") from exc
    if number < 1:
        raise argparse.ArgumentTypeError("必须大于等于 1")
    return number


def _since(value: str) -> str:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("必须是 ISO 日期或日期时间，例如 2025-01-01") from exc
    # A timezone-less value is interpreted in the user's local timezone.
    return parsed.astimezone().isoformat()


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(
        prog="repo-scope",
        description="分析本地 Git 仓库的作者、活跃日和文件类型。",
    )
    result.add_argument(
        "path", nargs="?", default=".", metavar="PATH", help="仓库内路径（默认当前目录）"
    )
    result.add_argument("--format", choices=("text", "json", "markdown"), default="text", help="输出格式")
    result.add_argument("--top", type=_positive, default=10, metavar="N", help="各榜单最多显示 N 项（默认 10）")
    result.add_argument("--since", type=_since, metavar="ISO_DATE", help="仅包含此本地时间之后的提交")
    result.add_argument("--output", metavar="FILE", help="写入 UTF-8 文件，而非标准输出")
    result.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return result


def main(argv: Sequence[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        repository = GitRepository(args.path)
        report = build_report(
            repository.commits(args.since),
            repository=repository.root.name or str(repository.root),
            path=str(repository.root),
            since=args.since,
            top=args.top,
        )
        output = render(report, args.format)
        if args.output:
            Path(args.output).write_text(output, encoding="utf-8")
        else:
            sys.stdout.write(output)
        return 0
    except (GitError, OSError, UnicodeError) as exc:
        print(f"repo-scope: 错误：{exc}", file=sys.stderr)
        return 1
