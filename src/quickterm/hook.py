"""the shell hook: add/remove the rc block, the on/off switch, and the question at the first prompt.

no questionary/rich imports in here, keeps new terminals quick.
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import sys
from pathlib import Path

NAME = "quickterm"
START = f"# >>> {NAME} >>>"
END = f"# <<< {NAME} <<<"


def flag_file() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / NAME / "disabled"


def set_enabled(enabled: bool) -> None:
    f = flag_file()
    if enabled:
        f.unlink(missing_ok=True)
    else:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.touch()


def detect_shell() -> str | None:
    name = Path(os.environ.get("SHELL", "")).name
    return name if name in ("zsh", "bash") else None


def rc_file(shell: str) -> Path:
    home = Path.home()
    if shell == "zsh":
        return Path(os.environ.get("ZDOTDIR") or home) / ".zshrc"
    if sys.platform == "darwin":
        # mac terminals open bash as a login shell, so ~/.bashrc never loads
        # and don't make .bash_profile if .profile exists, it would hide it
        for n in (".bash_profile", ".bash_login", ".profile"):
            if (home / n).exists():
                return home / n
        return home / ".bash_profile"
    return home / ".bashrc"


def render_block(shell: str, exe: str) -> str:
    """the block that goes in the rc. ${X-} everywhere so set -u doesn't blow up"""
    q = shlex.quote(exe)
    cond = (
        "[[ $- == *i* && -t 0 && -t 1"
        ' && -z "${SSH_CONNECTION-}${SSH_TTY-}${SSH_CLIENT-}"'
        ' && -z "${CLAUDECODE-}${QUICKTERM_PROMPTED-}${INSIDE_EMACS-}${TERMINAL_EMULATOR-}"'
        ' && "${TERM_PROGRAM-}" != vscode'
        f' && ! -e "${{XDG_CONFIG_HOME:-$HOME/.config}}/{NAME}/disabled"'
        f" && -x {q} ]]"
    )
    # ask at the first prompt, not while the rc loads, so ctrl-c can't skip the rest of the rc
    if shell == "zsh":
        body = (
            f"  _{NAME}_greet() {{ add-zsh-hook -d precmd _{NAME}_greet; unfunction _{NAME}_greet;"
            f" export QUICKTERM_PROMPTED=1; {q} hook; }}\n"
            f"  autoload -Uz add-zsh-hook && add-zsh-hook precmd _{NAME}_greet\n"
        )
    else:
        # only remove our own bit so other tools adding to PROMPT_COMMAND keep working
        # not tried with bash 5.1+ array PROMPT_COMMAND
        body = (
            f"  _{NAME}_greet() {{ PROMPT_COMMAND=${{PROMPT_COMMAND/_{NAME}_greet;/}};"
            f" PROMPT_COMMAND=${{PROMPT_COMMAND/_{NAME}_greet/}}; unset -f _{NAME}_greet;"
            f" export QUICKTERM_PROMPTED=1; {q} hook; }}\n"
            f'  PROMPT_COMMAND="_{NAME}_greet${{PROMPT_COMMAND:+;$PROMPT_COMMAND}}"\n'
        )
    return f"{START}\n# asks once per terminal if you want claude code. turn off: {NAME} init --disable\nif {cond}; then\n{body}fi\n{END}\n"


_BLOCK_RE = re.compile(re.escape(START) + r".*?" + re.escape(END) + r"\n?", re.S)


def _write(rc: Path, text: str) -> None:
    rc = Path(os.path.realpath(rc))  # keep symlinked dotfiles working
    tmp = rc.with_name(rc.name + f".{NAME}.tmp")
    tmp.write_text(text)
    if rc.exists():
        shutil.copymode(rc, tmp)
    os.replace(tmp, rc)


def install(shell: str, exe: str) -> Path:
    rc = rc_file(shell)
    text = rc.read_text() if rc.exists() else ""
    block = render_block(shell, exe)
    new, n = _BLOCK_RE.subn(lambda _: block, text)
    if not n:
        sep = "" if not text else ("\n" if text.endswith("\n") else "\n\n")
        new = text + sep + block
    _write(rc, new)
    set_enabled(True)
    return rc


def remove(shell: str) -> Path | None:
    rc = rc_file(shell)
    if not rc.exists():
        return None
    text = rc.read_text()
    new, n = _BLOCK_RE.subn("", text)
    if not n:
        return None
    _write(rc, new.rstrip("\n") + "\n" if new.strip() else "")
    return rc


def exe_path() -> str:
    argv0 = os.path.abspath(sys.argv[0])
    return argv0 if os.path.basename(argv0) == NAME else (shutil.which(NAME) or argv0)


def greet() -> int:
    """called from the rc block at the first prompt"""
    try:
        try:
            import termios

            termios.tcflush(0, termios.TCIFLUSH)  # throw away typeahead so it doesn't count as the answer
        except Exception:
            pass
        ans = input("Want to open Claude Code? (Y/n/skip) ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print()
        return 0
    if ans in ("", "y", "yes"):
        from . import flow

        return flow.run()
    if ans == "skip":
        set_enabled(False)
        print(f"OK, I won't ask again. Turn it back on with: {NAME} init --enable")
    return 0
