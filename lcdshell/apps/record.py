"""A (name, value) record screen: both lines are content.

The layout question a 2-line panel forces: where do the scroll arrows go?

`MenuApp` puts both on line 1, because line 2 is soft-key labels. But when both
lines carry *data* -- a diagnostics table, a log entry, a settings value -- there
is no spare line, so each line gives up its last column to one arrow:

    line 1:  "<n>/<N> UPLINK HOST  " + up-arrow     (col 20)
    line 2:  "10.0.0.5:8583       " + down-arrow    (col 20)

That reads as a single scrollbar running down the right edge, and it costs one
column instead of a whole line. It's the common case for a character LCD, which
is why it lives here rather than in each device's code.

BACK is assumed to be a real button (`Keymap.back`, plus `Keymap.exit_key` if the
device has a global escape) rather than an on-screen label -- there's nowhere to
draw one. Render a hint on line 2 only if your rows leave room.
"""

from __future__ import annotations

from ..core.scroll import ARROW_DOWN, ARROW_UP
from .listapp import LiveListApp

DEFAULT_COLS = 20


class RecordApp(LiveListApp):
    """Scroll (name, value) pairs, one per screen, one arrow per line.

    Subclasses implement `rows()` (or pass `rows=` at construction). Rows are
    recomputed on every render, so a screen reflects state that changes while
    it's open -- a link recovering, a counter advancing -- without being
    re-entered. The change-guard means a steady screen still costs no writes.

    `numbered` prefixes line 1 with "<n>/<N> ", which tells you both where you
    are and how much there is. Turn it off for a single-row screen or when the
    names are long enough to need the width.
    """

    title = "INFO"
    numbered = True

    @property
    def content_cols(self) -> int:
        """Columns available for text: the panel minus the arrow column."""
        return self.cols - 1

    def render_row(self, index: int) -> tuple[str, str]:
        rows = self.rows()
        name, value = rows[index]
        up = ARROW_UP if self._scroll.has_above else " "
        down = ARROW_DOWN if self._scroll.has_below else " "
        top = f"{index + 1}/{len(rows)} {name}" if self.numbered else name
        width = self.content_cols
        return (
            str(top)[:width].ljust(width) + up,
            str(value)[:width].ljust(width) + down,
        )
