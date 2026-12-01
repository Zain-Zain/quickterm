import json
import subprocess
from pathlib import Path

import pytest

from quickterm import doctor, projects


@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path.resolve() / "home"
    h.mkdir()
    monkeypatch.setenv("HOME", str(h))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(h / ".claude"))
    return h


def git(cwd, *a):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)


def test_is_project_walks_up_but_ignores_home_repo(home):
    git(home, "init", "-q")  # dotfiles-style repo in ~
    sub = home / "Desktop" / "stuff"
    sub.mkdir(parents=True)
    assert not projects.is_project(home) and not projects.is_project(sub)
    (sub / "package.json").write_text("{}")
    (sub / "src").mkdir()
    assert projects.is_project(sub / "src")


def test_session_history_and_cwd_discovery(home):
    proj = home / "Desktop" / "app"
    proj.mkdir(parents=True)
    (proj / "pyproject.toml").write_text("")
    d = home / ".claude" / "projects" / projects.re.sub(r"[^A-Za-z0-9]", "-", str(proj))
    d.mkdir(parents=True)
    (d / "s.jsonl").write_text(json.dumps({"cwd": str(proj)}) + "\n")
    assert projects.last_session_time(proj)
    assert projects.last_session_time(home) is None
    assert [p for p, _ in projects.recent_projects()] == [proj]


def test_scan_finds_projects_two_levels_down(home):
    (home / "Desktop" / "group" / "repo" / ".git").mkdir(parents=True)
    (home / "Desktop" / "node_modules" / "x" / ".git").mkdir(parents=True)
    assert [p.name for p, _ in projects.recent_projects()] == ["repo"]


def test_new_project(home):
    assert projects.new_project_error("a/b") and projects.new_project_error(".x") and projects.new_project_error("")
    path, git_ok = projects.create_project("my app")
    assert path == home / "Projects" / "my app" and (path / "CLAUDE.md").exists() and (path / ".git").exists() and git_ok
    assert projects.new_project_error("my app")


def test_checkpoint(home, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / "gitconfig"))
    repo = home / "r"
    repo.mkdir()
    git(repo, "init", "-q")
    assert projects.uncommitted(repo) is None
    (repo / "a.txt").write_text("hi")
    (repo / ".env").write_text("K=1")
    top, lines = projects.uncommitted(repo)
    assert projects.secretish(lines) == [".env"]
    assert "name/email" in projects.checkpoint(top)
    (home / "gitconfig").write_text("[user]\n name = t\n email = t@t\n")
    assert projects.checkpoint(top) is None and projects.uncommitted(repo) is None


def test_no_checkpoint_mid_merge(home):
    repo = home / "r"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / ".git" / "MERGE_HEAD").write_text("x")
    assert projects.mid_operation(repo)


def test_auth_check(tmp_path, monkeypatch):
    for k in doctor.OTHER_AUTH:
        monkeypatch.delenv(k, raising=False)
    fake = tmp_path / "claude"
    fake.write_text('#!/bin/sh\necho \'{"loggedIn": false}\'\n')
    fake.chmod(0o755)
    assert doctor.logged_in(str(fake)) is False
    fake.write_text("#!/bin/sh\nexit 3\n")  # garbage output: fail open
    assert doctor.logged_in(str(fake)) is True
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    fake.write_text('#!/bin/sh\necho \'{"loggedIn": false}\'\n')
    assert doctor.logged_in(str(fake)) is True
