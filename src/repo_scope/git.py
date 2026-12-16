"""Git subprocess access and safe parsing of NUL-delimited numstat output."""

from __future__ import annotations

import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import BinaryIO


class GitError(RuntimeError):
    """A user-facing Git or repository error."""


@dataclass(frozen=True, slots=True)
class FileChange:
    """One numstat row; ``None`` lines represent binary content."""

    insertions: int | None
    deletions: int | None
    path: str
    old_path: str | None = None

    @property
    def is_binary(self) -> bool:
        return self.insertions is None and self.deletions is None

    @property
    def is_rename(self) -> bool:
        return self.old_path is not None


@dataclass(frozen=True, slots=True)
class Commit:
    """The metadata and numstat changes associated with one commit."""

    oid: str
    author_name: str
    author_email: str
    authored_at: int
    files: tuple[FileChange, ...]

    @property
    def local_date(self) -> str:
        local_time = datetime.fromtimestamp(self.authored_at, timezone.utc).astimezone()
        return local_time.date().isoformat()


def _decode(value: bytes) -> str:
    # Git paths are bytes. Preserve unusual names and make JSON serialization safe.
    return value.decode("utf-8", errors="surrogateescape")


def parse_numstat(data: bytes) -> Iterator[Commit]:
    """Parse bytes from ``git log --numstat -z`` without splitting path whitespace."""

    yield from _parse_stream(BytesIO(data))


class GitRepository:
    """A discovered Git work tree."""

    def __init__(self, path: str | Path):
        requested = Path(path).expanduser().absolute()
        if not requested.is_dir():
            raise GitError(f"路径不是目录：{requested}")
        result = self._run(requested, "rev-parse", "--show-toplevel")
        if result.returncode != 0:
            detail = result.stderr.decode("utf-8", errors="replace").strip()
            raise GitError(f"不是 Git 仓库：{requested}" + (f"（{detail}）" if detail else ""))
        self.root = Path(_decode(result.stdout.rstrip(b"\n"))).resolve()
        self.requested_path = requested

    @staticmethod
    def _run(path: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(
                [
                    "git",
                    "-c",
                    "core.quotepath=false",
                    "-c",
                    "diff.renames=true",
                    "-C",
                    str(path),
                    *args,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
        except FileNotFoundError as exc:
            raise GitError("找不到 git，请先安装 Git 并加入 PATH") from exc
        except OSError as exc:
            raise GitError(f"无法运行 git：{exc}") from exc

    def commits(self, since: str | None = None) -> Iterator[Commit]:
        """Stream commits from one Git process, newest first."""

        head = self._run(self.root, "rev-parse", "--verify", "--quiet", "HEAD")
        if head.returncode == 1:
            return
        if head.returncode != 0:
            detail = head.stderr.decode("utf-8", errors="replace").strip()
            raise GitError("无法读取仓库 HEAD" + (f"：{detail}" if detail else ""))
        args = [
            "log",
            "--numstat",
            "-z",
            "--date-order",
            "--format=%x1e%H%x00%an%x00%ae%x00%at",
        ]
        if since:
            args.append(f"--since={since}")
        try:
            process = subprocess.Popen(
                [
                    "git",
                    "-c",
                    "core.quotepath=false",
                    "-c",
                    "diff.renames=true",
                    "-C",
                    str(self.root),
                    *args,
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
        except FileNotFoundError as exc:
            raise GitError("找不到 git，请先安装 Git 并加入 PATH") from exc
        except OSError as exc:
            raise GitError(f"无法运行 git：{exc}") from exc

        assert process.stdout is not None
        assert process.stderr is not None
        try:
            # Buffered iterator lets the parser look ahead by exactly one field.
            yield from _parse_stream(process.stdout)
            stderr = process.stderr.read()
            returncode = process.wait()
        finally:
            process.stdout.close()
            process.stderr.close()
            if process.poll() is None:
                process.kill()
                process.wait()
        if returncode != 0:
            detail = stderr.decode("utf-8", errors="replace").strip()
            raise GitError("读取提交历史失败" + (f"：{detail}" if detail else ""))


def _read_tokens(stream: BinaryIO) -> Iterator[bytes]:
    """Read NUL-delimited fields without loading repository history in memory."""

    buffer = b""
    while chunk := stream.read(65536):
        parts = (buffer + chunk).split(b"\0")
        buffer = parts.pop()
        yield from parts
    if buffer:
        yield buffer


def _parse_stream(stream: BinaryIO) -> Iterator[Commit]:
    fields = iter(_read_tokens(stream))
    pending: bytes | None = None
    while True:
        header = pending if pending is not None else next(fields, None)
        pending = None
        if header is None or not header:
            return
        if not header.startswith(b"\x1e"):
            raise GitError("无法解析 Git 提交记录")
        oid = _decode(header[1:])
        try:
            name = _decode(next(fields))
            email = _decode(next(fields))
            timestamp = int(next(fields))
        except (StopIteration, ValueError) as exc:
            raise GitError("Git 提交元数据不完整") from exc
        changes: list[FileChange] = []
        for row in fields:
            if row.startswith(b"\x1e"):
                pending = row
                break
            if not row or row == b"\n":
                continue
            # The commit format leaves one newline before its first numstat row.
            # Remove format whitespace only before the counters, never from paths.
            parts = row.lstrip(b"\n").split(b"\t", 2)
            if len(parts) != 3:
                raise GitError("无法解析 Git numstat 记录")
            added, deleted, location = parts
            binary = added == b"-" and deleted == b"-"
            try:
                insertions = None if binary else int(added)
                deletions = None if binary else int(deleted)
            except ValueError as exc:
                raise GitError("Git numstat 行数不是整数") from exc
            if location:
                changes.append(FileChange(insertions, deletions, _decode(location)))
            else:
                try:
                    old_path = _decode(next(fields))
                    path = _decode(next(fields))
                except StopIteration as exc:
                    raise GitError("Git 重命名记录不完整") from exc
                changes.append(FileChange(insertions, deletions, path, old_path))
        yield Commit(oid, name, email, timestamp, tuple(changes))
