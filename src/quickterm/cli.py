"""entry point. kept light, questionary/rich only load when a menu shows up"""
from __future__ import annotations

import argparse
import sys

from . import hook


def _init(a: argparse.Namespace) -> int:
    if a.enable or a.disable:
        hook.set_enabled(a.enable)
        print("Terminal prompt is on." if a.enable else f"Terminal prompt is off. Turn it on: {hook.NAME} init --enable")
        return 0
    shell = a.shell or hook.detect_shell()
    if not shell:
        print("I only know zsh and bash. Re-run with --shell zsh or --shell bash.", file=sys.stderr)
        return 1
    try:
        if a.remove:
            rc = hook.remove(shell)
            print(f"Removed the hook from {rc}." if rc else "No hook found, nothing to remove.")
        else:
            rc = hook.install(shell, hook.exe_path())
            print(f"Added the hook to {rc}. Open a new terminal tab to try it.")
            print(f"Turn it off any time: {hook.NAME} init --disable (running init again turns it back on)")
    except OSError as e:
        print(f"Couldn't edit the shell config: {e}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog=hook.NAME, description="A friendly launcher for Claude Code.")
    sub = p.add_subparsers(dest="cmd")
    i = sub.add_parser("init", help="ask 'Want to open Claude Code?' when a terminal opens")
    g = i.add_mutually_exclusive_group()
    g.add_argument("--enable", action="store_true", help="turn the terminal prompt back on")
    g.add_argument("--disable", action="store_true", help="turn the terminal prompt off")
    g.add_argument("--remove", action="store_true", help="delete the hook from your shell config")
    i.add_argument("--shell", choices=["zsh", "bash"], help="default: the shell you're using")
    sub.add_parser("hook")  # only the rc block calls this
    a = p.parse_args(argv)

    try:
        if a.cmd == "init":
            return _init(a)
        if a.cmd == "hook":
            return hook.greet()
        from . import flow

        return flow.run()
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())
