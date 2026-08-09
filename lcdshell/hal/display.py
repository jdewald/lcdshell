"""Display helpers that need no hardware.

The `Display` protocol itself lives in core/protocol.py (apps type against it).
Real panels live in drivers/; these two are the ones useful off-device.
"""

from __future__ import annotations


class NullDisplay:
    """Accepts writes and does nothing. For tests and headless bring-up."""

    def __init__(self, cols: int = 20, rows: int = 2):
        self.cols = cols
        self.rows = rows

    def message(self, top: str, bottom: str = "") -> None:
        pass

    def clear(self) -> None:
        pass

    def home(self) -> None:
        pass

    def write(self, text: str) -> None:
        pass


class RecordingDisplay(NullDisplay):
    """Remembers what was painted, so tests can assert on the screen.

    `last` is the most recent (top, bottom) pair; `frames` is every pair in
    order. Truncation and padding are applied exactly as a real panel would, so
    a test catches a line that is too long for the hardware.
    """

    def __init__(self, cols: int = 20, rows: int = 2):
        super().__init__(cols, rows)
        self.frames: list[tuple[str, str]] = []
        self.clears = 0

    @property
    def last(self) -> tuple[str, str]:
        return self.frames[-1] if self.frames else ("", "")

    def message(self, top: str, bottom: str = "") -> None:
        self.frames.append((top[: self.cols], bottom[: self.cols]))

    def clear(self) -> None:
        self.clears += 1
