"""Smoke tests for ssvs.symlink — isolated via SSVS_HOME so the real home is untouched."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from ssvs.symlink import (
    SymlinkError,
    current_target,
    has_executable,
    list_executables,
    link_path,
    programs_dir,
    remove_link,
    set_link,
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


if __name__ == "__main__":
    unittest.main()