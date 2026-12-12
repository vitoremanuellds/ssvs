## Resume
- Covers: ssvs architecture: layout, configs, version discovery, symlink switching, commands
- Entry points: the `ssvs` CLI; the `~/.ssvs/` state directory
- State: Design settled; not implemented

## Layout

```
~/.ssvs/
├── ssvs                    # the CLI
├── init.bash               # generated PATH lines, sourced from rc files
├── configs/<program>.json  # one config per registered program
└── programs/<program>      # symlink -> active version's bin directory
```

The registered source folder stays where the user put it; ssvs never moves files.

## Config (configs/<program>.json)

Fields: `program`, `folder` (source folder holding version directories), `current` (active version name), `bin_path` (inner path relative to a version folder that holds the executables, e.g. `build/bin`). `bin_path` is explicit-only: no auto-detection; `use` fails loudly when it is missing or points somewhere without executables.

## Version discovery

Versions are the directories under `folder`, listed at runtime — no version registry, nothing to go stale when a new release folder is dropped in. Files (zips, notes) are ignored; only directories count. `use` validates the version name is an existing directory under `folder`.

## Symlink switching

`use <program> <version>` resolves `folder/<version>/<bin_path>`, validates it exists and contains at least one executable, then flips `programs/<program>` to it. PATH stays constant forever: `init.bash` puts the symlink directories on PATH, and new shells pick up a flip without re-sourcing.

## Init file

`init.bash` is generated from the configs (`register` / `use` / `unregister` regenerate it). Rc files carry one static source line with an existence guard. A `pathmunge`-style dedupe guard keeps re-sourcing from bloating PATH.

## Commands

| Command | Behavior |
|---|---|
| `register <program> <folder>` | Validate folder exists, write config, create the symlink (latest version found, or ask which), regenerate `init.bash` |
| `list [program]` | All programs with their current version, or the version directories of one program with the current one marked |
| `use <program> <version>` | Validate version directory, resolve `bin_path`, flip the symlink, regenerate `init.bash`; list the executables being exposed |
| `unregister <program>` | Remove config + symlink, regenerate `init.bash` |
