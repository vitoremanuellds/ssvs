"""Tests for ssvs.cli — isolated via SSVS_HOME so the real home is untouched."""

import contextlib
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from ssvs import cli
from ssvs.config import load
from ssvs.init import init_path


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ssvs-test-")
        self._prev = os.environ.get("SSVS_HOME")
        os.environ["SSVS_HOME"] = self.tmp
        self.folder = Path(self.tmp) / "versions"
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


if __name__ == "__main__":
    unittest.main()