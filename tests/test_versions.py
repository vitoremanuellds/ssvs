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

    def test_newest_first(self):
        folder = Path(self.tmp) / "versions"
        (folder / "v2").mkdir(parents=True)
        (folder / "v1").mkdir(parents=True)
        self.assertEqual(list_versions(folder), ["v2", "v1"])

    def test_natural_order_digit_runs(self):
        folder = Path(self.tmp) / "versions"
        for name in ("b4000", "b5000", "b10000"):
            (folder / name).mkdir(parents=True)
        self.assertEqual(list_versions(folder), ["b10000", "b5000", "b4000"])

    def test_natural_order_decimal_versions(self):
        folder = Path(self.tmp) / "versions"
        for name in ("v1.2", "v1.9", "v1.10", "v1.100"):
            (folder / name).mkdir(parents=True)
        self.assertEqual(list_versions(folder), ["v1.100", "v1.10", "v1.9", "v1.2"])

    def test_mixed_names_newest_first(self):
        folder = Path(self.tmp) / "versions"
        for name in ("release-1", "release-2", "release-10"):
            (folder / name).mkdir(parents=True)
        self.assertEqual(list_versions(folder), ["release-10", "release-2", "release-1"])

    def test_tie_break_deterministic(self):
        folder = Path(self.tmp) / "versions"
        (folder / "01.0").mkdir(parents=True)
        (folder / "1.0").mkdir(parents=True)
        self.assertEqual(list_versions(folder), ["1.0", "01.0"])

    def test_text_chunks_case_sensitive(self):
        folder = Path(self.tmp) / "versions"
        (folder / "V1").mkdir(parents=True)
        (folder / "v2").mkdir(parents=True)
        self.assertEqual(list_versions(folder), ["v2", "V1"])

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