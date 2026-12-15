## Resume
- Covers: ssvs architecture: layout, config module, symlink module, init module, cli module, version discovery, commands
- Entry points: the `ssvs` CLI (`bin/ssvs` launcher or `python -m ssvs`; `ssvs/cli.py` + `ssvs/__main__.py`); `ssvs/config.py`, `ssvs/symlink.py`, `ssvs/init.py`, `ssvs/versions.py` (implemented); `$SSVS_HOME` state dir (default `~/.ssvs`)
- State: Design settled; config + symlink + init + CLI implemented with two link modes (`shim` default, `symlink`) (`ssvs/cli.py`, `ssvs/__main__.py` + tests; `register`, `init`, `use`, `unregister`, `list` and `current` commands)

## Layout

```
$SSVS_HOME/               # default ~/.ssvs; overridable via the SSVS_HOME env var
├── ssvs                    # the CLI
├── init.bash               # generated PATH lines, sourced from rc files
├── configs/<program>.json  # one config per registered program
└── programs/<program>      # symlink -> active version's bin directory
```

The base directory resolves from the `SSVS_HOME` environment variable, defaulting to `~/.ssvs`; all path helpers derive from it. The registered source folder stays where the user put it; ssvs never moves files.

## Config module (`ssvs/config.py`)

Config schema (`configs/<program>.json`) fields: `program`, `folder` (source folder holding version directories), `current` (active version name), `bin_path` (inner path relative to a version folder that holds the executables, e.g. `build/bin`), `link_mode` (`"shim"` default or `"symlink"`). `bin_path` is explicit-only: no auto-detection; `use` fails loudly when it is missing or points somewhere without executables. `link_mode` is validated on load and save; a config JSON without the key loads as `"shim"`.

API surface:
- `Config` — dataclass with `program`, `folder`, `current`, `bin_path`.
- `ConfigError` — raised on invalid, missing, or corrupt config.
- `base_dir()` — resolves `$SSVS_HOME`, default `~/.ssvs`.
- `configs_dir()` — `<base>/configs`, created on demand.
- `load(program)` — read a config; expands `~` on `folder` only; raises `ConfigError` if missing or corrupt.
- `save(program, config)` — atomic write via temp file + `os.replace`; no partial writes or stray temp files.
- `delete(program)` — remove a config; raises `ConfigError` if missing (mirrors `load`).
- `LINK_MODES` — the allowed `link_mode` values: `("symlink", "shim")`.
- `validate(config)` — reject empty `program`/`folder`/`bin_path`, non-string `current`, and `link_mode` outside `LINK_MODES`.
- `list_programs()` — list registered program names from `*.json` under configs/.

Conventions: base dir from `SSVS_HOME`; configs written atomically; one JSON per program; `register` stores `folder` as a resolved absolute path (`~` and relative paths like `.` expanded at register time); `load` still expands `~` on hand-edited configs.

## Version discovery

Versions are the directories under `folder`, listed at runtime — no version registry, nothing to go stale when a new release folder is dropped in. Files (zips, notes) are ignored; only directories count. `use` validates the version name is an existing directory under `folder`.

Implemented by `ssvs/versions.py`: `list_versions(folder) -> list[str]` returns the sorted directory names under `folder` (files ignored; `[]` if the folder is missing or empty).

## Version exposure (link modes)

`use <program> <version>` resolves `folder/<version>/<bin_path>`, validates it exists and contains at least one executable, then exposes it per the config's `link_mode`:

- `symlink` — flips the `programs/<program>` symlink at the bin dir (atomic: temp symlink + `os.replace`).
- `shim` (default) — populates `programs/<program>` as a **real directory** whose entries are symlinks to every bin-dir entry (regular files, executable or not, and subdirectories). The directory path is genuinely real, so `Path.resolve()` of it never leaves `$SSVS_HOME` — external tools that canonicalize the path at setup time keep working across version flips.

PATH stays constant forever: `init.bash` puts the `programs/<program>` entries on PATH (mode-independent), and new shells pick up a flip without re-sourcing.

## Symlink module (`ssvs/symlink.py`)

Implements the switching behavior above: a stable symlink `programs/<program>` -> the active version's bin dir, swapped atomically.

API surface:
- `SymlinkError` — raised for invalid operations or unusable targets.
- `programs_dir()` — `<base>/programs`.
- `link_path(program)` — `programs_dir()/<program>`.
- `has_executable(directory)` — True if the dir holds a regular file with execute permission.
- `list_executables(directory)` — sorted names of the executable regular files in `directory`; empty list if missing or empty.
- `validate_target(target)` — raise `SymlinkError` if not a dir or holds no executable.
- `set_link(program, target)` — validate, then atomically point the symlink at `target` (temp symlink + `os.replace`); creates `programs/` if needed.
- `remove_link(program)` — remove the link if present (incl. dangling); no-op if absent.
- `set_shim(program, target)` — populate `programs/<program>` as a real directory of symlinks to every `target` entry; builds in `.<program>.shim.tmp`, then swaps atomically (existing path aside to `.<program>.old`, staging into place, `.old` removed); auto-cleans crash leftovers unlink-only; staging failure leaves an existing shim untouched. The swap window where the directory is missing is tiny.
- `remove_shim(program)` — unlink the shim's entries then `rmdir`; refuse (raise) on real directories inside; idempotent.
- `shim_matches(program, bin_dir)` — True only when the path is a real directory, non-empty, and every entry resolves under `bin_dir`.
- `current_target(program)` — the stored target, or `None` if no link.

Conventions: base dir from `config.base_dir()`; atomic swap via temp + `os.replace`; `SymlinkError` for failures (mirrors `ConfigError`); shim contents are symlinks, never hard links (shared inodes would let writes mutate source files); removal is unlink-only and never recurse-deletes real directories.

## Init file (`ssvs/init.py`)

`init.bash` is generated from the configs (`register` / `use` / `unregister` regenerate it). Rc files carry one static source line with an existence guard. A `pathmunge`-style dedupe guard keeps re-sourcing from bloating PATH.

API surface:
- `init_path()` — `<base>/init.bash`.
- `pathmunge_line(directory)` — a `ssvs_pathmunge "<dir>"` line.
- `render(program_dirs)` — full content: header + `ssvs_pathmunge` dedupe function + one line per dir.
- `generate()` — rebuild from `config.list_programs()` (one `programs/<program>` line each), atomic write via temp + `os.replace`; returns the path.
- `rc_source_line()` — the guarded rc source line (`[ -f <path> ] && source <path>`).

Conventions: generated file marked "generated by ssvs; do not edit"; absolute paths resolved from `base_dir()`; one PATH entry per registered program; dedupe via a POSIX `case ":$PATH:"` guard (no external commands).

## CLI module (`ssvs/cli.py` + `ssvs/__main__.py`)

The command-line interface: argparse subcommand dispatch over the foundation modules. `python -m ssvs` runs `ssvs/__main__.py`, which calls `cli.main()`. `bin/ssvs` (repo root, executable) is a launcher: it resolves the repo root from its own location and execs `python3 -m ssvs "$@"` with `PYTHONPATH` set to the root, preserving the caller's cwd.

API surface:
- `build_parser()` — the argparse parser with the `register`, `init`, `use`, `unregister`, `list` and `current` subcommands; each wires `set_defaults(handler=...)`.
- `main(argv=None)` — parse, dispatch to the handler, and map `ConfigError` / `SymlinkError` / `OSError` / `ValueError` to `ssvs: <msg>` on stderr with exit code 1; success exits 0.
- `_cmd_register(args)` — validate the folder is a directory and store it resolved to an absolute path, refuse an already-registered program, write the config (`--bin-path`, default `.`; `--link-mode`, default `shim`), regenerate `init.bash`; creates no exposure (use activates).
- `_cmd_init(args)` — regenerate `init.bash` and print the rc source line.
- `_cmd_use(args)` — load the config; resolve the arg as a version name or a 1-based index into the sorted version list (name wins on numeric clash; out-of-range/empty-folder errors); validate the version dir, resolve `folder/<version>/<bin_path>`, expose per `link_mode` (`set_shim` or `set_link`), set `current` to the resolved name, regenerate `init.bash`, print the exposed executables (unchanged: `list_executables` of the resolved bin dir).
- `_cmd_unregister(args)` — load the config (errors if unregistered), remove the exposure per `link_mode` (`remove_shim` or `remove_link`), delete the config, regenerate `init.bash`; print `unregistered <program>`.
- `_cmd_list(args)` — read-only: with no program, print each registered program's current version (or `(none)`); with a program, print its numbered version list (`<i>. <version>`, current marked), or warn on a missing folder.
- `_cmd_current(args)` — read-only: print the config's `current` version (or `(none)`); verify the exposure per `link_mode` — shim: `shim_matches` against `folder/<current>/<bin_path>`; symlink: stored target equals the expected path; warn on stderr (noun follows the mode) when they disagree — config wins, exit 0.

Conventions: handlers are `_cmd_<name>(args) -> int` wired via `set_defaults(handler=...)`; they raise typed exceptions and `main()` maps them to exit codes; all state resolves under `SSVS_HOME`.

## Commands

| Command | Behavior |
|---|---|
| `register <program> <folder> [--bin-path PATH] [--link-mode MODE]` | Validate folder exists, refuse an already-registered program, write config (`bin_path` default `.`; `link_mode` via `--link-mode`, default `shim`), regenerate `init.bash`; no exposure (`use` activates) |
| `list [program]` | All programs with their current version (or `(none)`), or one program's numbered version list (`<i>. <version>`, current marked); warns on a missing folder |
| `use <program> <version-or-index>` | Accept a version name or a 1-based index into the sorted list (name wins on numeric clash); validate the version dir, resolve `folder/<version>/<bin_path>`, expose per `link_mode` (shim build + swap, or symlink flip), set `current`, regenerate `init.bash`; print `exposed: <names>` |
| `unregister <program>` | Remove config + exposure per `link_mode`, regenerate `init.bash` |
| `current <program>` | Read-only: print the active version (`(none)` if none active); verify the exposure per `link_mode`, warning on stderr when it disagrees; config wins |