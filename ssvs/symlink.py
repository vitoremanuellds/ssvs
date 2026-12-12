"""Symlink management for ssvs.

A program's active version is exposed through a stable symlink
``<base>/programs/<program>`` that points at the version's bin directory.
Switching versions atomically replaces this symlink, so PATH stays constant
and new shells pick up a flip without re-sourcing.

The base directory comes from :func:`ssvs.config.base_dir` (``$SSVS_HOME``,
default ``~/.ssvs``); redirecting ``SSVS_HOME`` keeps tests away from the real
home directory.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from .config import base_dir


class SymlinkError(Exception):
    """Raised for invalid symlink operations or unusable targets."""


def programs_dir() -> Path:
    """Directory holding the per-program symlinks."""
    return base_dir() / "programs"


def link_path(program: str) -> Path:
    """Path of the symlink that exposes ``program``."""
    return programs_dir() / program


def has_executable(directory: Path) -> bool:
    """True if ``directory`` holds at least one executable regular file.

    Only regular files count, and they must carry execute permission for the
    current user; subdirectories are ignored.
    """
    if not directory.is_dir():
        return False
    for entry in directory.iterdir():
        if entry.is_file() and os.access(entry, os.X_OK):
            return True
    return False


def list_executables(directory: Path) -> list[str]:
    """Sorted names of the executable regular files in ``directory``.

    Mirrors :func:`has_executable`: only regular files with execute permission
    for the current user count, and subdirectories are ignored. Returns an empty
    list for a missing or empty directory.
    """
    if not directory.is_dir():
        return []
    names = [
        entry.name
        for entry in directory.iterdir()
        if entry.is_file() and os.access(entry, os.X_OK)
    ]
    return sorted(names)


def validate_target(target: Path) -> None:
    """Raise :class:`SymlinkError` if ``target`` is not a usable bin directory.

    A usable target is an existing directory holding at least one executable
    regular file.
    """
    if not target.is_dir():
        raise SymlinkError(f"target is not a directory: {target}")
    if not has_executable(target):
        raise SymlinkError(f"target has no executable: {target}")


def set_link(program: str, target: Path) -> None:
    """Atomically point ``programs/<program>`` at ``target``.

    Validates the target first, then creates a temporary symlink inside the
    programs directory and ``os.replace``s it into place, so the swap is atomic:
    readers never see a missing or half-created link, and a bad target leaves
    any existing link untouched. Creates the programs directory if needed.
    """
    validate_target(target)
    directory = programs_dir()
    directory.mkdir(parents=True, exist_ok=True)
    link = link_path(program)
    tmp = directory / f".{program}.tmp"
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    os.symlink(target, tmp)
    os.replace(tmp, link)


def remove_link(program: str) -> None:
    """Remove the symlink for ``program``.

    Removes the link whether it points somewhere valid or is dangling. Does
    nothing when no link exists (idempotent), so unregistering twice is safe.
    """
    link = link_path(program)
    if link.is_symlink() or link.exists():
        link.unlink()


def current_target(program: str) -> Optional[Path]:
    """The directory ``programs/<program>`` points at, or ``None`` if no link.

    Returns the target as stored on the link; a dangling link still reports its
    intended path.
    """
    link = link_path(program)
    if not link.is_symlink():
        return None
    return Path(os.readlink(link))