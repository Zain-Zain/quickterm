"""is claude installed and signed in? offer to fix it if not"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from . import ui

INSTALL_CMD = "curl -fsSL https://claude.ai/install.sh | bash"
LOCAL_BIN = Path.home() / ".local" / "bin"
# if one of these is set they sign in another way, and auth status would say not logged in
OTHER_AUTH = ("ANTHROPIC_API_KEY", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX")


def find_claude() -> str | None:
    # the installer puts claude in ~/.local/bin, which this PATH might not have yet
    return shutil.which("claude") or shutil.which("claude", path=str(LOCAL_BIN))


def logged_in(claude: str) -> bool:
    if any(os.environ.get(k) for k in OTHER_AUTH):
        return True
    try:
        r = subprocess.run([claude, "auth", "status"], capture_output=True, text=True, timeout=10)
        return bool(json.loads(r.stdout).get("loggedIn", True))
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return True  # can't tell, so don't block. claude's own login will catch it


def ensure_claude() -> str | None:
    """path to a working claude, or None if they said no or it failed"""
    claude = find_claude()
    if not claude:
        if not ui.confirm("Claude Code isn't installed yet. Install it now?"):
            return None
        ui.say(f"[dim]Running: {INSTALL_CMD}[/]")
        rc = subprocess.run(["bash", "-c", f"set -o pipefail; {INSTALL_CMD}"]).returncode
        claude = find_claude()
        if rc or not claude:
            ui.say("[red]The install didn't finish.[/] Try it yourself in a terminal:\n  " + INSTALL_CMD)
            return None
        if str(LOCAL_BIN) not in os.environ.get("PATH", "").split(os.pathsep):
            ui.say(f'[yellow]Add this line to your shell config so `claude` works everywhere:[/]\n  export PATH="{LOCAL_BIN}:$PATH"')

    if not logged_in(claude):
        ui.say("You're not signed in yet. Claude will open a browser window to log in.")
        if not ui.confirm("Sign in now?"):
            return None
        subprocess.run([claude, "auth", "login"])
        if not logged_in(claude):
            ui.say("[red]Still not signed in.[/] Run `claude auth login` and try again.")
            return None
    return claude
