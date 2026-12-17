"""Tests for ssvs.cli — isolated via SSVS_HOME so the real home is untouched."""

import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ssvs import cli, symlink
from ssvs.config import ConfigError, load
from ssvs.init import init_path


class _FakeTTY(io.StringIO):
    """A StringIO that reports itself as a TTY."""

    def isatty(self) -> bool:
        return True


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ssvs-test-")
        self._prev = os.environ.get("SSVS_HOME")
        os.environ["SSVS_HOME"] = self.tmp
        self.folder = (Path(self.tmp) / "versions").resolve()
        self.folder.mkdir()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        if self._prev is None:
            os.environ.pop("SSVS_HOME", None)
        else:
            os.environ["SSVS_HOME"] = self._prev

    def _run(self, argv):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = cli.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def _run_tty(self, argv, stdin_text):
        out = io.StringIO()
        err = io.StringIO()
        stdin = _FakeTTY(stdin_text)
        with mock.patch.object(sys, "stdin", stdin):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = cli.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def _register(self, program="prog", bin_path=".", link_mode="symlink"):
        self._run(
            [
                "register",
                program,
                str(self.folder),
                "--bin-path",
                bin_path,
                "--link-mode",
                link_mode,
            ]
        )

    def _add_version(self, version, executables=("tool",), bin_path="."):
        vdir = self.folder / version
        bindir = vdir if bin_path == "." else vdir / bin_path
        bindir.mkdir(parents=True, exist_ok=True)
        for name in executables:
            exe = bindir / name
            exe.write_text("#!/bin/sh\n", encoding="utf-8")
            exe.chmod(0o755)
        return bindir

    def test_register_success(self):
        rc, _, _ = self._run(["register", "prog", str(self.folder)])
        self.assertEqual(rc, 0)
        config = load("prog")
        self.assertEqual(config.folder, str(self.folder))
        self.assertIsNone(config.current)
        self.assertEqual(config.bin_path, ".")
        self.assertTrue(init_path().exists())

    def test_register_bin_path_flag(self):
        rc, _, _ = self._run(
            ["register", "prog", str(self.folder), "--bin-path", "bin"]
        )
        self.assertEqual(rc, 0)
        self.assertEqual(load("prog").bin_path, "bin")

    def test_register_default_bin_path(self):
        self._run(["register", "prog", str(self.folder)])
        self.assertEqual(load("prog").bin_path, ".")

    def test_register_default_link_mode(self):
        self._run(["register", "prog", str(self.folder)])
        self.assertEqual(load("prog").link_mode, "shim")

    def test_register_link_mode_shim(self):
        rc, _, _ = self._run(
            ["register", "prog", str(self.folder), "--link-mode", "shim"]
        )
        self.assertEqual(rc, 0)
        self.assertEqual(load("prog").link_mode, "shim")

    def test_register_invalid_link_mode(self):
        with self.assertRaises(SystemExit) as ctx:
            self._run(
                ["register", "prog", str(self.folder), "--link-mode", "hardlink"]
            )
        self.assertEqual(ctx.exception.code, 2)

    def test_register_resolves_current_folder(self):
        rc, _, _ = self._run(["register", "prog", "."])
        self.assertEqual(rc, 0)
        self.assertEqual(load("prog").folder, os.getcwd())

    def test_register_expands_home_folder(self):
        rc, _, _ = self._run(["register", "prog", "~"])
        self.assertEqual(rc, 0)
        self.assertEqual(load("prog").folder, str(Path.home().resolve()))

    def test_register_missing_folder(self):
        rc, _, err = self._run(["register", "prog", str(Path(self.tmp) / "missing")])
        self.assertEqual(rc, 1)
        self.assertIn("folder does not exist", err)

    def test_register_duplicate_refused(self):
        self._run(["register", "prog", str(self.folder)])
        rc, _, err = self._run(["register", "prog", str(self.folder)])
        self.assertEqual(rc, 1)
        self.assertIn("already registered", err)

    def test_register_creates_no_symlink(self):
        self._run(["register", "prog", str(self.folder)])
        self.assertFalse((Path(self.tmp) / "programs" / "prog").exists())

    def test_init_command(self):
        rc, out, _ = self._run(["init"])
        self.assertEqual(rc, 0)
        self.assertTrue(init_path().exists())
        self.assertIn("source", out)

    def test_init_prints_rc_line(self):
        _, out, _ = self._run(["init"])
        self.assertIn(str(init_path()), out)

    def test_no_subcommand_exits(self):
        with self.assertRaises(SystemExit):
            self._run([])

    def test_help_exits_zero(self):
        with self.assertRaises(SystemExit) as ctx:
            self._run(["--help"])
        self.assertEqual(ctx.exception.code, 0)

    def test_use_success(self):
        self._register()
        bindir = self._add_version("v1", executables=("llama", "llama-cli"))
        rc, out, _ = self._run(["use", "prog", "v1"])
        self.assertEqual(rc, 0)
        self.assertEqual(load("prog").current, "v1")
        self.assertEqual(symlink.current_target("prog"), bindir)
        self.assertIn("exposed: llama, llama-cli", out)

    def test_use_resolves_bin_path(self):
        self._register(bin_path="bin")
        bindir = self._add_version("v1", bin_path="bin")
        rc, _, _ = self._run(["use", "prog", "v1"])
        self.assertEqual(rc, 0)
        self.assertEqual(symlink.current_target("prog"), bindir)

    def test_use_version_not_found(self):
        self._register()
        rc, _, err = self._run(["use", "prog", "nope"])
        self.assertEqual(rc, 1)
        self.assertIn("not found", err)

    def test_use_no_executable(self):
        self._register()
        (self.folder / "v1").mkdir()
        rc, _, err = self._run(["use", "prog", "v1"])
        self.assertEqual(rc, 1)
        self.assertIn("executable", err)

    def test_use_unregistered_program(self):
        rc, _, _ = self._run(["use", "ghost", "v1"])
        self.assertEqual(rc, 1)

    def test_use_failure_leaves_state_untouched(self):
        self._register()
        self._run(["use", "prog", "nope"])
        self.assertIsNone(load("prog").current)
        self.assertIsNone(symlink.current_target("prog"))

    def test_unregister_success(self):
        self._register()
        self._add_version("v1")
        self._run(["use", "prog", "v1"])
        rc, out, _ = self._run(["unregister", "prog"])
        self.assertEqual(rc, 0)
        self.assertIn("unregistered prog", out)
        with self.assertRaises(ConfigError):
            load("prog")
        self.assertIsNone(symlink.current_target("prog"))

    def test_unregister_without_symlink(self):
        self._register()
        rc, _, _ = self._run(["unregister", "prog"])
        self.assertEqual(rc, 0)
        with self.assertRaises(ConfigError):
            load("prog")

    def test_unregister_drops_init_line(self):
        self._register("keep")
        self._register("drop")
        self._run(["unregister", "drop"])
        content = init_path().read_text(encoding="utf-8")
        self.assertIn("programs/keep", content)
        self.assertNotIn("programs/drop", content)

    def test_unregister_unregistered_program(self):
        rc, _, err = self._run(["unregister", "ghost"])
        self.assertEqual(rc, 1)
        self.assertIn("no config", err)

    def test_list_all_programs(self):
        self._register("alpha")
        self._register("beta")
        self._add_version("v1")
        self._run(["use", "alpha", "v1"])
        rc, out, _ = self._run(["list"])
        self.assertEqual(rc, 0)
        self.assertIn("alpha: v1", out)
        self.assertIn("beta: (none)", out)

    def test_list_single_program_marks_current(self):
        self._register()
        self._add_version("v1")
        self._add_version("v2")
        self._run(["use", "prog", "v1"])
        rc, out, _ = self._run(["list", "prog"])
        self.assertEqual(rc, 0)
        self.assertIn("v1 (current)", out)
        self.assertIn("v2", out)
        self.assertNotIn("v2 (current)", out)

    def test_list_missing_folder_warns(self):
        self._register()
        shutil.rmtree(self.folder)
        rc, _, err = self._run(["list", "prog"])
        self.assertEqual(rc, 0)
        self.assertIn("warning", err)
        self.assertIn("not found", err)

    def test_list_unregistered_program(self):
        rc, _, err = self._run(["list", "ghost"])
        self.assertEqual(rc, 1)
        self.assertIn("no config", err)

    def test_list_read_only(self):
        self._register()
        self._add_version("v1")
        self._run(["list", "prog"])
        self.assertIsNone(load("prog").current)
        self.assertIsNone(symlink.current_target("prog"))

    def test_current_after_use(self):
        self._register()
        self._add_version("v1")
        self._run(["use", "prog", "v1"])
        rc, out, _ = self._run(["current", "prog"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "v1")

    def test_current_none_before_use(self):
        self._register()
        rc, out, err = self._run(["current", "prog"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "(none)")
        self.assertEqual(err, "")

    def test_current_unregistered_program(self):
        rc, out, err = self._run(["current", "ghost"])
        self.assertEqual(rc, 1)
        self.assertIn("no config", err)
        self.assertEqual(out, "")

    def test_current_mismatch_warns_config_wins(self):
        self._register()
        self._add_version("v1")
        v2bin = self._add_version("v2")
        self._run(["use", "prog", "v1"])
        symlink.set_link("prog", v2bin)
        rc, out, err = self._run(["current", "prog"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "v1")
        self.assertIn("warning", err)

    def test_current_shim_match_silent(self):
        self._register(link_mode="shim")
        self._add_version("v1")
        self._run(["use", "prog", "v1"])
        rc, out, err = self._run(["current", "prog"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "v1")
        self.assertEqual(err, "")

    def test_current_shim_mismatch_warns_config_wins(self):
        self._register(link_mode="shim")
        self._add_version("v1")
        v2bin = self._add_version("v2")
        self._run(["use", "prog", "v1"])
        link = Path(self.tmp) / "programs" / "prog"
        (link / "tool").unlink()
        os.symlink(v2bin / "tool", link / "tool")
        rc, out, err = self._run(["current", "prog"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), "v1")
        self.assertIn("warning", err)
        self.assertIn("shim", err)

    def test_current_read_only(self):
        self._register()
        self._add_version("v1")
        self._run(["use", "prog", "v1"])
        before_target = symlink.current_target("prog")
        before_init = init_path().read_text(encoding="utf-8")
        self._run(["current", "prog"])
        self.assertEqual(load("prog").current, "v1")
        self.assertEqual(symlink.current_target("prog"), before_target)
        self.assertEqual(init_path().read_text(encoding="utf-8"), before_init)

    def test_list_numbered_output(self):
        self._register()
        self._add_version("v1")
        self._add_version("v2")
        self._run(["use", "prog", "v1"])
        rc, out, _ = self._run(["list", "prog"])
        self.assertEqual(rc, 0)
        self.assertIn("1. v2", out)
        self.assertIn("2. v1 (current)", out)

    def test_use_by_index(self):
        self._register()
        self._add_version("v1")
        self._add_version("v2")
        rc, _, _ = self._run(["use", "prog", "1"])
        self.assertEqual(rc, 0)
        self.assertEqual(load("prog").current, "v2")
        rc, _, _ = self._run(["use", "prog", "2"])
        self.assertEqual(rc, 0)
        self.assertEqual(load("prog").current, "v1")

    def test_use_numeric_name_wins(self):
        self._register()
        self._add_version("2")
        self._add_version("5")
        rc, _, _ = self._run(["use", "prog", "5"])
        self.assertEqual(rc, 0)
        self.assertEqual(load("prog").current, "5")

    def test_use_index_out_of_range(self):
        self._register()
        self._add_version("v1")
        rc, _, err = self._run(["use", "prog", "3"])
        self.assertEqual(rc, 1)
        self.assertIn("out of range", err)

    def test_use_index_zero(self):
        self._register()
        self._add_version("v1")
        rc, _, err = self._run(["use", "prog", "0"])
        self.assertEqual(rc, 1)
        self.assertIn("out of range", err)

    def test_use_index_empty_folder(self):
        self._register()
        rc, _, err = self._run(["use", "prog", "1"])
        self.assertEqual(rc, 1)
        self.assertIn("no versions", err)

    def test_use_shim_creates_real_dir(self):
        self._register(link_mode="shim")
        bindir = self._add_version("v1", executables=("llama", "llama-cli"))
        (bindir / "notes.txt").write_text("hi", encoding="utf-8")
        rc, out, _ = self._run(["use", "prog", "v1"])
        self.assertEqual(rc, 0)
        link = Path(self.tmp) / "programs" / "prog"
        self.assertTrue(link.is_dir())
        self.assertFalse(link.is_symlink())
        self.assertEqual((link / "llama").resolve(), (bindir / "llama").resolve())
        self.assertTrue((link / "notes.txt").is_symlink())
        self.assertIn("exposed: llama, llama-cli", out)
        self.assertEqual(load("prog").current, "v1")

    def test_use_shim_switches_versions(self):
        self._register(link_mode="shim")
        v1bin = self._add_version("v1", executables=("tool",))
        v2bin = self._add_version("v2", executables=("tool",))
        self._run(["use", "prog", "v1"])
        rc, _, _ = self._run(["use", "prog", "v2"])
        self.assertEqual(rc, 0)
        link = Path(self.tmp) / "programs" / "prog"
        self.assertEqual((link / "tool").resolve(), (v2bin / "tool").resolve())

    def test_use_shim_resolve_stays_in_ssvs_home(self):
        self._register(link_mode="shim")
        self._add_version("v1")
        self._run(["use", "prog", "v1"])
        link = Path(self.tmp) / "programs" / "prog"
        self.assertEqual(link.resolve(), link)

    def test_unregister_shim_leaves_nothing(self):
        self._register(link_mode="shim")
        self._add_version("v1")
        self._run(["use", "prog", "v1"])
        rc, _, _ = self._run(["unregister", "prog"])
        self.assertEqual(rc, 0)
        programs = Path(self.tmp) / "programs"
        self.assertFalse((programs / "prog").exists())
        self.assertEqual(list(programs.iterdir()), [])

    def test_list_page_size_zero_prints_all(self):
        self._register()
        for version in ("v1", "v2", "v3"):
            self._add_version(version)
        rc, out, _ = self._run(["list", "prog", "--page-size", "0"])
        self.assertEqual(rc, 0)
        self.assertIn("1. v3", out)
        self.assertIn("3. v1", out)
        self.assertNotIn("[ENTER]", out)

    def test_list_negative_page_size_exits_one(self):
        self._register()
        rc, _, err = self._run(["list", "prog", "--page-size", "-1"])
        self.assertEqual(rc, 1)
        self.assertIn("page size", err)

    def test_list_pages_on_tty(self):
        self._register()
        for version in ("v1", "v2", "v3", "v4"):
            self._add_version(version)
        rc, out, _ = self._run_tty(["list", "prog", "--page-size", "2"], "\n\n")
        self.assertEqual(rc, 0)
        self.assertIn("1. v4", out)
        self.assertIn("4. v1", out)
        self.assertIn("[ENTER] done", out)

    def test_list_p_goes_back_a_page(self):
        self._register()
        for version in ("v1", "v2", "v3", "v4"):
            self._add_version(version)
        rc, out, _ = self._run_tty(["list", "prog", "--page-size", "2"], "p\n\n")
        self.assertEqual(rc, 0)
        self.assertEqual(out.count("1. v4"), 2)
        self.assertEqual(out.count("3. v2"), 1)

    def test_list_q_stops_early(self):
        self._register()
        for version in ("v1", "v2", "v3", "v4"):
            self._add_version(version)
        rc, out, _ = self._run_tty(["list", "prog", "--page-size", "2"], "q\n")
        self.assertEqual(rc, 0)
        self.assertEqual(out.count("1. v4"), 1)
        self.assertNotIn("3. v2", out)

    def test_list_programs_page_on_tty(self):
        self._register("alpha")
        self._register("beta")
        self._register("gamma")
        rc, out, _ = self._run_tty(["list", "--page-size", "2"], "\n")
        self.assertEqual(rc, 0)
        self.assertIn("1. alpha", out)
        self.assertIn("3. gamma", out)

    def test_use_no_args_non_tty_prints_programs_and_fails(self):
        self._register("alpha")
        self._register("beta")
        rc, out, err = self._run(["use"])
        self.assertEqual(rc, 1)
        self.assertIn("alpha", out)
        self.assertIn("beta", out)
        self.assertIn("pass program and version", err)

    def test_use_program_only_non_tty_prints_versions_and_fails(self):
        self._register()
        self._add_version("v1")
        self._add_version("v2")
        rc, out, err = self._run(["use", "prog"])
        self.assertEqual(rc, 1)
        self.assertIn("1. v2", out)
        self.assertIn("2. v1", out)
        self.assertIn("pass version", err)

    def test_use_explicit_negative_page_size_exits_one(self):
        self._register()
        self._add_version("v1")
        rc, _, err = self._run(["use", "prog", "v1", "--page-size", "-1"])
        self.assertEqual(rc, 1)
        self.assertIn("page size", err)

    def test_use_no_programs_registered(self):
        rc, _, err = self._run_tty(["use"], "1\n")
        self.assertEqual(rc, 1)
        self.assertIn("no programs registered", err)

    def test_use_picker_selects_program_then_version(self):
        self._register("alpha")
        self._register("beta")
        self._add_version("v1")
        self._add_version("v2")
        rc, out, _ = self._run_tty(["use"], "2\n2\n")
        self.assertEqual(rc, 0)
        self.assertEqual(load("beta").current, "v1")
        self.assertIsNone(load("alpha").current)
        self.assertIn("exposed: tool", out)

    def test_use_version_picker_index_one_is_newest(self):
        self._register()
        self._add_version("v1")
        self._add_version("v2")
        rc, _, _ = self._run_tty(["use", "prog"], "1\n")
        self.assertEqual(rc, 0)
        self.assertEqual(load("prog").current, "v2")

    def test_use_picker_cancel_q(self):
        self._register()
        self._add_version("v1")
        self._add_version("v2")
        rc, _, err = self._run_tty(["use"], "q\n")
        self.assertEqual(rc, 1)
        self.assertIn("cancelled", err)
        self.assertIsNone(load("prog").current)

    def test_use_picker_cancel_eof(self):
        self._register()
        self._add_version("v1")
        rc, _, err = self._run_tty(["use"], "")
        self.assertEqual(rc, 1)
        self.assertIn("cancelled", err)
        self.assertIsNone(load("prog").current)

    def test_use_picker_version_cancel_leaves_state(self):
        self._register()
        self._add_version("v1")
        self._run(["use", "prog", "v1"])
        rc, _, err = self._run_tty(["use", "prog"], "q\n")
        self.assertEqual(rc, 1)
        self.assertIn("cancelled", err)
        self.assertEqual(load("prog").current, "v1")

    def test_use_picker_zero_versions(self):
        self._register()
        rc, _, err = self._run_tty(["use", "prog"], "1\n")
        self.assertEqual(rc, 1)
        self.assertIn("no versions", err)

    def test_use_picker_unknown_program(self):
        rc, _, err = self._run_tty(["use", "ghost"], "1\n")
        self.assertEqual(rc, 1)
        self.assertIn("no config", err)

    def test_use_picker_pages_with_global_indices(self):
        self._register()
        for version in ("v1", "v2", "v3"):
            self._add_version(version)
        self._run(["use", "prog", "v1"])
        rc, out, _ = self._run_tty(["use", "prog", "--page-size", "2"], "\n3\n")
        self.assertEqual(rc, 0)
        self.assertIn("3. v1 (current)", out)
        self.assertIn("[ENTER] cancel", out)
        self.assertEqual(load("prog").current, "v1")


if __name__ == "__main__":
    unittest.main()