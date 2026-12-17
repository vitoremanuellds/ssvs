"""Unit tests for ssvs.pager using synthetic stdin/stdout streams."""

import io
import os
import sys
import unittest
from unittest import mock

from ssvs.pager import is_tty, paginate, resolve_page_size


class _FakeTTY(io.StringIO):
    """A StringIO that reports itself as a TTY."""

    def isatty(self):
        return True


class _InterruptingStream(io.StringIO):
    """A stream whose readline raises KeyboardInterrupt (simulates Ctrl-C)."""

    def readline(self, *args):
        raise KeyboardInterrupt


class IsTTYTests(unittest.TestCase):
    def test_stringio_is_not_tty(self):
        self.assertFalse(is_tty(io.StringIO()))

    def test_fake_tty_is_tty(self):
        self.assertTrue(is_tty(_FakeTTY()))

    def test_defaults_to_stdin(self):
        self.assertIsInstance(is_tty(), bool)

    def test_stream_without_isatty_is_not_tty(self):
        self.assertFalse(is_tty(object()))

    def test_none_stdin_is_not_tty(self):
        with mock.patch.object(sys, "stdin", None):
            self.assertFalse(is_tty())


class ResolvePageSizeTests(unittest.TestCase):
    def test_negative_raises(self):
        with self.assertRaises(ValueError):
            resolve_page_size(-1, interactive=True)

    def test_negative_raises_even_when_not_interactive(self):
        with self.assertRaises(ValueError):
            resolve_page_size(-1, interactive=False)

    def test_non_interactive_returns_zero(self):
        self.assertEqual(resolve_page_size(10, interactive=False), 0)
        self.assertEqual(resolve_page_size(None, interactive=False), 0)

    def test_explicit_value(self):
        self.assertEqual(resolve_page_size(5, interactive=True), 5)
        self.assertEqual(resolve_page_size(0, interactive=True), 0)

    def test_auto_uses_terminal_height(self):
        size = os.terminal_size((80, 10))
        self.assertEqual(
            resolve_page_size(None, interactive=True, terminal_size=size), 10
        )

    def test_auto_falls_back_when_lines_zero(self):
        size = os.terminal_size((80, 0))
        self.assertEqual(
            resolve_page_size(None, interactive=True, terminal_size=size), 20
        )


class PaginateTests(unittest.TestCase):
    def run_paginate(self, items, *, page_size, commands, allow_select=False, render=str):
        stdin = io.StringIO("".join(cmd + "\n" for cmd in commands))
        stdout = io.StringIO()
        result = paginate(
            items,
            render,
            page_size=page_size,
            input_stream=stdin,
            output_stream=stdout,
            allow_select=allow_select,
        )
        return result, stdout.getvalue()

    def test_page_splitting_and_enter_advances(self):
        result, out = self.run_paginate(
            ["a", "b", "c", "d", "e"], page_size=2, commands=["", "", ""]
        )
        self.assertIsNone(result)
        for line in ["1. a", "2. b", "3. c", "4. d", "5. e"]:
            self.assertIn(line, out)

    def test_enter_on_last_page_ends(self):
        result, out = self.run_paginate(["a", "b", "c"], page_size=2, commands=["", ""])
        self.assertIsNone(result)
        self.assertIn("3. c", out)

    def test_p_goes_back_and_noops_on_first(self):
        result, out = self.run_paginate(
            ["a", "b", "c", "d", "e"], page_size=2, commands=["", "p", "q"]
        )
        self.assertIsNone(result)
        self.assertEqual(out.count("1. a"), 2)  # initial page 0 + after p
        self.assertEqual(out.count("3. c"), 1)  # page 1 shown once

    def test_p_noop_on_first_page_does_not_wrap(self):
        result, out = self.run_paginate(
            ["a", "b", "c", "d", "e"], page_size=2, commands=["p"]
        )
        self.assertIsNone(result)  # EOF after the no-op re-print
        self.assertNotIn("5. e", out)  # never wrapped to the last page
        self.assertEqual(out.count("1. a"), 2)

    def test_number_selects_by_global_index(self):
        result, _ = self.run_paginate(
            ["a", "b", "c"], page_size=2, commands=["2"], allow_select=True
        )
        self.assertEqual(result, "b")

    def test_select_across_pages_uses_global_index(self):
        items = [f"v{i}" for i in range(1, 26)]  # 25 items
        result, out = self.run_paginate(
            items, page_size=20, commands=["", "21"], allow_select=True
        )
        self.assertEqual(result, "v21")
        self.assertIn("21. v21", out)

    def test_quit_returns_none(self):
        result, _ = self.run_paginate(["a", "b", "c"], page_size=2, commands=["q"])
        self.assertIsNone(result)

    def test_eof_returns_none(self):
        result, out = self.run_paginate(["a", "b"], page_size=2, commands=[])
        self.assertIsNone(result)
        self.assertIn("1. a", out)  # page 0 shown before EOF

    def test_ctrl_c_returns_none(self):
        stdout = io.StringIO()
        result = paginate(
            ["a", "b", "c"],  # two pages, so the read (and interrupt) happens
            str,
            page_size=2,
            input_stream=_InterruptingStream(),
            output_stream=stdout,
        )
        self.assertIsNone(result)

    def test_page_size_zero_prints_all_without_prompting(self):
        result, out = self.run_paginate(
            ["a", "b", "c", "d", "e"], page_size=0, commands=[]
        )
        self.assertIsNone(result)
        for line in ["1. a", "5. e"]:
            self.assertIn(line, out)
        self.assertNotIn("[ENTER]", out)  # no control hint when paging is off

    def test_negative_page_size_raises(self):
        with self.assertRaises(ValueError):
            self.run_paginate(["a"], page_size=-1, commands=[])

    def test_allow_select_false_ignores_numbers(self):
        result, _ = self.run_paginate(
            ["a", "b", "c"], page_size=2, commands=["1", "q"], allow_select=False
        )
        self.assertIsNone(result)  # "1" did not select; q ended it

    def test_out_of_range_number_does_not_select(self):
        result, _ = self.run_paginate(
            ["a", "b"], page_size=2, commands=["9", "q"], allow_select=True
        )
        self.assertIsNone(result)  # 9 out of range -> re-print; q ended it

    def test_empty_items_prints_nothing(self):
        result, out = self.run_paginate([], page_size=2, commands=[])
        self.assertIsNone(result)
        self.assertEqual(out, "")

    def test_render_receives_item(self):
        _, out = self.run_paginate(
            ["x", "y"],
            page_size=2,
            commands=["q"],
            render=lambda item: f"<{item}>",
        )
        self.assertIn("1. <x>", out)
        self.assertIn("2. <y>", out)

    def test_single_page_list_prints_without_prompt(self):
        stdin = io.StringIO("q\n")
        stdout = io.StringIO()
        result = paginate(
            ["a", "b"], str, page_size=5, input_stream=stdin, output_stream=stdout
        )
        self.assertIsNone(result)
        self.assertEqual(stdin.getvalue(), "q\n")  # never read
        out = stdout.getvalue()
        self.assertIn("1. a", out)
        self.assertNotIn("choice:", out)
        self.assertNotIn("[ENTER]", out)

    def test_single_page_picker_still_prompts(self):
        stdin = io.StringIO("2\n")
        stdout = io.StringIO()
        result = paginate(
            ["a", "b"],
            str,
            page_size=5,
            input_stream=stdin,
            output_stream=stdout,
            allow_select=True,
        )
        self.assertEqual(result, "b")
        out = stdout.getvalue()
        self.assertIn("choice:", out)
        self.assertIn("[n] select", out)
        self.assertNotIn("[p] prev", out)  # no-op on a single page

    def test_prompt_prefix_printed_before_each_read(self):
        _, out = self.run_paginate(
            ["a", "b", "c", "d"], page_size=2, commands=["", "q"]
        )
        self.assertEqual(out.count("choice: "), 2)

    def test_hint_omits_prev_on_first_page(self):
        _, out = self.run_paginate(
            ["a", "b", "c", "d"], page_size=2, commands=["", "q"]
        )
        self.assertIn("[ENTER] next · [q] quit", out)
        self.assertIn("[ENTER] done · [p] prev · [q] quit", out)

    def test_blocks_separated_by_blank_lines(self):
        _, out = self.run_paginate(
            ["a", "b"], page_size=5, commands=["q"], allow_select=True
        )
        self.assertIn("2. b\n\n[n] select", out)
        self.assertIn("[q] quit\n\nchoice: ", out)

    def test_prompt_line_closed_after_selection(self):
        _, out = self.run_paginate(
            ["a", "b", "c"], page_size=2, commands=["2"], allow_select=True
        )
        self.assertTrue(out.endswith("choice: \n"))

    def test_next_page_follows_terminated_prompt_line(self):
        _, out = self.run_paginate(
            ["a", "b", "c", "d"], page_size=2, commands=["", "q"]
        )
        self.assertIn("choice: \n3. c", out)


if __name__ == "__main__":
    unittest.main()