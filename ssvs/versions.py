"""ssvs version discovery: list version directories under a registered folder."""

import re
from pathlib import Path


def _natural_key(name: str) -> list:
    """Split ``name`` into alternating text and digit chunks; digit chunks become ints.

    ``re.split`` with a capture group places digit runs at odd indices and
    digit-free text at even ones, so two keys never compare an ``int`` against
    a ``str`` at the same position.
    """
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name)]


def list_versions(folder: str | Path) -> list[str]:
    """Return version directory names under ``folder``, newest first.

    Only directories count (files are ignored). Ordering is natural — digit
    runs are compared numerically, so ``b5000`` sorts before ``b4000`` and
    ``v1.10`` before ``v1.9``. The sort key is ``(natural_key, name)`` in
    descending order: equal natural keys (e.g. ``1.0`` vs ``01.0``) tie-break
    by full name lexicographically, so the result is deterministic regardless
    of filesystem iteration order. Returns an empty list when the folder is
    missing or empty.
    """
    path = Path(folder)
    if not path.is_dir():
        return []
    names = [entry.name for entry in path.iterdir() if entry.is_dir()]
    return sorted(names, key=lambda name: (_natural_key(name), name), reverse=True)