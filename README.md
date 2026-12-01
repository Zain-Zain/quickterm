# quickterm - macos

Quick terminal for claude, type quickterm or y/n

## Install


```bash
brew install uv
```

From the folder, pick:

```bash
uv tool install -e .
```

```bash
pipx install -e .
```

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e .
```

Check it works, then turn on the terminal prompt:

```bash
quickterm --help
quickterm init
```