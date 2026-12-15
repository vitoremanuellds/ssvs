"""Smoke tests for ssvs.config — isolated via SSVS_HOME so the real home is untouched."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from ssvs.config import (
    Config,
    ConfigError,
    base_dir,
    configs_dir,
    delete,
    list_programs,
    load,
    save,
    validate,
)


class ConfigStoreTests(unittest.TestCase):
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

    def test_base_dir_honors_env(self):
        self.assertEqual(base_dir(), Path(self.tmp))

    def test_configs_dir_under_base(self):
        self.assertEqual(configs_dir(), Path(self.tmp) / "configs")

    def test_save_load_roundtrip(self):
        cfg = Config(program="llama.cpp", folder="/abs/versions", current=None, bin_path="build/bin")
        save("llama.cpp", cfg)
        self.assertEqual(load("llama.cpp"), cfg)

    def test_current_preserved(self):
        save("p", Config(program="p", folder="/abs", current="b5123", bin_path="bin"))
        self.assertEqual(load("p").current, "b5123")

    def test_tilde_expanded_at_load(self):
        save("p", Config(program="p", folder="~/data", current=None, bin_path="bin"))
        self.assertEqual(load("p").folder, os.path.expanduser("~/data"))

    def test_missing_raises(self):
        with self.assertRaises(ConfigError):
            load("nope")

    def test_corrupt_raises(self):
        configs_dir().mkdir(parents=True, exist_ok=True)
        (configs_dir() / "bad.json").write_text("{not json", encoding="utf-8")
        with self.assertRaises(ConfigError):
            load("bad")

    def test_validate_rejects_empty_folder(self):
        with self.assertRaises(ConfigError):
            validate(Config(program="p", folder="", current=None, bin_path="bin"))

    def test_link_mode_default_when_missing(self):
        configs_dir().mkdir(parents=True, exist_ok=True)
        (configs_dir() / "old.json").write_text(
            '{"program": "old", "folder": "/x", "current": null, "bin_path": "bin"}',
            encoding="utf-8",
        )
        self.assertEqual(load("old").link_mode, "shim")

    def test_link_mode_invalid_raises_on_load(self):
        configs_dir().mkdir(parents=True, exist_ok=True)
        (configs_dir() / "bad.json").write_text(
            '{"program": "bad", "folder": "/x", "current": null, '
            '"bin_path": "bin", "link_mode": "hardlink"}',
            encoding="utf-8",
        )
        with self.assertRaises(ConfigError):
            load("bad")

    def test_link_mode_invalid_raises_on_save(self):
        cfg = Config(program="p", folder="/x", current=None, bin_path="bin", link_mode="nope")
        with self.assertRaises(ConfigError):
            validate(cfg)
        with self.assertRaises(ConfigError):
            save("p", cfg)

    def test_link_mode_roundtrip(self):
        cfg = Config(program="p", folder="/x", current=None, bin_path="bin", link_mode="shim")
        save("p", cfg)
        self.assertEqual(load("p"), cfg)
        self.assertEqual(load("p").link_mode, "shim")

    def test_list_programs(self):
        save("a", Config(program="a", folder="/x", current=None, bin_path="bin"))
        save("b", Config(program="b", folder="/y", current=None, bin_path="bin"))
        self.assertEqual(list_programs(), ["a", "b"])

    def test_delete_removes_config(self):
        save("p", Config(program="p", folder="/x", current=None, bin_path="bin"))
        delete("p")
        self.assertEqual(list_programs(), [])
        with self.assertRaises(ConfigError):
            load("p")

    def test_delete_missing_raises(self):
        with self.assertRaises(ConfigError):
            delete("nope")

    def test_no_tmp_files_left(self):
        save("p", Config(program="p", folder="/x", current=None, bin_path="bin"))
        self.assertEqual(list(configs_dir().glob("*.tmp")), [])


if __name__ == "__main__":
    unittest.main()
