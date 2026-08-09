"""A read-only scrolling list of records (a log, a diagnostics table).

The difference from MenuApp: rows aren't launchers, and scrolling clamps rather
than wrapping -- running off the end of a log and reappearing at the top is
disorienting in a way a menu isn't.
"""

from __future__ import annotations

from typing import Callable, Optional, Sequence

from ..core.keymap import Keymap
from .base import ScrollApp


class ListApp(ScrollApp):
    """Scroll a list of (top, bottom) row pairs.

    Rows may be supplied up front, or produced on demand by overriding
    `rows()` -- which is what a live screen (registration state, uptime) wants,
    since its content changes while it's open.
    """

    title = "LIST"
    wrap = False

    def __init__(
        self,
        display,
        keymap: Keymap,
        rows: Sequence[tuple[str, str]] = (),
        *,
        exit_app: Optional[Callable[[], None]] = None,
        show_arrows: bool = True,
        cols: int = 20,
    ):
        self._rows = list(rows)
        self.show_arrows = show_arrows
        super().__init__(
            display, keymap, count=len(self._rows), exit_app=exit_app, cols=cols
        )

    def rows(self) -> Sequence[tuple[str, str]]:
        """The rows to display. Override for content that changes while open."""
        return self._rows

    def set_rows(self, rows: Sequence[tuple[str, str]]) -> None:
        self._rows = list(rows)
        self.set_count(len(self._rows))

    def render_row(self, index: int) -> tuple[str, str]:
        rows = self.rows()
        if index >= len(rows):
            return self.empty_message()
        top, bottom = rows[index]
        return (self.with_arrows(top) if self.show_arrows else top, bottom)

    def empty_message(self) -> tuple[str, str]:
        return (self.title, "(empty)")


class LiveListApp(ListApp):
    """A ListApp whose rows are recomputed every tick.

    For screens that must reflect state changing underneath them (a SIP
    registration recovering while you watch). `show()`'s change-guard means a
    steady screen still costs no bus traffic.
    """

    def tick(self) -> None:
        rows = self.rows()
        if len(rows) != self._scroll.count:
            self.set_count(len(rows))
        self.render()
