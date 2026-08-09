"""Matrix keypad reader: an N x M button matrix on GPIO.

Buttons are wired as a rows x cols matrix. We read it by
driving one column LOW at a time (all other columns held high-impedance) and
sampling the pull-up'd row inputs: a row that reads LOW is a button pressed at
that (row, column) intersection.

The wiring is fully configurable: pass your own rows/cols/keymap. The defaults
below describe a 3x4 telephone dial pad because that is the shape this was first
built against; they are placeholders, not a constraint.

`scan()` does a single non-blocking pass. `keys()` is a blocking, debounced
generator of key labels meant to run on a background thread (see inputs.py).

GPIO access is injectable so the scan/debounce logic can be unit-tested off-Pi;
in production it lazily imports RPi.GPIO.
"""

import time
from typing import Iterator, Optional, Sequence

# Default wiring for a 3x4 telephone dial pad, in GPIO.BOARD numbering to match
# the HD44780 driver. Placeholders — override via Keypad(rows=, cols=).
DEFAULT_ROWS = (29, 31, 33, 35)   # input pins, held HIGH by pull-up
# Output pins, driven LOW one at a time to scan. A caller normally passes its own
# pins explicitly; these only bind for a bare Keypad() in a bench script or test.
# They must be distinct: a repeated pin aliases two columns onto each other and
# the keys in them become indistinguishable.
DEFAULT_COLS = (36, 38, 40, 21, 26, 37, 32, 19)
DEFAULT_KEYMAP = (
    ("1", "2", "3", "^","A", "B", "C", "R3?"),
    ("4", "5", "6", "_", "D", "E", "F", "R2?"),
    ("7", "8", "9", "RED", "G", "H", "I", "R1?"),
    ("*", "0", "#", "MUTE", "J", "K", "L", "NC"),
)

SCAN_INTERVAL = 0.02   # seconds between full-matrix passes (~50 Hz)
DEBOUNCE = 0.03        # a key must read stable this long before it registers


def _default_gpio():
    """Import RPi.GPIO lazily so this module imports on non-Pi hosts."""
    from RPi import GPIO
    return GPIO


class Keypad:
    """Scan a rows x cols button matrix and yield debounced key presses."""

    def __init__(
        self,
        rows: Sequence[int] = DEFAULT_ROWS,
        cols: Sequence[int] = DEFAULT_COLS,
        keymap: Sequence[Sequence[str]] = DEFAULT_KEYMAP,
        *,
        gpio=None,
        scan_interval: float = SCAN_INTERVAL,
        debounce: float = DEBOUNCE,
    ):
        self.rows = list(rows)
        self.cols = list(cols)
        self.keymap = keymap
        if len(self.keymap) < len(self.rows) or any(len(r) < len(self.cols) for r in self.keymap):
            raise ValueError("keymap is smaller than the rows x cols matrix")
        # A pin used twice aliases two lines onto each other, so the keys in them
        # can't be told apart -- on a column that means a press reports whichever
        # label comes first in scan order. That reads as "some buttons do the
        # wrong thing", which is miserable to debug on a bench; fail loudly here
        # instead.
        for name, pins in (("rows", self.rows), ("cols", self.cols)):
            if len(set(pins)) != len(pins):
                raise ValueError(f"duplicate pin in keypad {name}: {pins}")
        self.g = gpio or _default_gpio()
        self.scan_interval = scan_interval
        self.debounce = debounce
        # Debounce state carried across poll() calls.
        self._raw: Optional[str] = None
        self._stable_since = 0.0
        self._emitted: Optional[str] = None
        self._setup()

    def _setup(self) -> None:
        g = self.g
        g.setmode(g.BOARD)
        for row in self.rows:
            g.setup(row, g.IN, pull_up_down=g.PUD_UP)
        for col in self.cols:
            g.setup(col, g.IN)   # start high-impedance; driven per scan

    def scan(self) -> Optional[str]:
        """One full matrix pass. Return the label of a pressed key, or None.

        Reports a single key; on simultaneous presses the first found (in
        column-then-row order) wins.
        """
        g = self.g
        g.setmode(g.BOARD)
        for c, col in enumerate(self.cols):
            g.setup(col, g.OUT)
            g.output(col, g.LOW)         # this column active
            try:
                for r, row in enumerate(self.rows):
                    if g.input(row) == g.LOW:
                        return self.keymap[r][c]
            finally:
                g.setup(col, g.IN)       # release: back to high-Z
        return None

    def poll(self) -> Optional[str]:
        """Do one scan and update debounce state; return a newly-pressed key.

        Call this repeatedly (roughly every scan_interval) from the single thread
        that owns GPIO — the same one that drives the LCD — so the bus is never
        touched concurrently. A held key registers exactly once and must be
        released (a scan reads no key) before it can fire again. Returns None when
        nothing new is pressed.
        """
        key = self.scan()
        now = time.monotonic()
        if key != self._raw:
            self._raw = key
            self._stable_since = now
        if key is None:
            self._emitted = None
            return None
        if self._emitted != key and now - self._stable_since >= self.debounce:
            self._emitted = key
            return key
        return None

    def keys(self, stop=None) -> Iterator[str]:
        """Blocking, debounced generator of key labels — poll() in a loop.

        Only safe when nothing else touches GPIO from another thread. Prefer
        poll() from the main loop when the LCD shares the GPIO bus. `stop` is an
        optional threading.Event that ends the loop when set.
        """
        while stop is None or not stop.is_set():
            key = self.poll()
            if key is not None:
                yield key
            time.sleep(self.scan_interval)
