"""ssvs command-line interface: argparse dispatch and command handlers."""

import argparse
import os
import sys
from pathlib import Path
from typing import Callable

from .config import Config, ConfigError, delete, list_programs, load, save
from .init import generate, rc_source_line
from .symlink import (
    SymlinkError,
    current_target,
    list_executables,
    remove_link,
    remove_shim,
    set_link,
    set_shim,
    shim_matches,
    validate_target,
)
from .versions import list_versions


def _cmd_register(args: argparse.Namespace) -> int:
    """Register a program: validate the folder, write the config, regenerate init."""
    folder = Path(args.folder).expanduser().resolve()
    if not folder.is_dir():
        raise ConfigError(f"folder does not exist or is not a directory: {args.folder}")
    if args.program in list_programs():
        raise ConfigError(
            f"program '{args.program}' is already registered; unregister it first"
        )
    save(
        args.program,
        Config(
            program=args.program,
            folder=str(folder),
            current=None,
            bin_path=args.bin_path,
            link_mode=args.link_mode,
        ),
    )
    generate()
    print(f"registered {args.program}")
    return 0


def _cmd_init(args: argparse.Namespace) -> int:
    """Regenerate init.bash and print the rc source line."""
    generate()
    print(rc_source_line())
    return 0


def _cmd_use(args: argparse.Namespace) -> int:
    """Activate a version by name or 1-based index: validate, flip, update, regenerate."""
    config = load(args.program)
    versions = list_versions(config.folder)
    version = args.version
    if version not in versions and version.isdigit():
        if not versions:
            raise SymlinkError(f"no versions under {config.folder}")
        index = int(version)
        if index < 1 or index > len(versions):
            raise SymlinkError(
                f"index '{version}' out of range (1-{len(versions)})"
            )
        version = versions[index - 1]
    version_dir = Path(config.folder) / version
    if not version_dir.is_dir():
        raise SymlinkError(
            f"version '{args.version}' not found under {config.folder}"
        )
    bin_dir = Path(os.path.normpath(version_dir / config.bin_path))
    validate_target(bin_dir)
    if config.link_mode == "shim":
        set_shim(args.program, bin_dir)
    else:
        set_link(args.program, bin_dir)
    config.current = version
    save(args.program, config)
    generate()
    print(f"exposed: {', '.join(list_executables(bin_dir))}")
    return 0


def _cmd_unregister(args: argparse.Namespace) -> int:
    """Remove a program's config and exposure (shim or symlink), regenerate init.bash."""
    config = load(args.program)
    if config.link_mode == "shim":
        remove_shim(args.program)
    else:
        remove_link(args.program)
    delete(args.program)
    generate()
    print(f"unregistered {args.program}")
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    """List all registered programs with their current version, or one program's versions."""
    if args.program is None:
        for program in list_programs():
            config = load(program)
            current = config.current if config.current is not None else "(none)"
            print(f"{program}: {current}")
        return 0
    config = load(args.program)
    if not Path(config.folder).is_dir():
        print(
            f"ssvs: warning: folder for '{args.program}' not found: {config.folder}",
            file=sys.stderr,
        )
        return 0
    for index, version in enumerate(list_versions(config.folder), 1):
        marker = " (current)" if version == config.current else ""
        print(f"{index}. {version}{marker}")
    return 0


def _cmd_current(args: argparse.Namespace) -> int:
    """Print the active version of a program; config is the source of truth."""
    config = load(args.program)
    if config.current is None:
        print("(none)")
        return 0
    expected = os.path.normpath(
        Path(config.folder) / config.current / config.bin_path
    )
    if config.link_mode == "shim":
        agrees = shim_matches(args.program, Path(expected))
        noun = "shim"
    else:
        target = current_target(args.program)
        agrees = target is not None and os.path.normpath(target) == expected
        noun = "symlink"
    if not agrees:
        print(
            f"ssvs: warning: {noun} for '{args.program}' disagrees with "
            f"config current '{config.current}'",
            file=sys.stderr,
        )
    print(config.current)
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the ssvs argument parser with its subcommands."""
    parser = argparse.ArgumentParser(
        prog="ssvs",
        description="Simple Software Version Switcher",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    register = sub.add_parser("register", help="register a program folder")
    register.add_argument("program", help="program name")
    register.add_argument("folder", help="folder containing version directories")
    register.add_argument(
        "--bin-path",
        default=".",
        help="inner path holding the executables (default: %(default)s)",
    )
    register.add_argument(
        "--link-mode",
        choices=["symlink", "shim"],
        default="shim",
        help="how the active version is exposed (default: %(default)s)",
    )
    register.set_defaults(handler=_cmd_register)

    init = sub.add_parser(
        "init", help="regenerate init.bash and print the rc source line"
    )
    init.set_defaults(handler=_cmd_init)

    use = sub.add_parser("use", help="activate a version for a program")
    use.add_argument("program", help="program name")
    use.add_argument("version", help="version directory to activate")
    use.set_defaults(handler=_cmd_use)

    unregister = sub.add_parser(
        "unregister", help="remove a program's config and symlink"
    )
    unregister.add_argument("program", help="program name")
    unregister.set_defaults(handler=_cmd_unregister)

    list_parser = sub.add_parser(
        "list", help="list programs and their versions"
    )
    list_parser.add_argument("program", nargs="?", help="program name (optional)")
    list_parser.set_defaults(handler=_cmd_list)

    current_parser = sub.add_parser(
        "current", help="print the active version of a program"
    )
    current_parser.add_argument("program", help="program name")
    current_parser.set_defaults(handler=_cmd_current)

    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse argv, dispatch to the command handler, and map errors to exit codes."""
    parser = build_parser()
    args = parser.parse_args(argv)
    handler: Callable[[argparse.Namespace], int] = getattr(args, "handler")
    try:
        return handler(args)
    except (ConfigError, SymlinkError, OSError, ValueError) as exc:
        print(f"ssvs: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())