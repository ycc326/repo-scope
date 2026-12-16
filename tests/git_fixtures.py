"""Create isolated repositories without global Git configuration or network access."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def git(repo: Path, *args: str, date: str | None = None) -> subprocess.CompletedProcess[bytes]:
    env = os.environ.copy()
    if date:
        env["GIT_AUTHOR_DATE"] = date
        env["GIT_COMMITTER_DATE"] = date
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode:
        raise AssertionError(result.stderr.decode("utf-8", errors="replace"))
    return result


def make_repository(path: Path) -> Path:
    path.mkdir()
    git(path, "init", "--quiet")
    git(path, "config", "user.name", "Test User")
    git(path, "config", "user.email", "test@example.com")
    return path


def make_history(path: Path) -> Path:
    make_repository(path)
    (path / "space name.py").write_text("one\ntwo\n", encoding="utf-8")
    (path / ".gitignore").write_text("*.log\n", encoding="utf-8")
    (path / "image.bin").write_bytes(b"\x00\x01\x02\x00")
    git(path, "add", "--", "space name.py", ".gitignore", "image.bin")
    git(path, "commit", "-m", "initial", date="2024-01-01T12:00:00+00:00")

    (path / "new dir").mkdir()
    git(path, "mv", "--", "space name.py", "new dir/renamed file.py")
    with (path / "new dir" / "renamed file.py").open("a", encoding="utf-8") as stream:
        stream.write("three\n")
    (path / "文档 | 草稿.md").write_text("first\nsecond\n", encoding="utf-8")
    (path / "tab\tname.TXT").write_text("tab\n", encoding="utf-8")
    (path / "line\nbreak.md").write_text("line\n", encoding="utf-8")
    git(
        path,
        "add",
        "--",
        "new dir/renamed file.py",
        "文档 | 草稿.md",
        "tab\tname.TXT",
        "line\nbreak.md",
    )
    git(path, "commit", "-m", "rename and unicode", date="2024-01-02T12:00:00+00:00")

    (path / "notes.txt").write_text("later\n", encoding="utf-8")
    (path / "untracked.log").write_text("not in history\n", encoding="utf-8")
    git(path, "add", "--", "notes.txt")
    git(path, "commit", "-m", "later", date="2024-01-04T12:00:00+00:00")
    return path
