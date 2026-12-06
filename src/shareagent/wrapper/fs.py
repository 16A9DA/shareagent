from __future__ import annotations

import asyncio
import os
import subprocess  # noqa: S404
import tempfile
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

from shareagent.config import Config
from shareagent.errors import ShareAgentError

GIT_TIMEOUT_SECONDS = 10
BINARY_SNIFF_BYTES = 8000
SECRET_PREFIXES = (".env",)
SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore")
SECRET_NAMES = {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", ".npmrc", ".pypirc", ".netrc"}
WALK_SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
    ".mypy_cache", ".pytest_cache", ".ruff_cache",
}  # fmt: skip


class FsError(ShareAgentError):
    pass


def is_secret(rel: str) -> bool:
    name = PurePosixPath(rel).name.lower()
    return (
        name.startswith(SECRET_PREFIXES) or name.endswith(SECRET_SUFFIXES) or name in SECRET_NAMES
    )


# Read-only view of one project folder. The host decides what is visible, so
# every request is checked here regardless of who asked: paths cannot leave the
# folder (including through symlinks), git-ignored files and secret-looking
# files are never listed or read, and sizes are capped.
class Project:
    def __init__(self, root: Path, cfg: Config) -> None:
        self.root = root.resolve()
        self._cfg = cfg
        self.is_git = self._git_ok("rev-parse", "--is-inside-work-tree")

    def _run(self, *args: str) -> subprocess.CompletedProcess[bytes]:
        try:
            return subprocess.run(  # noqa: S603
                ["git", "-C", str(self.root), *args],  # noqa: S607
                capture_output=True, timeout=GIT_TIMEOUT_SECONDS, check=False,
            )  # fmt: skip
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise FsError("git is not available") from exc

    def _git_ok(self, *args: str) -> bool:
        try:
            return self._run(*args).returncode == 0
        except FsError:
            return False

    def _git(self, *args: str) -> bytes:
        done = self._run(*args)
        if done.returncode != 0:
            raise FsError("git command failed")
        return done.stdout

    def list_files(self) -> list[str]:
        if self.is_git:
            raw = self._git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
            names = [n for n in raw.decode(errors="replace").split("\0") if n]
        else:
            names = list(self._walk())
        visible = sorted({n for n in names if not is_secret(n) and (self.root / n).is_file()})
        return visible[: self._cfg.fs_max_entries]

    def _walk(self) -> list[str]:
        found: list[str] = []
        for base, dirs, files in os.walk(self.root):
            dirs[:] = [d for d in dirs if d not in WALK_SKIP_DIRS]
            rel = Path(base).relative_to(self.root)
            found.extend((rel / f).as_posix() for f in files)
            if len(found) > self._cfg.fs_max_entries:
                break
        return found

    # Added and removed line counts per path, from git's numstat. Untracked
    # files count every line as added; binary files report no counts.
    def _line_counts(self) -> dict[str, tuple[int, int]]:
        head = self._git_ok("rev-parse", "--verify", "HEAD")
        raw = self._git("diff", "--numstat", "-z", *(["HEAD"] if head else []))
        counts: dict[str, tuple[int, int]] = {}
        parts = raw.decode(errors="replace").split("\0")
        i = 0
        while i < len(parts) and parts[i]:
            added, removed, path = parts[i].split("\t", 2)
            if path == "":
                i += 2
                path = parts[i] if i < len(parts) else ""
            if added.isdigit() and removed.isdigit():
                counts[path] = (int(added), int(removed))
            i += 1
        return counts

    def _untracked_lines(self, path: str) -> int:
        try:
            with (self.root / path).open("rb") as handle:
                blob = handle.read(self._cfg.fs_max_bytes)
        except OSError:
            return 0
        return 0 if b"\0" in blob[:BINARY_SNIFF_BYTES] else blob.count(b"\n")

    def changes(self, counts: bool = False) -> list[dict[str, Any]]:
        if not self.is_git:
            return []
        raw = self._git("status", "--porcelain=v1", "-z", "--untracked-files=all")
        tokens, i = raw.decode(errors="replace").split("\0"), 0
        out: list[dict[str, Any]] = []
        while i < len(tokens) and tokens[i]:
            code, path = tokens[i][:2], tokens[i][3:]
            i += 2 if code[0] in "RC" else 1
            status = "U" if code == "??" else (code[1] if code[1] != " " else code[0])
            if not is_secret(path):
                out.append({"path": path, "status": status})
        out = out[: self._cfg.fs_max_entries]
        if counts:
            known = self._line_counts()
            for change in out:
                if change["status"] == "U":
                    change["added"], change["removed"] = self._untracked_lines(change["path"]), 0
                elif change["path"] in known:
                    change["added"], change["removed"] = known[change["path"]]
        return out

    def _resolve(self, rel: str | None) -> tuple[Path, str]:
        if not rel or "\0" in rel or rel.startswith(("/", "\\")):
            raise FsError("invalid path")
        if ".." in PurePosixPath(rel).parts or ".git" in PurePosixPath(rel).parts:
            raise FsError("invalid path")
        real = (self.root / rel).resolve()
        if not real.is_relative_to(self.root):
            raise FsError("path is outside the project")
        norm = real.relative_to(self.root).as_posix()
        if is_secret(norm):
            raise FsError("this file is hidden")
        if self.is_git and self._git_ok("check-ignore", "-q", "--", norm):
            raise FsError("this file is ignored by git")
        return real, norm

    def read(self, rel: str | None) -> dict[str, Any]:
        real, _ = self._resolve(rel)
        if not real.is_file():
            raise FsError("not a file")
        with real.open("rb") as handle:
            blob = handle.read(self._cfg.fs_max_bytes + 1)
        if b"\0" in blob[:BINARY_SNIFF_BYTES]:
            return {"binary": True, "content": "", "truncated": False}
        cut = len(blob) > self._cfg.fs_max_bytes
        text = blob[: self._cfg.fs_max_bytes].decode(errors="replace")
        return {"binary": False, "content": text, "truncated": cut}

    # Untracked files have no git diff, so they are shown as one added block.
    def diff(self, rel: str | None) -> dict[str, Any]:
        real, norm = self._resolve(rel)
        if self.is_git and self._git_ok("ls-files", "--error-unmatch", "--", norm):
            head = self._git_ok("rev-parse", "--verify", "HEAD")
            args = ["diff", "--no-color", *(["HEAD"] if head else []), "--", norm]
            text = self._git(*args).decode(errors="replace")
        else:
            body = self.read(rel)["content"]
            lines = "".join(f"+{line}\n" for line in body.splitlines())
            text = f"--- /dev/null\n+++ b/{norm}\n@@ new file @@\n{lines}"
        cut = len(text) > self._cfg.fs_max_bytes
        return {"diff": text[: self._cfg.fs_max_bytes], "truncated": cut}

    # Writes a session summary into one fixed folder inside the project. The
    # name is generated here, never taken from a guest, so nothing outside that
    # folder can be reached. This is the only place the host writes a file.
    def save_summary(self, markdown: str) -> str:
        folder = self.root / self._cfg.summary_dir
        folder.mkdir(exist_ok=True)
        name = f"summary-{datetime.now().strftime('%Y%m%d-%H%M%S')}.md"
        with tempfile.NamedTemporaryFile("w", dir=folder, delete=False, encoding="utf-8") as tmp:
            tmp.write(markdown)
        Path(tmp.name).replace(folder / name)
        return f"{self._cfg.summary_dir}/{name}"

    def signature(self) -> tuple[Any, ...]:
        entries = []
        for change in self.changes():
            try:
                stat = (self.root / change["path"]).stat()
                entries.append((change["path"], change["status"], stat.st_mtime_ns, stat.st_size))
            except OSError:
                entries.append((change["path"], change["status"], 0, 0))
        return tuple(entries)

    def handle(self, action: str, path: str | None) -> Any:
        if action == "list":
            return self.list_files()
        if action == "changes":
            return self.changes(counts=True)
        if action == "read":
            return self.read(path)
        if action == "diff":
            return self.diff(path)
        raise FsError("unknown action")


# Runs blocking git and file work off the event loop and turns failures into
# the reply shape the relay forwards. enabled=False answers every request with
# the same refusal, which is how the owner switches file browsing off.
class FsService:
    def __init__(self, project: Project | None, cfg: Config) -> None:
        self._project, self._cfg = project, cfg

    async def answer(self, action: str, path: str | None) -> dict[str, Any]:
        if self._project is None:
            return {"ok": False, "error": "file browsing is turned off"}
        loop = asyncio.get_running_loop()
        try:
            data = await loop.run_in_executor(None, self._project.handle, action, path)
        except FsError as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": True, "data": data}

    async def save_summary(self, markdown: str) -> dict[str, Any]:
        if self._project is None:
            return {"ok": False, "error": "saving is turned off"}
        loop = asyncio.get_running_loop()
        try:
            path = await loop.run_in_executor(None, self._project.save_summary, markdown)
        except OSError:
            return {"ok": False, "error": "could not write the summary file"}
        return {"ok": True, "path": path}

    async def watch(self, notify: Callable[[], Awaitable[None]]) -> None:
        if self._project is None:
            return
        loop = asyncio.get_running_loop()
        last: tuple[Any, ...] | None = None
        while True:
            current: tuple[Any, ...] | None
            try:
                current = await loop.run_in_executor(None, self._project.signature)
            except FsError:
                current = last
            if last is not None and current != last:
                await notify()
            last = current
            await asyncio.sleep(self._cfg.fs_poll_seconds)
