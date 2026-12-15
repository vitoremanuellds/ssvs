"""JSON config store for ssvs.

Per-program configs live at ``<base>/configs/<program>.json``, where the base
directory is ``$SSVS_HOME`` if set, else ``~/.ssvs``. Redirecting ``SSVS_HOME``
keeps tests (and any non-default install) away from the real home directory.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Optional


class ConfigError(Exception):
    """Raised for missing, corrupt, or invalid configs."""


@dataclass
class Config:
    """One program's config: where its versions live and which is active."""

    program: str
    folder: str
    current: Optional[str]
    bin_path: str
    link_mode: str = "shim"


LINK_MODES = ("symlink", "shim")


def base_dir() -> Path:
    """Base directory: ``$SSVS_HOME`` if set, else ``~/.ssvs``."""
    env = os.environ.get("SSVS_HOME")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".ssvs"


def configs_dir() -> Path:
    """Directory holding the per-program config files."""
    return base_dir() / "configs"


def _config_path(program: str) -> Path:
    return configs_dir() / f"{program}.json"


def validate(config: Config) -> None:
    """Raise :class:`ConfigError` if required fields are missing or invalid."""
    if not isinstance(config.program, str) or not config.program:
        raise ConfigError("config.program must be a non-empty string")
    if not isinstance(config.folder, str) or not config.folder:
        raise ConfigError("config.folder must be a non-empty string")
    if not isinstance(config.bin_path, str) or not config.bin_path:
        raise ConfigError("config.bin_path must be a non-empty string")
    if config.current is not None and not isinstance(config.current, str):
        raise ConfigError("config.current must be a string or null")
    if config.link_mode not in LINK_MODES:
        raise ConfigError(
            f"config.link_mode must be one of {', '.join(LINK_MODES)}, "
            f"got '{config.link_mode}'"
        )


def load(program: str) -> Config:
    """Read and return the config for ``program``.

    ``folder`` is ``~``-expanded at read time. Raises :class:`ConfigError` when
    the config is missing or corrupt.
    """
    path = _config_path(program)
    if not path.exists():
        raise ConfigError(f"no config for program '{program}' (expected {path})")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError(f"corrupt config '{path}': {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"corrupt config '{path}': expected a JSON object")
    config = Config(
        program=data.get("program", program),
        folder=data.get("folder", ""),
        current=data.get("current"),
        bin_path=data.get("bin_path", ""),
        link_mode=data.get("link_mode", "shim"),
    )
    validate(config)
    config.folder = os.path.expanduser(config.folder)
    return config


def save(program: str, config: Config) -> None:
    """Write the config for ``program`` atomically.

    Creates the configs directory if needed. Writes to a temp file in the same
    directory then ``os.replace``s it into place, so a failure never leaves a
    half-written config or a stray temp file.
    """
    validate(config)
    directory = configs_dir()
    directory.mkdir(parents=True, exist_ok=True)
    path = _config_path(program)
    payload = json.dumps(asdict(config), indent=2) + "\n"
    fd, tmp_path = tempfile.mkstemp(dir=directory, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
        os.replace(tmp_path, path)
    except BaseException:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def delete(program: str) -> None:
    """Remove the config for ``program``.

    Raises :class:`ConfigError` when the config is missing, mirroring
    :func:`load`, so unregistering an unregistered program fails loudly.
    """
    path = _config_path(program)
    if not path.exists():
        raise ConfigError(f"no config for program '{program}' (expected {path})")
    path.unlink()


def list_programs() -> list[str]:
    """Names of registered programs, derived from the config filenames."""
    directory = configs_dir()
    if not directory.exists():
        return []
    return sorted(candidate.stem for candidate in directory.glob("*.json"))
