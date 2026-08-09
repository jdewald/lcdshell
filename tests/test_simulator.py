"""Tests for the simulator's pure parts (lcdshell/simulator/core.py).

The curses UI isn't tested; key translation and glyph sanitizing are, because
they're where a wrong answer silently misrepresents the hardware.
"""

import curses

from lcdshell.core import Keymap
from lcdshell.core.scroll import ARROW_DOWN, ARROW_UP
from lcdshell.simulator import (
    Action,
    CaptureDisplay,
    SimHub,
    SimKeypad,
    sanitize,
    translate_key,
)

KM = Keymap(select="A", back="C", up="UP", down="DOWN")


# -- key translation ------------------------------------------------------

def test_digits_and_dtmf_symbols_pass_through():
    for ch in "0123456789*#":
        action = translate_key(ord(ch), KM)
        assert action == Action("key", ch)


def test_arrow_keys_map_through_the_keymap():
    assert translate_key(curses.KEY_UP, KM) == Action("key", "UP")
    assert translate_key(curses.KEY_DOWN, KM) == Action("key", "DOWN")


def test_quit_is_recognized_in_either_case():
    assert translate_key(ord("q"), KM).kind == "quit"
    assert translate_key(ord("Q"), KM).kind == "quit"


def test_unmapped_keys_are_ignored():
    assert translate_key(ord("z"), KM) is None
    assert translate_key(curses.KEY_F1, KM) is None
    assert translate_key(-1, KM) is None


def test_extras_add_host_specific_bindings():
    extras = {ord("\n"): Action("swipe"), ord("f"): Action("funds")}
    assert translate_key(ord("\n"), KM, extras) == Action("swipe")
    assert translate_key(ord("f"), KM, extras) == Action("funds")


def test_extras_take_precedence_over_builtins():
    """A host must be able to reclaim a key the default map already uses."""
    extras = {ord("q"): Action("key", "Q-AS-KEY")}
    assert translate_key(ord("q"), KM, extras) == Action("key", "Q-AS-KEY")


def test_out_of_range_keycodes_do_not_crash():
    assert translate_key(0x110000, KM) is None


# -- sanitizing -----------------------------------------------------------

def test_cgram_arrows_become_printable_stand_ins():
    """Slots 0/1 are chr(0)/chr(1); unsubstituted they'd render as '?'."""
    out = sanitize(f"MENU{ARROW_UP}{ARROW_DOWN}")
    assert "↑" in out and "↓" in out
    assert "?" not in out


def test_rom_left_right_arrows_are_substituted():
    """0x7F is DEL and 0x7E is '~' in a terminal -- neither shows the glyph."""
    out = sanitize("\x7f\x7e")
    assert out.startswith("←→")


def test_other_control_chars_become_question_marks():
    assert sanitize("A\x07B")[:3] == "A?B"


def test_output_is_padded_and_clipped_to_the_panel_width():
    assert len(sanitize("short")) == 20
    assert len(sanitize("X" * 50)) == 20
    assert len(sanitize("hello", cols=8)) == 8


# -- fake devices ---------------------------------------------------------

def test_capture_display_notifies_on_every_change():
    """The callback is what makes transient frames visible mid-sleep."""
    seen = []
    display = CaptureDisplay(on_change=lambda: seen.append((display.top, display.bottom)))
    display.message("one", "two")
    display.clear()
    assert seen == [("one", "two"), ("", "")]


def test_sim_keypad_drains_one_key_per_poll():
    keypad = SimKeypad()
    keypad.push("1")
    keypad.push("2")
    assert [keypad.poll(), keypad.poll(), keypad.poll()] == ["1", "2", None]


def test_sim_hub_matches_the_input_hub_contract():
    hub = SimHub()
    hub.start()
    assert hub.poll() is None
    event = object()
    hub.push(event)
    assert hub.poll() is event
    assert hub.poll() is None


# -- the bundled demo -----------------------------------------------------

def test_demo_device_boots_and_navigates():
    """`python -m lcdshell.simulator` must actually work on a fresh install."""
    from lcdshell.simulator.demo import build

    display = CaptureDisplay()
    shell = build(display)
    shell.active.on_activate()
    assert "LCDSHELL" in display.top

    shell.switch_to("menu")
    assert "COUNTER" in display.top

    shell.switch_to("counter")
    shell.active.on_key("5")
    shell.active.on_key("3")
    assert "TOTAL 8" in display.top

    shell.active.on_key("C")
    assert shell.active_name == "menu"
