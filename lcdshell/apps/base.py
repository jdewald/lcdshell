"""Shared plumbing for scrolling apps.

`ScrollApp` is the pattern every list-shaped screen in the original ccphone
repeated by hand: a Scroller, a paint-only-on-change guard, a cache drop on
(re)entry, and BACK-exits-me. Subclasses supply rows and a renderer.

The cache drop in `_repaint` is not decoration. The router blanks the display on
every transition, so a change-guard that still remembers the last write would
suppress the identical repaint and leave the screen dead -- a real bug ("can't
get back into the menu") the original hit on hardware.
"""

from __future__ import annotations

import logging
from typing import Callable, Optional, Sequence

from ..core.keymap import Keymap
from ..core.scroll import ARROW_DOWN, ARROW_UP, Scroller

logger = logging.getLogger(__name__)

# When more than one row is shown one at a time, the last two columns of line 1
# carry the up/down indicators, so labels get the remaining width.
ARROW_COLS = 2


class ScrollApp:
    """A one-row-at-a-time scrolling screen.

    Subclass and implement `render_row(index) -> (top, bottom)`; override
    `empty_message()` if "(empty)" isn't right. `wrap=True` cycles past the ends
    (menus); `wrap=False` clamps (a log).
    """

    title = ""
    wrap = False

    def __init__(
        self,
        display,
        keymap: Keymap,
        *,
        count: int = 0,
        exit_app: Optional[Callable[[], None]] = None,
        cols: int = 20,
    ):
        self.display = display
        self.keymap = keymap
        self.cols = cols
        self._exit = exit_app
        self._scroll = Scroller(count, wrap=self.wrap)
        self._last_shown: Optional[tuple[str, str]] = None

    # -- subclass hooks ---------------------------------------------------

    def render_row(self, index: int) -> tuple[str, str]:
        raise NotImplementedError

    def empty_message(self) -> tuple[str, str]:
        return (self.title or "EMPTY", "(empty)")

    def on_select(self) -> None:
        """The select key was pressed on the current row. Default: nothing."""

    # -- App protocol -----------------------------------------------------

    def start(self) -> None:
        """Nothing to bring up; present for App-protocol parity."""

    def on_activate(self) -> None:
        """Fresh entry: back to the first row."""
        self._scroll.index = 0
        self._repaint()

    def on_resume(self) -> None:
        """Re-revealed after a child popped: keep position, just repaint."""
        self._repaint()

    def on_deactivate(self) -> None:
        pass

    def on_event(self, event) -> None:
        """No-op: scrolling screens are keypad-only."""

    def tick(self) -> None:
        """No-op: no background work of its own."""

    def on_key(self, label: str) -> None:
        if self.keymap.is_select(label):
            self.on_select()
        elif self.keymap.is_back(label):
            self.exit()
        elif self.keymap.is_up(label):
            self._scroll.up()
            self.render()
        elif self.keymap.is_down(label):
            self._scroll.down()
            self.render()

    # -- internals ---------------------------------------------------------

    @property
    def index(self) -> int:
        return self._scroll.index

    @index.setter
    def index(self, value: int) -> None:
        n = self._scroll.count
        self._scroll.index = max(0, min(value, n - 1)) if n else 0

    def set_count(self, count: int) -> None:
        """Re-point the scroller at a different number of rows."""
        keep = self._scroll.index
        self._scroll = Scroller(count, wrap=self.wrap, index=keep)

    def exit(self) -> None:
        """Done -- ask the router to pop us (BACK == exit here)."""
        if self._exit is not None:
            self._exit()

    def _repaint(self) -> None:
        # See the module docstring: drop the cache so (re)entry always paints.
        self._last_shown = None
        self.render()

    def render(self) -> None:
        if self._scroll.count <= 0:
            top, bottom = self.empty_message()
        else:
            top, bottom = self.render_row(self._scroll.index)
        self.show(top, bottom)

    def with_arrows(self, label: str) -> str:
        """Right-align up/down indicators onto `label`, if there's more to see.

        A single row gets the full width and no arrows -- nothing to scroll.
        """
        if self._scroll.count <= 1:
            return label[: self.cols]
        width = self.cols - ARROW_COLS
        up = ARROW_UP if self._scroll.has_above else " "
        down = ARROW_DOWN if self._scroll.has_below else " "
        return label[:width].ljust(width) + up + down

    def show(self, top: str, bottom: str = "") -> None:
        """Paint only if something changed (avoids needless bus traffic)."""
        if self._last_shown == (top, bottom):
            return
        self.display.message(top, bottom)
        self._last_shown = (top, bottom)
