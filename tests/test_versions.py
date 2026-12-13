"""Tests for ssvs.versions — isolated via SSVS_HOME so the real home is untouched."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from ssvs.versions import list_versions


class VersionListingTests(unittest.TestCase):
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

    def test_sorted_dirs(self):
        folder = Path(self.tmp) / "versions"
        (folder / "v2").mkdir(parents=True)
        (folder / "v1").mkdir(parents=True)
        self.assertEqual(list_versions(folder), ["v1", "v2"])

    def test_files_excluded(self):
        folder = Path(self.tmp) / "versions"
        folder.mkdir()
        (folder / "v1").mkdir()
        (folder / "notes.txt").write_text("x", encoding="utf-8")
        self.assertEqual(list_versions(folder), ["v1"])

    def test_missing_folder(self):
        self.assertEqual(list_versions(Path(self.tmp) / "nope"), [])

    def test_empty_folder(self):
        folder = Path(self.tmp) / "versions"
        folder.mkdir()
        self.assertEqual(list_versions(folder), [])


if __name__ == "__main__":
    unittest.main()