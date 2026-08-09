"""A tiny scroll primitive shared by list/record screens, plus the up/down
arrow glyphs the LCD can't draw on its own.

The HD44780 A00 ROM (see display.py's charmap) has left/right arrows but *no*
up/down ones, so we hand the LCD two custom 5x8 glyphs at init (CGRAM slots 0
and 1) and reference them as `ARROW_UP` / `ARROW_DOWN`. Keeping the glyph
bitmaps here -- a module with no RPi/RPLCD imports -- lets both the (Pi-only)
display and the off-Pi apps/tests share the same character codes.

`Scroller` is just index bookkeeping over `count` rows: which one is selected,
whether there's more above/below (for the arrow indicators), and up/down moves
that either wrap (menus) or clamp (a transaction log). It owns no items and
touches no hardware, so it's trivially unit-testable.
"""

# CGRAM slot 0/1. The DDRAM byte you write to show a custom glyph is just its
# slot number, so the on-screen character is chr(0)/chr(1).
ARROW_UP = "\x00"
ARROW_DOWN = "\x01"

# 5x8 bitmaps (one byte per row, low 5 bits = pixels left..right).
ARROW_UP_BITMAP = [
    0b00100,
    0b01110,
    0b11111,
    0b00100,
    0b00100,
    0b00100,
    0b00100,
    0b00000,
]
ARROW_DOWN_BITMAP = [
    0b00100,
    0b00100,
    0b00100,
    0b00100,
    0b11111,
    0b01110,
    0b00100,
    0b00000,
]

# CGRAM slots 2/3: the SIP status indicator on the phone's top-right corner
# (see phone.py's _top_line). Drawn as signal bars, read as a *level*, because
# there are three states that matter and they form a natural ladder:
#
#   LINK_REGISTERED (full bars)  baresip up AND an account registered -- the
#                                only state in which a call can be placed.
#   LINK_UP         (one stub)   baresip reachable but no account registered:
#                                it's running, the PBX isn't accepting us.
#                                This is the state that used to look "fine".
#   LINK_DOWN       ("!")        baresip itself unreachable.
#   LINK_UNKNOWN    ("?")        connected but no reginfo answer yet.
#
# "!" and "?" come from the character ROM rather than burning CGRAM slots.
LINK_REGISTERED = "\x02"
LINK_UP = "\x03"
LINK_DOWN = "!"
LINK_UNKNOWN = "?"

# Full ladder: three rising bars.
LINK_REGISTERED_BITMAP = [
    0b00000,
    0b00001,
    0b00001,
    0b00101,
    0b00101,
    0b10101,
    0b10101,
    0b00000,
]
# Lowest bar only -- deliberately the *same* baseline as the full glyph so the
# difference reads as signal level, not as a different symbol.
LINK_UP_BITMAP = [
    0b00000,
    0b00000,
    0b00000,
    0b00000,
    0b00000,
    0b10000,
    0b10000,
    0b00000,
]


class Scroller:
    """Selected-index bookkeeping over `count` rows.

    `wrap=True` (menus) cycles past the ends; `wrap=False` (a log) clamps. The
    `has_above`/`has_below` flags drive the up/down arrow indicators. A zero
    `count` is valid and inert -- every move is a no-op and the flags are False.
    """

    def __init__(self, count: int, *, wrap: bool = True, index: int = 0):
        self.count = max(0, count)
        self.wrap = wrap
        self.index = self._clamp(index)

    def _clamp(self, index: int) -> int:
        if self.count <= 0:
            return 0
        return max(0, min(index, self.count - 1))

    def up(self) -> None:
        if self.count <= 0:
            return
        if self.index > 0:
            self.index -= 1
        elif self.wrap:
            self.index = self.count - 1

    def down(self) -> None:
        if self.count <= 0:
            return
        if self.index < self.count - 1:
            self.index += 1
        elif self.wrap:
            self.index = 0

    @property
    def has_above(self) -> bool:
        return self.index > 0

    @property
    def has_below(self) -> bool:
        return self.index < self.count - 1
