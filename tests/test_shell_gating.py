"""source the real block in real zsh/bash (in a pty) and check when it fires"""
import os
import pty
import select
import shutil
import subprocess

import pytest

from quickterm import hook

SHELLS = [s for s in ("zsh", "bash") if shutil.which(s)]


def run_shell(shell, tmp_path, rc_head="", env_extra=None, rc_tail="echo RC_DONE\n", tty_out=True, flag=False, stdin=b"exit\n"):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    fake = tmp_path / "quickterm"
    fake.write_text("#!/bin/sh\necho GREETED\n")
    fake.chmod(0o755)
    rc = home / (".zshrc" if shell == "zsh" else ".bashrc")
    rc.write_text(rc_head + hook.render_block(shell, str(fake)) + rc_tail)
    if flag:
        (home / ".config" / "quickterm").mkdir(parents=True)
        (home / ".config" / "quickterm" / "disabled").touch()
    env = {"PATH": os.environ["PATH"], "HOME": str(home), "ZDOTDIR": str(home), "TERM": "xterm", **(env_extra or {})}
    m, s = pty.openpty()
    outfile = tmp_path / "stdout.txt"
    out_fd = s if tty_out else open(outfile, "w")
    p = subprocess.Popen([shutil.which(shell), "-i"], stdin=s, stdout=out_fd, stderr=s, env=env, start_new_session=True)
    os.close(s)
    os.write(m, stdin)
    out = b""
    while select.select([m], [], [], 10)[0]:
        try:
            chunk = os.read(m, 4096)
        except OSError:
            break
        if not chunk:
            break
        out += chunk
    try:
        p.wait(10)
    except subprocess.TimeoutExpired:
        p.kill()
        raise
    return out.decode(errors="replace") + (outfile.read_text() if not tty_out else "")


@pytest.mark.parametrize("shell", SHELLS)
def test_fires_at_first_prompt_after_rc_finishes(shell, tmp_path):
    out = run_shell(shell, tmp_path)
    assert "GREETED" in out and out.index("RC_DONE") < out.index("GREETED")


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("env", [
    {"SSH_CONNECTION": "1 2 3 4"}, {"SSH_TTY": "/dev/ttys001"}, {"CLAUDECODE": "1"},
    {"QUICKTERM_PROMPTED": "1"}, {"TERM_PROGRAM": "vscode"}, {"TERMINAL_EMULATOR": "JetBrains"},
])
def test_stays_quiet(shell, env, tmp_path):
    out = run_shell(shell, tmp_path, env_extra=env)
    assert "RC_DONE" in out and "GREETED" not in out


@pytest.mark.parametrize("shell", SHELLS)
def test_quiet_when_disabled_or_stdout_not_tty(shell, tmp_path):
    assert "GREETED" not in run_shell(shell, tmp_path, flag=True)
    assert "GREETED" not in run_shell(shell, tmp_path, tty_out=False)


@pytest.mark.parametrize("shell", SHELLS)
def test_survives_nounset(shell, tmp_path):
    head = "set -u\n" if shell == "bash" else "setopt nounset\n"
    out = run_shell(shell, tmp_path, rc_head=head)
    assert "GREETED" in out and "not set" not in out and "unbound" not in out


def test_bash_keeps_prompt_command_added_before_and_after(tmp_path):
    if "bash" not in SHELLS:
        pytest.skip("no bash")
    out = run_shell("bash", tmp_path, rc_head="PROMPT_COMMAND='echo PC_OLD'\n",
                    rc_tail='PROMPT_COMMAND="${PROMPT_COMMAND};echo PC_LATE"\n', stdin=b"\nexit\n")
    assert out.count("GREETED") == 1
    assert out.count("PC_OLD") >= 2 and out.count("PC_LATE") >= 2  # still there at the 2nd prompt
