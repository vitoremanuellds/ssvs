## Resume
- Covers: Mission and tech stack of ssvs
- Entry points: the `ssvs` CLI (`bin/ssvs` launcher, or `python -m ssvs` via `ssvs/cli.py` + `ssvs/__main__.py`); `ssvs/config.py`, `ssvs/symlink.py`, `ssvs/init.py`, `ssvs/versions.py` (implemented)
- State: Design settled; config + symlink + init + CLI implemented (`register`, `init`, `use`, `unregister`, `list` and `current` commands)

## Mission

ssvs (Simple Software Version Switcher) is a CLI that manages versions of locally downloaded software. First target: llama.cpp releases. The user downloads version folders themselves; ssvs registers a folder of version directories and activates any one of them via a stable symlink on PATH, so switching versions is a single atomic symlink swap with no shell changes.

## Tech stack

- Python 3, stdlib `argparse` for the CLI; invoked via `python -m ssvs` (`ssvs/__main__.py` entry point, no packaging)
- JSON for per-program configs (stdlib `json`, zero third-party dependencies)
- Symlinks plus a generated `init.bash` sourced from `.bashrc` / `.zshrc`
