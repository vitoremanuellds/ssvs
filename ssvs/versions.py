"""ssvs version discovery: list version directories under a registered folder."""

from pathlib import Path


def list_versions(folder: str | Path) -> list[str]:
    """Return sorted version directory names under ``folder``.

    Only directories count (files are ignored). Returns an empty list when the
    folder is missing or empty.
    """
    path = Path(folder)
    if not path.is_dir():
        return []
    return sorted(entry.name for entry in path.iterdir() if entry.is_dir())