"""Unit tests for the matrix keypad scan + debounce logic.

These run off-Pi by injecting a fake GPIO that models a column-scanned matrix:
a row reads LOW only while its column is the one currently driven LOW.
"""

import threading

import pytest

from lcdshell.hal import keypad
from lcdshell.hal.keypad import Keypad, DEFAULT_COLS, DEFAULT_ROWS


class FakeGPIO:
    BOARD = "BOARD"
    IN = "IN"
    OUT = "OUT"
    LOW = 0
    HIGH = 1
    PUD_UP = "PUD_UP"

    def __init__(self, pressed=None):
        # set of (row_pin, col_pin) buttons currently held down
        self.pressed = set(pressed or ())
        self._active_col = None

    def setmode(self, mode):
        pass

    def setup(self, pin, direction, pull_up_down=None):
        if direction == self.IN and pin == self._active_col:
            self._active_col = None   # column released back to high-Z

    def output(self, pin, value):
        if value == self.LOW:
            self._active_col = pin     # this column is now active

    def input(self, pin):
        if self._active_col is not None and (pin, self._active_col) in self.pressed:
            return self.LOW
        return self.HIGH


def test_scan_maps_intersection_to_label():
    # row index 1 (pin 31) x col index 1 (pin 36) is "5" in the default keymap
    gpio = FakeGPIO(pressed={(DEFAULT_ROWS[1], DEFAULT_COLS[1])})
    kp = Keypad(gpio=gpio)
    assert kp.scan() == "5"


def test_scan_maps_corner_keys():
    top_left = FakeGPIO(pressed={(DEFAULT_ROWS[0], DEFAULT_COLS[0])})
    bottom_right = FakeGPIO(pressed={(DEFAULT_ROWS[3], DEFAULT_COLS[2])})
    assert Keypad(gpio=top_left).scan() == "1"
    assert Keypad(gpio=bottom_right).scan() == "#"


def test_scan_returns_none_when_idle():
    kp = Keypad(gpio=FakeGPIO())
    assert kp.scan() is None


def test_scan_multi_press_reports_one_key():
    # two keys down at once: scan reports a single label (column-then-row order)
    gpio = FakeGPIO(pressed={
        (DEFAULT_ROWS[0], DEFAULT_COLS[0]),   # "1"
        (DEFAULT_ROWS[3], DEFAULT_COLS[2]),   # "#"
    })
    assert Keypad(gpio=gpio).scan() in {"1", "#"}


def test_keymap_smaller_than_matrix_rejected():
    with pytest.raises(ValueError):
        Keypad(gpio=FakeGPIO(), keymap=(("1", "2"),))  # 1x2 vs 4x3


def test_duplicate_column_pin_rejected():
    """A repeated pin aliases two columns, so their keys can't be told apart --
    a press reports whichever label comes first in scan order. Fail loudly
    rather than leave it to be debugged as "some buttons do the wrong thing"."""
    cols = list(DEFAULT_COLS)
    cols[6] = cols[0]
    with pytest.raises(ValueError, match="duplicate pin"):
        Keypad(gpio=FakeGPIO(), cols=cols)


def test_duplicate_row_pin_rejected():
    rows = list(DEFAULT_ROWS)
    rows[2] = rows[0]
    with pytest.raises(ValueError, match="duplicate pin"):
        Keypad(gpio=FakeGPIO(), rows=rows)


def test_poll_emits_once_per_press_with_release_between():
    kp = Keypad(gpio=FakeGPIO(), debounce=0)
    seq = iter([None, "5", "5", "5", None, "5"])
    kp.scan = lambda: next(seq)  # type: ignore[method-assign]
    # press registers once, holds return None, release re-arms, re-press registers
    assert [kp.poll() for _ in range(6)] == [None, "5", None, None, None, "5"]


def _run_keys(kp, scan_results):
    """Drive keys() off a scripted list of scan() results and collect emissions."""
    stop = threading.Event()
    results = iter(scan_results)

    def fake_scan():
        try:
            return next(results)
        except StopIteration:
            stop.set()
            return None

    kp.scan = fake_scan  # type: ignore[method-assign]
    return list(kp.keys(stop=stop))


def test_keys_emits_once_per_press_with_release_between():
    kp = Keypad(gpio=FakeGPIO(), debounce=0, scan_interval=0)
    # press-hold-hold, release, press again → two distinct emissions
    out = _run_keys(kp, [None, "5", "5", "5", None, "5"])
    assert out == ["5", "5"]


def test_keys_held_key_does_not_repeat():
    kp = Keypad(gpio=FakeGPIO(), debounce=0, scan_interval=0)
    out = _run_keys(kp, ["7", "7", "7", "7"])
    assert out == ["7"]


def test_keys_debounce_rejects_too_brief_press(monkeypatch):
    clock = {"t": 0.0}
    monkeypatch.setattr(keypad.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(keypad.time, "sleep", lambda _s: None)

    kp = Keypad(gpio=FakeGPIO(), debounce=0.05, scan_interval=0)
    stop = threading.Event()
    # scan sees "5" at t=0, then gone at t=0.02 (< 0.05 debounce) → no emit
    script = iter([("5", 0.02), (None, 0.02)])

    def fake_scan():
        try:
            value, advance = next(script)
        except StopIteration:
            stop.set()
            return None
        clock["t"] += advance
        return value

    kp.scan = fake_scan  # type: ignore[method-assign]
    assert list(kp.keys(stop=stop)) == []


def test_keys_debounce_accepts_stable_press(monkeypatch):
    clock = {"t": 0.0}
    monkeypatch.setattr(keypad.time, "monotonic", lambda: clock["t"])
    monkeypatch.setattr(keypad.time, "sleep", lambda _s: None)

    kp = Keypad(gpio=FakeGPIO(), debounce=0.05, scan_interval=0)
    stop = threading.Event()
    script = iter([("5", 0.0), ("5", 0.06)])  # stable across > debounce

    def fake_scan():
        try:
            value, advance = next(script)
        except StopIteration:
            stop.set()
            return None
        clock["t"] += advance
        return value

    kp.scan = fake_scan  # type: ignore[method-assign]
    assert list(kp.keys(stop=stop)) == ["5"]
