"""HD44780 character LCD over 4-bit GPIO (via RPLCD).

Pi-only: imports RPLCD and RPi.GPIO at module scope, so it raises anywhere else.
Install with the extra: `pip install lcdshell[rpi]`. Everything else in lcdshell
imports without it -- that separation is what keeps the router unit-testable
off-device.
"""

import time

try:
    from RPLCD import CharLCD
    from RPi import GPIO
except ModuleNotFoundError as exc:  # pragma: no cover - depends on the host
    raise ModuleNotFoundError(
        f"lcdshell's HD44780 driver needs {exc.name!r}, which ships with the "
        "'rpi' extra and only installs on a Raspberry Pi:\n"
        "    pip install 'lcdshell[rpi]'\n"
        "Off-device, use lcdshell.hal.NullDisplay or the curses simulator "
        "(python -m lcdshell.simulator) instead."
    ) from exc

from ..core.scroll import (
    ARROW_DOWN_BITMAP,
    ARROW_UP_BITMAP,
)

# 4-bit mode, GPIO.BOARD numbering.
PIN_RS = 11
PIN_E = 13
PINS_DATA = [16, 18, 15, 22]


class HD44780Display:
    """A 20x2 (or other) HD44780 panel.

    All LCD access must happen on the thread that owns GPIO — the same one that
    scans the keypad — so nothing races on the bus and no lock is needed here.

    `glyphs` is an optional {slot: bitmap} map loaded into CGRAM at init. Slots
    0 and 1 default to the up/down arrows the A00 ROM lacks (see core/scroll.py);
    pass your own to add more, e.g. status indicators in slots 2-7.
    """

    def __init__(
        self,
        cols: int = 20,
        rows: int = 2,
        *,
        pin_rs: int = PIN_RS,
        pin_e: int = PIN_E,
        pins_data=None,
        charmap: str = "A00",
        glyphs: dict | None = None,
    ):
        self.cols = cols
        self.rows = rows
        self.lcd = CharLCD(
            numbering_mode=GPIO.BOARD,
            cols=cols,
            rows=rows,
            pin_rs=pin_rs,
            pin_e=pin_e,
            pins_data=list(pins_data or PINS_DATA),
            charmap=charmap,
            auto_linebreaks=True,
        )
        self._pin_e = pin_e
        self._glyphs = {0: ARROW_UP_BITMAP, 1: ARROW_DOWN_BITMAP}
        if glyphs:
            self._glyphs.update(glyphs)
        self._setup()

    def _setup(self) -> None:
        GPIO.setup(self._pin_e, GPIO.OUT)
        time.sleep(1)
        for slot, bitmap in self._glyphs.items():
            self.lcd.create_char(slot, bitmap)
        self.lcd.clear()
        self.lcd.home()
        time.sleep(1)

    def home(self) -> None:
        self.lcd.home()
        time.sleep(0.1)

    def clear(self) -> None:
        self.lcd.clear()
        time.sleep(0.1)

    def write(self, text: str) -> None:
        self.lcd.write_string(text)
        time.sleep(0.1)

    def message(self, top: str, bottom: str = "") -> None:
        """Show up to `rows` lines, overwriting each line in place.

        No clear() here on purpose: clearing blanks the whole panel, and with
        the write delays it stays blank long enough to read as a flicker on
        every update (e.g. each digit typed into a keypad screen). Instead each
        line is repositioned and rewritten padded to the full width, so stale
        trailing characters are overwritten without ever blanking the screen --
        the panel's own DDRAM is the buffer. The one-time clear when switching
        apps lives in the router; within an app, updates are flicker-free.
        RPLCD handles its own instruction timing, so no per-write sleeps.
        """
        for row, text in enumerate((top, bottom)[: self.rows]):
            self.lcd.cursor_pos = (row, 0)
            self.lcd.write_string(text[: self.cols].ljust(self.cols))
