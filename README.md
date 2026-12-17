# ssvs

Simple Software Version Switcher — manage versions of locally downloaded
software and switch between them with a single atomic symlink swap. No shell
changes beyond opening a new terminal.

First target: llama.cpp releases. You download the version folders yourself;
ssvs registers a folder of version directories and activates any one of them
via a stable symlink on PATH.

## Requirements

- Python 3 (stdlib only — no dependencies)
- bash or zsh (the generated init file is sourced from your rc file)

## Install

1. Put the `ssvs` package somewhere, e.g. a clone of this repo. The repo's
   `bin/ssvs` launcher runs the CLI directly — optionally put `bin/` on your
   PATH.

2. Generate the init file and print the rc source line:

       python -m ssvs init

3. Add the printed line to your `~/.bashrc` or `~/.zshrc`. With the default
   `SSVS_HOME` it looks like:

       [ -f "/home/you/.ssvs/init.bash" ] && source "/home/you/.ssvs/init.bash"

4. Open a new terminal (or source your rc file).

PATH is handled entirely by `init.bash`: it adds one symlink directory per
registered program behind a dedupe guard, so re-sourcing is safe and version
flips resolve without touching PATH again.

All state lives under `$SSVS_HOME` (default `~/.ssvs`): the generated
`init.bash`, per-program configs in `configs/`, and the active-version
symlinks in `programs/`.

## Usage

Examples use `ssvs` — either the repo's `bin/ssvs` launcher (with `bin/` on
PATH) or an alias for `python -m ssvs`.

Register a folder of version directories (no symlink yet — `use` activates):

    ssvs register llama.cpp ~/downloads/llama.cpp --bin-path build/bin

Activate a version by name or by its 1-based index from `list` (flips the
exposure atomically):

    ssvs use llama.cpp b5000
    exposed: llama, llama-cli, llama-server

    ssvs use llama.cpp 2
    exposed: llama, llama-cli, llama-server

Activate interactively — `ssvs use` with no arguments prompts for a program,
then a version; `ssvs use llama.cpp` prompts for the version only. Each picker
is a numbered list: type a number and press ENTER to select. `q` (or EOF)
cancels — nothing changes and the exit code is 1.

List all programs with their current version:

    ssvs list
    1. llama.cpp: b5000

List one program's versions, numbered newest-first, current one marked:

    ssvs list llama.cpp
    1. b5000 (current)
    2. b4000

Show the active version (`(none)` if none is active):

    ssvs current llama.cpp
    b5000

Remove a program — config and symlink, then regenerate `init.bash`:

    ssvs unregister llama.cpp

## Paging

Long lists page automatically — the default page size is your terminal height.
Controls: ENTER for the next page, `p` for the previous page, `q` to stop (or
to select, in pickers). Numbers stay global across pages, so items on page 2
are still selected by their number. A list that fits on one page prints with
no prompt; pickers show a `choice: ` prompt — type a number and press ENTER.

`--page-size N` (on `list` and `use`) forces pages of N lines; `--page-size 0`
prints everything without prompting; a negative value is rejected. When stdin
is not a terminal (pipes, cron), ssvs prints everything and never prompts —
`use` without arguments then prints the list and exits 1.

## Link modes

`register --link-mode` chooses how `programs/<program>` exposes the active
version:

- `shim` (default): a **real directory** whose entries are symlinks to the
  active version's bin files and directories. The path is genuinely real —
  `Path.resolve()` of it never leaves `$SSVS_HOME` — so external tools that
  canonicalize the path at setup time keep working across version flips.
- `symlink`: `programs/<program>` is a symlink to the version's bin directory
  (the original behavior).

Shim switches build the new contents in a staging directory, then swap via
`os.replace` (old directory aside, staging into place, old removed); a process
listing the directory mid-swap may briefly see it missing — the window is
tiny. Shim contents are symlinks, never hard links, so writes through the shim
never touch the source version's files. `unregister` removes the shim
unlink-only and refuses to recurse into real directories.

## Notes

- Versions are directories under the registered folder, discovered at runtime —
  dropping in a new release folder just works. Files (zips, notes) are ignored.
- Lists are newest-first in natural order (`b5000` before `b4000`, `v1.10`
  before `v1.9`); index `1` is the newest version.
- `bin_path` is explicit: `use` fails loudly when the resolved path is missing
  or holds no executables.
- The config is the source of truth for the active version; `current` warns if
  the symlink disagrees.