## Resume
- Covers: Mission and tech stack of ssvs
- Entry points: the `ssvs` CLI (planned); `ssvs/config.py`, `ssvs/symlink.py`, `ssvs/init.py` (implemented)
- State: Design settled; config + symlink + init foundations implemented; CLI pending

## Mission

ssvs (Simple Software Version Switcher) is a CLI that manages versions of locally downloaded software. First target: llama.cpp releases. The user downloads version folders themselves; ssvs registers a folder of version directories and activates any one of them via a stable symlink on PATH, so switching versions is a single atomic symlink swap with no shell changes.

## Tech stack

- Python 3, stdlib `argparse` for the CLI
- JSON for per-program configs (stdlib `json`, zero third-party dependencies)
- Symlinks plus a generated `init.bash` sourced from `.bashrc` / `.zshrc`
