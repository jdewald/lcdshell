"""Hardware stand-ins and the curses LCD renderer.

Lets you drive the **real** router and the **real** apps from your keyboard and
watch a character LCD render exactly as it would on the device. Nothing here
touches GPIO, so it runs anywhere.

Split from ccphone's simulator: the panel, the fake devices and the key
translation are generic; the fake *back-ends* (a payment processor, a SIP
stack) belong to whoever is being simulated.
"""

from __future__ import annotations

import curses
from dataclasses import dataclass
from typing import Callable, Optional

from ..core.keymap import Keymap
from ..core.scroll import ARROW_DOWN, ARROW_UP

# LCD control chars rendered as printable stand-ins in the terminal. The
# up/down arrows are CGRAM slots 0/1 -- i.e. chr(0)/chr(1) -- so without an
# entry here every scroll indicator would show as "?".
GLYPH_SUBSTITUTES = {
    ARROW_UP: "↑",
    ARROW_DOWN: "↓",
    # HD44780 A00 ROM codes, not CGRAM. In a terminal 0x7F is DEL and 0x7E is a
    # literal "~", so both need substituting to show what the LCD draws.
    "\x7f": "←",
    "\x7e": "→",
}


class CaptureDisplay:
    """Stands in for the panel: stores the lines and calls `on_change`.

    The callback matters: it repaints immediately, even mid-`time.sleep()`
    inside an app, so transient frames ("Authorizing..." -> "Approved") are
    actually visible rather than skipped.
    """

    def __init__(self, on_change: Callable[[], None] = lambda: None, cols: int = 20):
        self.top = ""
        self.bottom = ""
        self.cols = cols
        self._on_change = on_change

    def message(self, top: str, bottom: str = "") -> None:
        self.top = top
        self.bottom = bottom
        self._on_change()

    def clear(self) -> None:
        self.top = ""
        self.bottom = ""
        self._on_change()

    def home(self) -> None:
        pass

    def write(self, text: str) -> None:
        pass


class SimKeypad:
    """Keys pushed by the curses loop; `poll()` drains one per pump, matching
    the real Keypad contract the router uses."""

    scan_interval = 0.02

    def __init__(self):
        self._q: list[str] = []

    def push(self, label: str) -> None:
        self._q.append(label)

    def poll(self) -> Optional[str]:
        return self._q.pop(0) if self._q else None


class SimHub:
    """Event source: `push(event)` enqueues, `poll()` drains one, matching
    InputHub's contract."""

    def __init__(self):
        self._q: list = []

    def start(self) -> None:
        pass

    def push(self, event) -> None:
        self._q.append(event)

    def poll(self):
        return self._q.pop(0) if self._q else None


@dataclass
class Action:
    """What a keystroke means. `kind` is "key" for anything routed to the
    keypad, "quit" to exit, or a host-defined string for simulator controls."""

    kind: str
    label: str = ""


def translate_key(ch: int, keymap: Keymap, extras: Optional[dict] = None) -> Optional[Action]:
    """Map a curses keycode to an Action, or None to ignore it.

    Handles what every device shares: digits, `*`/`#`, the arrow keys (mapped
    through `keymap` to whatever labels this device uses for up/down), and 'q'
    to quit. `extras` adds host-specific bindings as {keycode: Action}, e.g.
    Enter -> a card swipe. Extras are consulted first, so a host can override.
    """
    if extras and ch in extras:
        return extras[ch]
    if ch in (ord("q"), ord("Q")):
        return Action("quit")
    if ch == curses.KEY_UP:
        return Action("key", keymap.up)
    if ch == curses.KEY_DOWN:
        return Action("key", keymap.down)
    if 0 <= ch < 256:
        c = chr(ch)
        if c.isdigit() or c in ("*", "#"):
            return Action("key", c)
    return None


def sanitize(text: str, cols: int = 20) -> str:
    """Make LCD text terminal-safe: swap CGRAM glyphs for printable stand-ins,
    drop other control chars, and pad/clip to the panel width."""
    out = []
    for ch in text:
        if ch in GLYPH_SUBSTITUTES:
            out.append(GLYPH_SUBSTITUTES[ch])
        elif ord(ch) < 32:
            out.append("?")
        else:
            out.append(ch)
    return "".join(out)[:cols].ljust(cols)


class LcdPanel:
    """Draws the LCD in a bezel at a fixed position on a curses screen."""

    def __init__(self, stdscr, display: CaptureDisplay, *, row: int = 2, col: int = 4,
                 cols: int = 20, rows: int = 2,
                 sanitizer: Optional[Callable[[str, int], str]] = None):
        self.stdscr = stdscr
        self.display = display
        self.row = row
        self.col = col
        self.cols = cols
        self.rows = rows
        # A device with its own CGRAM glyphs (a status indicator, a custom
        # symbol) passes a sanitizer that knows their stand-ins; the default
        # handles the arrows lcdshell itself defines.
        self.sanitize = sanitizer or sanitize

    def safe_addstr(self, row: int, col: int, text: str, attr: int = 0) -> None:
        try:
            self.stdscr.addstr(row, col, text, attr)
        except curses.error:
            pass  # writing to the last cell / off-screen is not fatal

    def draw(self) -> None:
        lines = [self.display.top, self.display.bottom][: self.rows]
        bezel_w = self.cols + 4
        self.safe_addstr(self.row, self.col, "┌" + "─" * bezel_w + "┐")
        for i, line in enumerate(lines):
            self.safe_addstr(
                self.row + 1 + i,
                self.col,
                "│  " + self.sanitize(line, self.cols) + "  │",
                curses.A_BOLD,
            )
        self.safe_addstr(self.row + 1 + len(lines), self.col, "└" + "─" * bezel_w + "┘")
        try:
            self.stdscr.refresh()
        except curses.error:
            pass
