"""ssvs command-line interface: argparse dispatch and command handlers."""

import argparse
import sys
from pathlib import Path
from typing import Callable

from .config import Config, ConfigError, list_programs, save
from .init import generate, rc_source_line
from .symlink import SymlinkError


def _cmd_register(args: argparse.Namespace) -> int:
    """Register a program: validate the folder, write the config, regenerate init."""
    folder = Path(args.folder)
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
            folder=args.folder,
            current=None,
            bin_path=args.bin_path,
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
    register.set_defaults(handler=_cmd_register)

    init = sub.add_parser(
        "init", help="regenerate init.bash and print the rc source line"
    )
    init.set_defaults(handler=_cmd_init)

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