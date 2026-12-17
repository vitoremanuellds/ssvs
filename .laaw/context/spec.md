## Resume
- Covers: Implementation spec for ssvs — design decisions, invariants, config schema, command contracts, edge cases, acceptance criteria
- Entry points: architecture.md (layout + commands), project.md (mission + stack)
- State: Design spec complete; config + symlink + init + CLI implemented with two link modes (`shim` default, `symlink`) and a stdlib pager — interactive `use` pickers, paginated lists (`ssvs/cli.py`, `ssvs/pager.py`; `register`, `init`, `use`, `unregister`, `list` and `current` commands)

## Purpose

ssvs is a dependency-free Python CLI that switches between locally downloaded software versions by repointing a stable path on PATH — a symlink, or (default) a shim: a real directory of symlinks into the active version's bin dir. This spec is what a fresh implementer needs to build it faithfully without re-deciding settled questions.

## Design decisions (settled — do not re-litigate)

| Decision | Choice | Why |
|---|---|---|
| Version source | List directories under the registered folder at runtime | No registry to go stale; dropping a new folder just works |
| What counts as a version | Directories only | Kills zips / notes / `.DS_Store` noise in one rule |
| Activation | `programs/<program>` per `link_mode`: symlink -> `<version>/<bin_path>`, or a shim dir of symlinks | One stable PATH entry; switching is an atomic swap; the shim path is genuinely real, so tools that canonicalize it keep working across flips |
| Shim contents | One symlink per bin-dir entry (every regular file and subdirectory); never hard links | Shared inodes would let writes through the shim mutate a version's files |
| bin_path discovery | Explicit config field only; no auto-detect | Predictable; keeps v1 simple; detection deferred |
| Config format | JSON (stdlib) | Zero dependencies; human-editable |
| PATH wiring | Generated `init.bash` sourced from rc | The rc line never changes; mutations regenerate the file |
| Language | Python 3 + argparse | Stdlib-only; fast to iterate |
| Base directory | `$SSVS_HOME` env var, default `~/.ssvs` | Keeps the real home untouched in tests; single source of truth for all paths |
| Version ordering | Newest-first natural order: digit runs compared numerically; index 1 = newest | `b5000` before `b4000`, `v1.10` before `v1.9`; deterministic tie-break by full name; mtime ordering rejected (unreliable) |
| Paging / selection | Line-based pager: ENTER next, `p` prev, `q` stop, number + ENTER selects; no raw mode, no arrow-key TUI | Stdlib-only, pipeable, testable; number input over arrow keys (TUI deferred) |

## Invariants (must hold after every operation)

- PATH contains only the stable `programs/` entries, never real version paths; flipping a version needs no re-source.
- A version is only ever a directory under the registered folder.
- `use` never exposes a path lacking at least one executable (both link modes validate).
- Shim entries are symlinks, never hard links: writes through the shim never mutate a version's files.
- Configs are the source of truth for `current`; the exposure reflects it.
- `init.bash` is always regenerable from configs alone.

## Config schema (`configs/<program>.json`)

| Field | Type | Notes |
|---|---|---|
| `program` | string | Matches the filename without `.json` |
| `folder` | string | Source folder; stored resolved absolute at register; `~` expanded at load for hand-edited values |
| `current` | string or null | Active version dir name; null until first `use` |
| `bin_path` | string | Inner path relative to a version folder holding executables, e.g. `build/bin` |
| `link_mode` | string | `"shim"` (default) or `"symlink"`; missing key loads as `"shim"`; validated on load/save |

## Command contracts

Each command validates before mutating and fails loudly with a clear message; none silently half-applies.

- **register** — folder must exist and the program must not already be registered; folder is stored as a resolved absolute path (`~` and relative paths like `.` expanded); takes an optional `--bin-path` (default `.`) and `--link-mode` (default `shim`); writes config and regenerates `init.bash`; creates no exposure (`use` activates).
- **list [program] [--page-size N]** — read-only; never mutates; both forms paginate (non-TTY prints everything): with no program, numbered `<program>: <current>` rows (`(none)` when unset); with a program, its version list numbered newest-first (`<i>. <version>`, index 1 = newest, current marked); surfaces a missing folder as a warning.
- **use [program] [version] [--page-size N]** — explicit path (both args): the version arg is a name or a 1-based index into the newest-first natural-ordered list (name wins on numeric clash; out-of-range or empty-folder errors); never prompts, never pages (a negative `--page-size` is still rejected). Missing args, TTY: program picker then version picker — numbered lists, global indices across pages, a number + ENTER selects, current marked `(current)`; cancel (`q` / EOF / Ctrl-C / ENTER on last page) -> `ssvs: cancelled` on stderr, exit 1, nothing changes; zero programs or zero versions -> error, exit 1. Missing args, non-TTY: print the full list (programs, or the program's versions), then exit 1 with advice — never prompts. Activation (shared by all paths): the resolved version must be an existing dir; resolved `bin_path` must exist and contain ≥1 executable; exposes per `link_mode` (shim build + atomic swap, or symlink flip), updates `current`, regenerates `init.bash`, prints the exposed executables (`exposed: <names>`).
- **unregister** — removes config + exposure per `link_mode`, regenerates `init.bash`; shim removal is unlink-only and refuses real directories inside; fails if the program is not registered (nothing changed).
- **current** — read-only; prints the active version (`(none)` if none is active); verifies the exposure per mode (shim: every entry resolves under the current bin dir; symlink: target equals the expected path), warning on stderr when they disagree; config wins.

**Paging (`--page-size` on `list` and `use`)** — an explicit N applies on a TTY only (non-TTY always prints everything); `0` prints everything without prompting; a negative value is rejected (exit 1) on every path, including explicit `use` where the resolved size is unused. Default page size: terminal height (fallback 20). A list that fits on one page prints with no prompt; pickers always prompt (`choice: `), because the selection is the input. Numbers stay global across pages.

## Edge cases to handle

- Dangling symlink when no version is active (right after register with no versions, or before first `use`).
- Config and symlink disagreeing on `current` — config wins; `current` warns on stderr.
- Corrupt or missing config file — report clearly, do not crash.
- Re-registering an already-registered program — refuse (point to `unregister`).
- Re-sourcing `init.bash` must not duplicate PATH entries (pathmunge dedupe).
- Folder moved or renamed after registration — surface the broken path on the next `use` / `list`.
- A shim swap has a tiny window where `programs/<program>` is missing; readers retrying see the finished directory.
- Crash leftovers of a shim build (`.<program>.shim.tmp`, `.<program>.old`) are auto-cleaned unlink-only before the next build; a real directory inside them is refused, never delete-rolled-over.

## Out of scope (phase 2+, not in v1)

GitHub releases API / `latest` query, auto-download, checksums / integrity, shell completion, symlink health check.

## Acceptance criteria (v1 done)

- `register`, `use`, `list`, `unregister`, `current` all work end-to-end on a fake folder of version dirs.
- Switching versions changes which executables resolve on PATH with no shell change beyond opening a new terminal.
- No third-party imports; runs on stock Python 3.
- Every error path produces a clear message and leaves state consistent.
