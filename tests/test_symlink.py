"""Smoke tests for ssvs.symlink — isolated via SSVS_HOME so the real home is untouched."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ssvs.symlink import (
    SymlinkError,
    current_target,
    has_executable,
    list_executables,
    link_path,
    programs_dir,
    remove_link,
    remove_shim,
    set_link,
    set_shim,
    shim_matches,
    validate_target,
)


def _make_bin_dir(base: Path, name: str = "bin") -> Path:
    """Create a directory holding one executable file; return the directory."""
    directory = base / name
    directory.mkdir(parents=True, exist_ok=True)
    exe = directory / "prog"
    exe.write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
    exe.chmod(0o755)
    return directory


def _make_mixed_bin_dir(base: Path, name: str = "bin") -> Path:
    """Create a bin dir with an executable, a plain file, and a subdirectory."""
    directory = base / name
    (directory / "sub").mkdir(parents=True)
    exe = directory / "prog"
    exe.write_text("#!/bin/sh\necho hi\n", encoding="utf-8")
    exe.chmod(0o755)
    (directory / "notes.txt").write_text("hi", encoding="utf-8")
    return directory


class SymlinkManagerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ssvs-test-")
        self._prev = os.environ.get("SSVS_HOME")
        os.environ["SSVS_HOME"] = self.tmp

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        if self._prev is None:
            os.environ.pop("SSVS_HOME", None)
        else:
            os.environ["SSVS_HOME"] = self._prev

    def test_programs_dir_under_base(self):
        self.assertEqual(programs_dir(), Path(self.tmp) / "programs")

    def test_link_path_under_programs(self):
        self.assertEqual(link_path("llama.cpp"), programs_dir() / "llama.cpp")

    def test_has_executable_true(self):
        self.assertTrue(has_executable(_make_bin_dir(Path(self.tmp))))

    def test_has_executable_false_when_empty(self):
        empty = Path(self.tmp) / "empty"
        empty.mkdir()
        self.assertFalse(has_executable(empty))

    def test_has_executable_false_when_missing(self):
        self.assertFalse(has_executable(Path(self.tmp) / "nope"))

    def test_list_executables_sorted(self):
        directory = Path(self.tmp) / "bin"
        directory.mkdir()
        for name in ("b", "a"):
            exe = directory / name
            exe.write_text("#!/bin/sh\n", encoding="utf-8")
            exe.chmod(0o755)
        (directory / "note").write_text("text", encoding="utf-8")
        (directory / "sub").mkdir()
        self.assertEqual(list_executables(directory), ["a", "b"])

    def test_list_executables_empty_dir(self):
        directory = Path(self.tmp) / "empty"
        directory.mkdir()
        self.assertEqual(list_executables(directory), [])

    def test_list_executables_missing_dir(self):
        self.assertEqual(list_executables(Path(self.tmp) / "nope"), [])

    def test_validate_target_ok(self):
        validate_target(_make_bin_dir(Path(self.tmp)))

    def test_validate_target_missing_dir(self):
        with self.assertRaises(SymlinkError):
            validate_target(Path(self.tmp) / "nope")

    def test_validate_target_no_executable(self):
        empty = Path(self.tmp) / "empty"
        empty.mkdir()
        with self.assertRaises(SymlinkError):
            validate_target(empty)

    def test_set_link_roundtrip(self):
        target = _make_bin_dir(Path(self.tmp))
        set_link("llama.cpp", target)
        self.assertEqual(current_target("llama.cpp"), target)
        self.assertTrue(link_path("llama.cpp").is_symlink())

    def test_set_link_replaces_existing(self):
        first = _make_bin_dir(Path(self.tmp), "v1")
        second = _make_bin_dir(Path(self.tmp), "v2")
        set_link("p", first)
        set_link("p", second)
        self.assertEqual(current_target("p"), second)

    def test_set_link_creates_programs_dir(self):
        self.assertFalse(programs_dir().exists())
        set_link("p", _make_bin_dir(Path(self.tmp)))
        self.assertTrue(programs_dir().is_dir())

    def test_bad_target_leaves_existing_link(self):
        target = _make_bin_dir(Path(self.tmp))
        set_link("p", target)
        with self.assertRaises(SymlinkError):
            set_link("p", Path(self.tmp) / "nope")
        self.assertEqual(current_target("p"), target)

    def test_remove_link(self):
        set_link("p", _make_bin_dir(Path(self.tmp)))
        remove_link("p")
        self.assertIsNone(current_target("p"))

    def test_remove_dangling_link(self):
        programs_dir().mkdir(parents=True, exist_ok=True)
        link = link_path("p")
        os.symlink(Path(self.tmp) / "gone", link)
        remove_link("p")
        self.assertFalse(link.exists())
        self.assertFalse(link.is_symlink())

    def test_remove_missing_link_is_noop(self):
        remove_link("never-existed")

    def test_current_target_none_when_absent(self):
        self.assertIsNone(current_target("never-existed"))

    def test_no_tmp_files_left(self):
        set_link("p", _make_bin_dir(Path(self.tmp)))
        self.assertEqual(list(programs_dir().glob(".*.tmp")), [])

    def test_set_shim_creates_real_dir_with_symlinks(self):
        source = _make_mixed_bin_dir(Path(self.tmp))
        set_shim("prog", source)
        link = link_path("prog")
        self.assertTrue(link.is_dir())
        self.assertFalse(link.is_symlink())
        self.assertEqual((link / "prog").resolve(), (source / "prog").resolve())
        self.assertTrue((link / "notes.txt").is_symlink())
        self.assertTrue((link / "sub").is_symlink())

    def test_set_shim_replaces_contents(self):
        v1 = _make_mixed_bin_dir(Path(self.tmp), "v1")
        v2bin = Path(self.tmp) / "v2" / "bin"
        v2bin.mkdir(parents=True)
        exe = v2bin / "other"
        exe.write_text("#!/bin/sh\n", encoding="utf-8")
        exe.chmod(0o755)
        set_shim("prog", v1)
        set_shim("prog", v2bin)
        link = link_path("prog")
        self.assertFalse((link / "prog").exists())
        self.assertEqual((link / "other").resolve(), exe.resolve())

    def test_set_shim_bad_target_leaves_existing_intact(self):
        source = _make_mixed_bin_dir(Path(self.tmp))
        set_shim("prog", source)
        with self.assertRaises(SymlinkError):
            set_shim("prog", Path(self.tmp) / "missing")
        self.assertEqual(
            (link_path("prog") / "prog").resolve(), (source / "prog").resolve()
        )

    def test_set_shim_no_executable_raises(self):
        empty = Path(self.tmp) / "empty"
        empty.mkdir()
        with self.assertRaises(SymlinkError):
            set_shim("prog", empty)

    def test_set_shim_staging_failure_leaves_previous_intact(self):
        source = _make_mixed_bin_dir(Path(self.tmp))
        set_shim("prog", source)
        with mock.patch("os.symlink", side_effect=OSError("boom")):
            with self.assertRaises(OSError):
                set_shim("prog", source)
        self.assertEqual(
            (link_path("prog") / "prog").resolve(), (source / "prog").resolve()
        )
        self.assertFalse((programs_dir() / ".prog.shim.tmp").exists())

    def test_set_shim_cleans_leftovers(self):
        source = _make_mixed_bin_dir(Path(self.tmp))
        set_shim("prog", source)
        tmpdir = programs_dir() / ".prog.shim.tmp"
        tmpdir.mkdir()
        (tmpdir / "stale").symlink_to(source / "prog")
        olddir = programs_dir() / ".prog.old"
        olddir.mkdir()
        (olddir / "stale").symlink_to(source / "prog")
        set_shim("prog", source)
        self.assertFalse(tmpdir.exists())
        self.assertFalse(olddir.exists())

    def test_set_shim_leftover_real_dir_raises(self):
        source = _make_mixed_bin_dir(Path(self.tmp))
        set_shim("prog", source)
        olddir = programs_dir() / ".prog.old"
        olddir.mkdir()
        (olddir / "real").mkdir()
        with self.assertRaises(SymlinkError):
            set_shim("prog", source)
        self.assertEqual(
            (link_path("prog") / "prog").resolve(), (source / "prog").resolve()
        )

    def test_remove_shim_leaves_nothing(self):
        source = _make_mixed_bin_dir(Path(self.tmp))
        set_shim("prog", source)
        remove_shim("prog")
        self.assertFalse(link_path("prog").exists())
        self.assertEqual(list(programs_dir().iterdir()), [])

    def test_remove_shim_missing_is_noop(self):
        remove_shim("ghost")
        self.assertFalse(link_path("ghost").exists())

    def test_remove_shim_refuses_real_directory(self):
        source = _make_mixed_bin_dir(Path(self.tmp))
        set_shim("prog", source)
        (link_path("prog") / "real").mkdir()
        with self.assertRaises(SymlinkError):
            remove_shim("prog")
        self.assertTrue(link_path("prog").is_dir())
        self.assertTrue((link_path("prog") / "prog").is_symlink())

    def test_shim_matches_true_after_set_shim(self):
        source = _make_mixed_bin_dir(Path(self.tmp))
        set_shim("prog", source)
        self.assertTrue(shim_matches("prog", source))

    def test_shim_matches_false_when_entry_repointed(self):
        source = _make_mixed_bin_dir(Path(self.tmp))
        other = _make_bin_dir(Path(self.tmp), "other")
        set_shim("prog", source)
        (link_path("prog") / "prog").unlink()
        os.symlink(other / "prog", link_path("prog") / "prog")
        self.assertFalse(shim_matches("prog", source))

    def test_shim_matches_false_when_missing(self):
        self.assertFalse(shim_matches("ghost", Path(self.tmp) / "bin"))

    def test_shim_matches_false_when_symlink_exposure(self):
        target = _make_bin_dir(Path(self.tmp))
        set_link("prog", target)
        self.assertFalse(shim_matches("prog", target))

    def test_shim_matches_false_when_empty(self):
        programs_dir().mkdir(parents=True, exist_ok=True)
        link_path("prog").mkdir()
        self.assertFalse(shim_matches("prog", Path(self.tmp) / "bin"))


if __name__ == "__main__":
    unittest.main()