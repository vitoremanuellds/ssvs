## Resume
- Covers: Implementation spec for ssvs — design decisions, invariants, config schema, command contracts, edge cases, acceptance criteria
- Entry points: architecture.md (layout + commands), project.md (mission + stack)
- State: Design spec complete; config + symlink + init + CLI implemented (`ssvs/cli.py`; `register`, `init`, `use`, `unregister`, `list` and `current` commands)

## Purpose

ssvs is a dependency-free Python CLI that switches between locally downloaded software versions by repointing a stable symlink on PATH. This spec is what a fresh implementer needs to build it faithfully without re-deciding settled questions.

## Design decisions (settled — do not re-litigate)

| Decision | Choice | Why |
|---|---|---|
| Version source | List directories under the registered folder at runtime | No registry to go stale; dropping a new folder just works |
| What counts as a version | Directories only | Kills zips / notes / `.DS_Store` noise in one rule |
| Activation | Symlink `programs/<program>` -> `<version>/<bin_path>` | One stable PATH entry; switching is an atomic swap |
| bin_path discovery | Explicit config field only; no auto-detect | Predictable; keeps v1 simple; detection deferred |
| Config format | JSON (stdlib) | Zero dependencies; human-editable |
| PATH wiring | Generated `init.bash` sourced from rc | The rc line never changes; mutations regenerate the file |
| Language | Python 3 + argparse | Stdlib-only; fast to iterate |
| Base directory | `$SSVS_HOME` env var, default `~/.ssvs` | Keeps the real home untouched in tests; single source of truth for all paths |

## Invariants (must hold after every operation)

- PATH contains the symlink directories, never real version paths; flipping a symlink needs no re-source.
- A version is only ever a directory under the registered folder.
- `use` never points the symlink at a path lacking at least one executable.
- Configs are the source of truth for `current`; the symlink reflects it.
- `init.bash` is always regenerable from configs alone.

## Config schema (`configs/<program>.json`)

| Field | Type | Notes |
|---|---|---|
| `program` | string | Matches the filename without `.json` |
| `folder` | string | Source folder; stored resolved absolute at register; `~` expanded at load for hand-edited values |
| `current` | string or null | Active version dir name; null until first `use` |
| `bin_path` | string | Inner path relative to a version folder holding executables, e.g. `build/bin` |

## Command contracts

Each command validates before mutating and fails loudly with a clear message; none silently half-applies.

- **register** — folder must exist and the program must not already be registered; folder is stored as a resolved absolute path (`~` and relative paths like `.` expanded); takes an optional `--bin-path` (default `.`); writes config and regenerates `init.bash`; creates no symlink (`use` activates).
- **list** — read-only; never mutates; prints each program's current version (or `(none)`), or one program's numbered version list (`<i>. <version>`, current marked); surfaces a missing folder as a warning.
- **use** — the arg is a version name or a 1-based index into the sorted version list (name wins on numeric clash; out-of-range or empty-folder errors); the resolved version must be an existing dir; resolved `bin_path` must exist and contain ≥1 executable; flips the symlink atomically, updates `current`, regenerates `init.bash`, prints the exposed executables (`exposed: <names>`).
- **unregister** — removes config + symlink, regenerates `init.bash`; fails if the program is not registered (nothing changed).
- **current** — read-only; prints the active version (`(none)` if none is active); config wins over the symlink, warning on stderr when they disagree.

## Edge cases to handle

- Dangling symlink when no version is active (right after register with no versions, or before first `use`).
- Config and symlink disagreeing on `current` — config wins; `current` warns on stderr.
- Corrupt or missing config file — report clearly, do not crash.
- Re-registering an already-registered program — refuse (point to `unregister`).
- Re-sourcing `init.bash` must not duplicate PATH entries (pathmunge dedupe).
- Folder moved or renamed after registration — surface the broken path on the next `use` / `list`.

## Out of scope (phase 2+, not in v1)

GitHub releases API / `latest` query, auto-download, checksums / integrity, shell completion, symlink health check.

## Acceptance criteria (v1 done)

- `register`, `use`, `list`, `unregister`, `current` all work end-to-end on a fake folder of version dirs.
- Switching versions changes which executables resolve on PATH with no shell change beyond opening a new terminal.
- No third-party imports; runs on stock Python 3.
- Every error path produces a clear message and leaves state consistent.
