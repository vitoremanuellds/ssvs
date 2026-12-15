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


def _clear_unlink_only(directory: Path) -> None:
    """Unlink every entry of ``directory``, refusing real directories.

    Never follows into directories: a real-directory entry raises
    :class:`SymlinkError` before anything is removed, so a refused clear
    leaves the contents untouched.
    """
    for entry in directory.iterdir():
        if entry.is_dir() and not entry.is_symlink():
            raise SymlinkError(f"refusing to remove a real directory: {entry}")
    for entry in directory.iterdir():
        entry.unlink()


def _discard(path: Path) -> None:
    """Remove ``path`` (file, symlink, or directory) without following links.

    Directories are cleared unlink-only then ``rmdir``'d; a real directory
    nested deeper raises :class:`SymlinkError`. A missing path is a no-op.
    """
    if not (path.is_symlink() or path.exists()):
        return
    if path.is_dir() and not path.is_symlink():
        _clear_unlink_only(path)
        path.rmdir()
    else:
        path.unlink()


def set_shim(program: str, target: Path) -> None:
    """Populate ``programs/<program>`` as a real directory of symlinks into ``target``.

    Creates one symlink per entry of ``target`` — every regular file
    (executable or not) and every subdirectory — so the directory path is
    genuinely real and nothing at the top level resolves away from
    ``$SSVS_HOME``. Links are symlinks, never hard links: writes through the
    shim never mutate the source version's files.

    The new contents are built in a staging directory
    (``.<program>.shim.tmp``), then swapped: an existing directory or symlink
    is moved aside to ``.<program>.old``, staging replaces the final path via
    ``os.replace``, and ``.old`` is removed. The window where the directory
    is missing is tiny (two ``os.replace`` calls), but a reader listing the
    directory mid-swap may briefly observe it absent. Any failure while
    building staging removes the staging directory and leaves an existing
    shim untouched. Leftover staging/old directories from a crashed run are
    cleaned first, unlink-only; a real directory inside raises.
    """
    validate_target(target)
    directory = programs_dir()
    directory.mkdir(parents=True, exist_ok=True)
    link = link_path(program)
    staging = directory / f".{program}.shim.tmp"
    old = directory / f".{program}.old"
    _discard(staging)
    _discard(old)
    staging.mkdir()
    try:
        for entry in target.iterdir():
            os.symlink(entry, staging / entry.name)
    except BaseException:
        _discard(staging)
        raise
    if link.is_symlink() or link.exists():
        os.replace(link, old)
    os.replace(staging, link)
    _discard(old)


def shim_matches(program: str, bin_dir: Path) -> bool:
    """True if the shim directory for ``program`` points into ``bin_dir``.

    The shim must be a real directory (not a symlink) holding at least one
    entry, and every entry must resolve under ``bin_dir`` — extra entries
    resolving elsewhere count as a mismatch. Dangling symlinks resolve
    (non-strictly) outside ``bin_dir`` and so mismatch.
    """
    link = link_path(program)
    if not link.is_dir() or link.is_symlink():
        return False
    resolved_bin = bin_dir.resolve()
    entries = list(link.iterdir())
    if not entries:
        return False
    return all(entry.resolve().is_relative_to(resolved_bin) for entry in entries)


def remove_shim(program: str) -> None:
    """Remove the shim directory for ``program``, unlinking its entries.

    Never recurse-deletes: a real directory nested inside the shim raises
    :class:`SymlinkError`. Idempotent — does nothing when no shim exists.
    """
    _discard(link_path(program))


def current_target(program: str) -> Optional[Path]:
    """The directory ``programs/<program>`` points at, or ``None`` if no link.

    Returns the target as stored on the link; a dangling link still reports its
    intended path.
    """
    link = link_path(program)
    if not link.is_symlink():
        return None
    return Path(os.readlink(link))