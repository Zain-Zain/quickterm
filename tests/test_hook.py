import pytest

from quickterm import hook


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.delenv("ZDOTDIR", raising=False)
    return tmp_path


def test_install_appends_and_is_idempotent(home):
    rc = home / ".zshrc"
    rc.write_text("export A=1")  # no trailing newline
    hook.install("zsh", "/x/quickterm")
    hook.install("zsh", "/y/quickterm")
    text = rc.read_text()
    assert text.startswith("export A=1\n")
    assert text.count(hook.START) == 1 and "/y/quickterm" in text and "/x/quickterm" not in text


def test_remove_restores_file(home):
    rc = home / ".zshrc"
    rc.write_text("export A=1\n")
    hook.install("zsh", "/x/quickterm")
    hook.remove("zsh")
    assert rc.read_text().strip() == "export A=1"
    assert hook.remove("zsh") is None


def test_symlinked_rc_stays_a_symlink(home):
    real = home / "dotfiles" / "zshrc"
    real.parent.mkdir()
    real.write_text("# mine\n")
    (home / ".zshrc").symlink_to(real)
    hook.install("zsh", "/x/quickterm")
    assert (home / ".zshrc").is_symlink() and hook.START in real.read_text()


def test_enable_disable(home):
    hook.set_enabled(False)
    assert hook.flag_file().exists()
    hook.set_enabled(True)
    assert not hook.flag_file().exists()


def test_path_with_space_is_quoted():
    assert "'/a b/quickterm'" in hook.render_block("bash", "/a b/quickterm")


def test_bash_rc_choice_on_mac(home, monkeypatch):
    monkeypatch.setattr(hook.sys, "platform", "darwin")
    assert hook.rc_file("bash") == home / ".bash_profile"
    (home / ".profile").write_text("")
    assert hook.rc_file("bash") == home / ".profile"
