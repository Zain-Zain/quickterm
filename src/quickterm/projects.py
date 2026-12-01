"""finding projects, making new ones, and the git checkpoint"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from pathlib import Path

MARKERS = (".git", "package.json", "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod",
           "Package.swift", "pom.xml", "build.gradle", "Gemfile", "CLAUDE.md")
SCAN_ROOTS = ("Projects", "Developer", "Desktop", "Documents")
SKIP = {"node_modules", "Library", "venv", "__pycache__"}
NEW_PROJECT_DIR = "Projects"


def has_marker(p: Path) -> bool:
    return any((p / m).exists() for m in MARKERS)


def is_project(path: Path) -> bool:
    """path or one of its parents looks like a project. ~ itself never counts (dotfiles repos)"""
    home = Path.home().resolve()
    for p in (path, *path.parents):
        if p == home or p == p.parent:
            return False
        if has_marker(p):
            return True
    return False


def _projects_dir() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


def _newest_session(d: Path) -> Path | None:
    try:
        return max(d.glob("*.jsonl"), key=lambda f: f.stat().st_mtime, default=None)
    except OSError:
        return None


def last_session_time(path: Path) -> float | None:
    # very long paths get hashed by claude, so Continue just won't show for those
    d = _projects_dir() / re.sub(r"[^A-Za-z0-9]", "-", str(path))
    f = _newest_session(d)
    return f.stat().st_mtime if f else None


def ago(ts: float) -> str:
    s = max(0, time.time() - ts)
    for unit, n in (("day", 86400), ("hour", 3600), ("minute", 60)):
        if s >= n:
            k = int(s // n)
            return f"{k} {unit}{'s' if k != 1 else ''} ago"
    return "just now"


def _session_cwd(f: Path) -> str | None:
    try:
        with f.open() as fh:
            for _, line in zip(range(20), fh):
                cwd = json.loads(line).get("cwd")
                if cwd:
                    return cwd
    except (OSError, ValueError, AttributeError):
        pass
    return None


def recent_projects(limit: int = 15, budget: float = 1.5) -> list[tuple[Path, float]]:
    """newest first. session history first (no mac folder prompts), then a quick scan with a time limit"""
    home = Path.home().resolve()
    found: dict[Path, float] = {}
    try:
        for d in _projects_dir().iterdir():
            f = _newest_session(d)
            cwd = _session_cwd(f) if f else None
            if cwd and Path(cwd).is_dir() and Path(cwd).resolve() != home and is_project(Path(cwd)):
                found[Path(cwd)] = max(found.get(Path(cwd), 0), f.stat().st_mtime)
    except OSError:
        pass

    deadline = time.monotonic() + budget
    for root in SCAN_ROOTS:
        for p in _scan(home / root, 2, deadline):
            try:
                found.setdefault(p, (p / ".git" if (p / ".git").exists() else p).stat().st_mtime)
            except OSError:
                pass
    return sorted(found.items(), key=lambda kv: kv[1], reverse=True)[:limit]


def _scan(d: Path, depth: int, deadline: float):
    if depth == 0 or time.monotonic() > deadline:
        return
    try:
        entries = [e for e in os.scandir(d) if e.is_dir() and not e.name.startswith(".") and e.name not in SKIP]
    except OSError:  # missing, or mac privacy said no
        return
    for e in entries:
        p = Path(e.path)
        if has_marker(p):
            yield p
        else:
            yield from _scan(p, depth - 1, deadline)


def new_project_error(name: str) -> str | None:
    """None if the name is fine, otherwise the error text (the prompt validates with this too)"""
    if not name or name[0] in ".-" or "/" in name or "\0" in name:
        return "Use a plain name: no slashes, and don't start with . or -"
    if (Path.home() / NEW_PROJECT_DIR / name).exists():
        return f"~/{NEW_PROJECT_DIR}/{name} already exists"
    return None


def create_project(name: str) -> tuple[Path, bool]:
    path = Path.home() / NEW_PROJECT_DIR / name
    path.mkdir(parents=True)
    (path / "CLAUDE.md").write_text(
        f"# {name}\n\nThis is a brand-new project.\n\n"
        "I'm a beginner. Explain what you're doing in plain language, "
        "and ask me before making big changes.\n"
    )
    return path, _git(path, "init", "-q") is not None


def _git(path: Path, *args: str) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.rstrip("\n") if r.returncode == 0 else None  # no strip(), " M file" starts with a space


def uncommitted(path: Path) -> tuple[Path, list[str]] | None:
    """(repo root, changed lines) if there is unsaved work, else None. never ~ itself"""
    top = _git(path, "rev-parse", "--show-toplevel")
    if not top or Path(top).resolve() == Path.home().resolve():
        return None
    status = _git(path, "status", "--porcelain")
    return (Path(top), status.splitlines()) if status else None


def mid_operation(top: Path) -> bool:
    """merge/rebase/etc in progress. git add -A would mark conflicts as resolved"""
    for n in ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply"):
        p = _git(top, "rev-parse", "--git-path", n)
        if p and (top / p).exists():
            return True
    return False


def secretish(lines: list[str]) -> list[str]:
    return [l[3:] for l in lines if re.match(r"^\?\? (.*/)?(\.env[^/]*|[^/]*\.pem|id_(rsa|ed25519)[^/]*)$", l)]


def checkpoint(top: Path) -> str | None:
    """commit everything. None if it worked, otherwise why not"""
    if not (_git(top, "config", "user.name") and _git(top, "config", "user.email")):
        return "git doesn't know your name/email yet (git config --global user.name / user.email)"
    if _git(top, "add", "-A") is None:
        return "git add failed"
    if _git(top, "-c", "commit.gpgsign=false", "commit", "--no-verify", "-q", "-m", "checkpoint before Claude session") is None:
        _git(top, "reset", "-q")  # unstage again so the repo is how we found it
        return "git commit failed"
    return None
