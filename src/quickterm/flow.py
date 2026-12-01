"""the menus, then hand the terminal over to claude"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from . import doctor, projects, ui

STARTERS = [
    ("Just open Claude", ""),  # questionary turns None into the title, so use ""
    ("Explain how this project is structured", "Explain how this project is structured"),
    ("Help me set up and run this project", "Help me set up and run this project"),
    ("Type my own first message…", "custom"),
]


def pretty(p: Path) -> str:
    try:
        return "~/" + str(p.relative_to(Path.home()))
    except ValueError:
        return str(p)


def launch(claude: str, root: Path, flags: list[str], prompt: str | None = None) -> int:
    os.chdir(root)
    argv = ["claude", *flags]
    if prompt:
        # a leading "-" would look like a flag
        argv.append(f"Task: {prompt}" if prompt.startswith("-") else prompt)
    ui.say(f"[dim]Opening Claude in {pretty(root)}[/]")
    os.execv(claude, argv)  # replaces this process so claude gets the terminal


def project_menu(claude: str, root: Path) -> int:
    last = projects.last_session_time(root)
    choices = []
    if last:
        choices.append((f"Continue last session ({projects.ago(last)})", ["--continue"]))
    choices += [
        ("Start a fresh session", []),
        ("Explore safely, no file edits (plan mode)", ["--permission-mode", "plan"]),
    ]
    flags = ui.select(f"{pretty(root)}: what now?", choices)

    prompt = None
    if flags != ["--continue"]:
        prompt = ui.select("Where do you want to start?", STARTERS)
        if prompt == "custom":
            prompt = ui.text("What should Claude do first?")
    if flags[:1] != ["--permission-mode"]:
        offer_checkpoint(root)
    return launch(claude, root, flags, prompt)


def offer_checkpoint(root: Path) -> None:
    dirty = projects.uncommitted(root)
    if not dirty:
        return
    top, lines = dirty
    if projects.mid_operation(top):
        ui.say("[yellow]A merge or rebase is in progress, so I won't make a checkpoint.[/]")
        return
    ui.say(f"You have {len(lines)} unsaved change(s):\n" + "\n".join("  " + l for l in lines[:10]) + ("\n  …" if len(lines) > 10 else ""))
    risky = projects.secretish(lines)
    if risky:
        ui.say(f"[yellow]Careful: this would also save {', '.join(risky)}, which may hold secrets.[/]")
    if ui.confirm("Save a quick backup checkpoint before Claude edits files?", default=not risky):
        err = projects.checkpoint(top)
        ui.say(f"[yellow]No checkpoint: {err}[/]" if err else "[green]Checkpoint saved.[/] To undo it later: git reset --soft HEAD~1")


def home_menu(claude: str) -> int:
    while True:
        pick = ui.select("What would you like to do?", [
            ("Open a recent project", "recent"),
            ("Start a new project from scratch", "new"),
            ("Open normal terminal", "quit"),
        ])
        if pick == "quit":
            return 0
        if pick == "recent":
            ui.say("[dim]Looking for projects…[/]")
            found = projects.recent_projects()
            if not found:
                ui.say("No projects found in ~/Projects, ~/Developer, ~/Desktop or ~/Documents, or in Claude's history.")
                continue
            choices = [(f"{pretty(p)}  [{projects.ago(t)}]", p) for p, t in found] + [("← Back", "")]
            root = ui.select("Which project?", choices)
            if root:
                return project_menu(claude, root)
        else:
            name = ui.text(f"Project name? (made in ~/{projects.NEW_PROJECT_DIR})",
                           validate=lambda n: projects.new_project_error(n.strip()) or True)
            path, git_ok = projects.create_project(name)
            ui.say(f"[green]Created {pretty(path)}[/]" + ("" if git_ok else " [yellow](git isn't available, so no repo yet)[/]"))
            return launch(claude, path, [])


def run() -> int:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("quickterm needs an interactive terminal.", file=sys.stderr)
        return 1
    claude = doctor.ensure_claude()
    if not claude:
        return 1
    cwd = Path.cwd()
    return project_menu(claude, cwd) if projects.is_project(cwd) else home_menu(claude)
