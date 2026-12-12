"""Smoke tests for ssvs.init — isolated via SSVS_HOME so the real home is untouched."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from ssvs.config import Config, save
from ssvs.init import generate, init_path, pathmunge_line, rc_source_line, render


class InitFileTests(unittest.TestCase):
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

    def _register(self, name):
        config = Config(
            program=name,
            folder=str(Path(self.tmp) / name),
            current=None,
            bin_path="bin",
        )
        save(name, config)

    def test_init_path_under_base(self):
        self.assertEqual(init_path(), Path(self.tmp) / "init.bash")

    def test_pathmunge_line_format(self):
        self.assertEqual(
            pathmunge_line(Path("/x/programs/p")), 'ssvs_pathmunge "/x/programs/p"'
        )

    def test_render_empty_has_function(self):
        content = render([])
        self.assertIn("ssvs_pathmunge()", content)
        self.assertIn("do not edit", content)

    def test_render_has_dedupe_guard(self):
        self.assertIn('case ":${PATH}:"', render([]))

    def test_render_includes_each_program(self):
        content = render([Path("/x/programs/a"), Path("/x/programs/b")])
        self.assertIn('ssvs_pathmunge "/x/programs/a"', content)
        self.assertIn('ssvs_pathmunge "/x/programs/b"', content)

    def test_generate_empty(self):
        path = generate()
        self.assertEqual(path, init_path())
        self.assertTrue(path.exists())
        self.assertIn("ssvs_pathmunge()", path.read_text(encoding="utf-8"))

    def test_generate_one_line_per_program(self):
        self._register("llama.cpp")
        self._register("other")
        content = generate().read_text(encoding="utf-8")
        llama = str(Path(self.tmp) / "programs" / "llama.cpp")
        other = str(Path(self.tmp) / "programs" / "other")
        self.assertIn(f'ssvs_pathmunge "{llama}"', content)
        self.assertIn(f'ssvs_pathmunge "{other}"', content)

    def test_generate_is_idempotent(self):
        self._register("p")
        self.assertEqual(
            generate().read_text(encoding="utf-8"),
            generate().read_text(encoding="utf-8"),
        )

    def test_generate_leaves_no_tmp(self):
        self._register("p")
        generate()
        self.assertEqual(list(Path(self.tmp).glob("*.tmp")), [])

    def test_rc_source_line(self):
        line = rc_source_line()
        self.assertIn(str(init_path()), line)
        self.assertIn("[ -f", line)
        self.assertIn("source", line)


if __name__ == "__main__":
    unittest.main()