## Resume
- Covers: ssvs architecture: layout, config module, symlink module, version discovery, commands
- Entry points: the `ssvs` CLI (pending); `ssvs/config.py`, `ssvs/symlink.py` (implemented); `$SSVS_HOME` state dir (default `~/.ssvs`)
- State: Design settled; config + symlink foundations implemented (`ssvs/config.py`, `ssvs/symlink.py` + tests); CLI, init pending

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

Config schema (`configs/<program>.json`) fields: `program`, `folder` (source folder holding version directories), `current` (active version name), `bin_path` (inner path relative to a version folder that holds the executables, e.g. `build/bin`). `bin_path` is explicit-only: no auto-detection; `use` fails loudly when it is missing or points somewhere without executables.

API surface:
- `Config` — dataclass with `program`, `folder`, `current`, `bin_path`.
- `ConfigError` — raised on invalid, missing, or corrupt config.
- `base_dir()` — resolves `$SSVS_HOME`, default `~/.ssvs`.
- `configs_dir()` — `<base>/configs`, created on demand.
- `load(program)` — read a config; expands `~` on `folder` only; raises `ConfigError` if missing or corrupt.
- `save(program, config)` — atomic write via temp file + `os.replace`; no partial writes or stray temp files.
- `validate(config)` — reject empty `program`/`folder`/`bin_path` and non-string `current`.
- `list_programs()` — list registered program names from `*.json` under configs/.

Conventions: base dir from `SSVS_HOME`; configs written atomically; one JSON per program; `~` expanded at load time only (stored values kept as written).

## Version discovery

Versions are the directories under `folder`, listed at runtime — no version registry, nothing to go stale when a new release folder is dropped in. Files (zips, notes) are ignored; only directories count. `use` validates the version name is an existing directory under `folder`.

## Symlink switching

`use <program> <version>` resolves `folder/<version>/<bin_path>`, validates it exists and contains at least one executable, then flips `programs/<program>` to it. PATH stays constant forever: `init.bash` puts the symlink directories on PATH, and new shells pick up a flip without re-sourcing.

## Symlink module (`ssvs/symlink.py`)

Implements the switching behavior above: a stable symlink `programs/<program>` -> the active version's bin dir, swapped atomically.

API surface:
- `SymlinkError` — raised for invalid operations or unusable targets.
- `programs_dir()` — `<base>/programs`.
- `link_path(program)` — `programs_dir()/<program>`.
- `has_executable(directory)` — True if the dir holds a regular file with execute permission.
- `validate_target(target)` — raise `SymlinkError` if not a dir or holds no executable.
- `set_link(program, target)` — validate, then atomically point the symlink at `target` (temp symlink + `os.replace`); creates `programs/` if needed.
- `remove_link(program)` — remove the link if present (incl. dangling); no-op if absent.
- `current_target(program)` — the stored target, or `None` if no link.

Conventions: base dir from `config.base_dir()`; atomic swap via temp + `os.replace`; `SymlinkError` for failures (mirrors `ConfigError`).

## Init file

`init.bash` is generated from the configs (`register` / `use` / `unregister` regenerate it). Rc files carry one static source line with an existence guard. A `pathmunge`-style dedupe guard keeps re-sourcing from bloating PATH.

## Commands

| Command | Behavior |
|---|---|
| `register <program> <folder>` | Validate folder exists, write config, create the symlink (latest version found, or ask which), regenerate `init.bash` |
| `list [program]` | All programs with their current version, or the version directories of one program with the current one marked |
| `use <program> <version>` | Validate version directory, resolve `bin_path`, flip the symlink, regenerate `init.bash`; list the executables being exposed |
| `unregister <program>` | Remove config + symlink, regenerate `init.bash` |