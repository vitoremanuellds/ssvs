"""ssvs pager: line-based paging for version lists and pickers.

Stdlib-only — no raw mode, no third-party libraries. Input and output streams
are injectable so the prompt loop is unit-testable with synthetic streams.
"""

import os
import shutil
import sys
from typing import Any, Callable, Sequence, TextIO


def is_tty(stream: TextIO | None = None) -> bool:
    """Return True if ``stream`` (default ``sys.stdin``) is connected to a TTY.

    Streams without an ``isatty`` method — including a ``None`` ``sys.stdin``
    (e.g. under ``pythonw``) — report not-a-TTY instead of raising.
    """
    stream = sys.stdin if stream is None else stream
    isatty = getattr(stream, "isatty", None)
    return bool(isatty()) if callable(isatty) else False


def resolve_page_size(
    value: int | None,
    *,
    interactive: bool | None = None,
    terminal_size: os.terminal_size | None = None,
) -> int:
    """Resolve the effective page size.

    - A negative ``value`` always raises ``ValueError`` (rejected, TTY or not).
    - Not interactive (default: ``sys.stdin`` is not a TTY) -> ``0``: callers
      print everything and never prompt.
    - ``value`` is ``None`` -> the terminal height from ``terminal_size``
      (default ``shutil.get_terminal_size()``, fallback 20 lines).
    - ``value`` is ``0`` -> ``0`` (paging off); ``value`` > 0 -> ``value``.
    """
    if value is not None and value < 0:
        raise ValueError(f"page size must be non-negative, got {value}")
    if interactive is None:
        interactive = is_tty()
    if not interactive:
        return 0
    if value is None:
        if terminal_size is None:
            terminal_size = shutil.get_terminal_size(fallback=(80, 20))
        return terminal_size.lines if terminal_size.lines > 0 else 20
    return value


def _hint(allow_select: bool, is_first: bool, is_last: bool) -> str:
    """Build the control-hint line printed after each page.

    ``[p] prev`` is omitted on the first page — it is a no-op there — so the
    hint only lists controls that actually do something.
    """
    parts = []
    if allow_select:
        parts.append("[n] select")
    if is_last:
        parts.append("[ENTER] done" if not allow_select else "[ENTER] cancel")
    else:
        parts.append("[ENTER] next")
    if not is_first:
        parts.append("[p] prev")
    parts.append("[q] quit")
    return " · ".join(parts)


def paginate(
    items: Sequence[Any],
    render: Callable[[Any], str],
    *,
    page_size: int,
    input_stream: TextIO | None = None,
    output_stream: TextIO | None = None,
    allow_select: bool = False,
) -> Any | None:
    """Page ``items`` to ``output_stream``, reading line commands from ``input_stream``.

    Each visible item is printed as ``"<n>. <render(item)>"`` where ``n`` is the
    global 1-based index; ``render`` returns the line body. Items are shown in
    the order given (callers pass them newest-first) — the pager never reorders.

    Line-based commands:
      - ENTER (empty line): next page; on the last page it ends (returns ``None``).
      - ``p``: previous page (no-op on the first page; never wraps).
      - ``q``: stop (returns ``None``).
      - a number: selects ``items[n-1]`` when ``allow_select`` is true and ``n``
        is in range; otherwise the current page is re-printed unchanged.
      - EOF or Ctrl-C: stop (returns ``None``).

    Each page prints as a block — items, blank line, hint, blank line — then a
    ``choice: `` prompt before the pager reads. Once the input arrives, a
    newline closes the prompt line, so later output never runs into it. When
    every item fits on one page and ``allow_select`` is false, the items print
    with no hint and no prompt and the pager returns ``None`` without reading;
    a one-page picker still prompts, because the selection *is* the input.

    Returns the selected item, or ``None`` when stopped / cancelled / done — the
    pager makes no state change, so the caller decides what each exit means.
    ``page_size == 0`` prints every item without prompting and returns ``None``;
    a negative ``page_size`` raises ``ValueError``. Empty ``items`` print nothing.
    """
    if page_size < 0:
        raise ValueError(f"page size must be non-negative, got {page_size}")
    input_stream = sys.stdin if input_stream is None else input_stream
    output_stream = sys.stdout if output_stream is None else output_stream
    items = list(items)
    total = len(items)
    if total == 0:
        return None
    if page_size == 0:
        for index, item in enumerate(items, 1):
            print(f"{index}. {render(item)}", file=output_stream)
        return None

    last_page = (total - 1) // page_size
    if last_page == 0 and not allow_select:
        # Everything fits on one page: print it and return — no hint, no wait.
        for index, item in enumerate(items, 1):
            print(f"{index}. {render(item)}", file=output_stream)
        return None
    page = 0
    try:
        while True:
            start = page * page_size
            for offset in range(start, min(start + page_size, total)):
                print(f"{offset + 1}. {render(items[offset])}", file=output_stream)
            hint = _hint(allow_select, page == 0, page >= last_page)
            print(file=output_stream)
            print(hint, file=output_stream)
            print(file=output_stream)
            print("choice: ", end="", file=output_stream)
            output_stream.flush()
            line = input_stream.readline()
            print(file=output_stream)  # close the prompt line after the input
            if line == "":  # EOF
                return None
            line = line.strip()
            if line == "":  # ENTER
                if page >= last_page:
                    return None
                page += 1
            elif line == "p":
                if page > 0:
                    page -= 1
            elif line == "q":
                return None
            elif allow_select and line.isdigit():
                index = int(line)
                if 1 <= index <= total:
                    return items[index - 1]
            # Unrecognized input (or a number without selection): the loop
            # re-prints the current page — no state change.
    except KeyboardInterrupt:
        return None