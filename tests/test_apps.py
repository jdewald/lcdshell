"""Tests for the app bases (lcdshell/apps/).

The behaviors worth protecting are the ones the originals got wrong on
hardware: repainting after the router blanks the screen, and menus wrapping
while logs clamp.
"""

import pytest

from lcdshell.apps import ListApp, LiveListApp, MenuApp, MenuItem
from lcdshell.core import Keymap
from lcdshell.core.scroll import ARROW_DOWN, ARROW_UP
from lcdshell.hal import RecordingDisplay

KM = Keymap(select="A", back="C", up="2", down="8", exit_key="NC")

ITEMS = (MenuItem("FIRST", "one"), MenuItem("SECOND", "two"), MenuItem("THIRD", "three"))
ROWS = [("R1", "v1"), ("R2", "v2"), ("R3", "v3")]


def menu(**kw):
    display = RecordingDisplay()
    return MenuApp(display, KM, ITEMS, **kw), display


def listapp(rows=ROWS, **kw):
    display = RecordingDisplay()
    return ListApp(display, KM, rows, **kw), display


# -- the repaint bug ------------------------------------------------------

def test_reentry_repaints_even_though_content_is_unchanged():
    """The router blanks the LCD on a transition, so the change-guard's memory
    is stale. Without dropping it the identical write is suppressed and the
    screen stays dead -- the original's "can't get back into the menu" latch."""
    app, display = menu()
    app.on_activate()
    frames_before = len(display.frames)
    app.on_activate()          # same content, fresh entry
    assert len(display.frames) > frames_before


def test_resume_also_repaints():
    app, display = menu()
    app.on_activate()
    before = len(display.frames)
    app.on_resume()
    assert len(display.frames) > before


def test_unchanged_content_within_a_screen_is_not_repainted():
    """The change-guard still has to work -- no needless bus traffic."""
    app, display = menu()
    app.on_activate()
    before = len(display.frames)
    app.render()
    app.render()
    assert len(display.frames) == before


# -- scrolling semantics --------------------------------------------------

def test_menu_wraps_past_both_ends():
    app, display = menu()
    app.on_activate()
    app.on_key("2")                       # up from the first item
    assert "THIRD" in display.last[0]
    app.on_key("8")
    assert "FIRST" in display.last[0]


def test_list_clamps_rather_than_wrapping():
    app, display = listapp()
    app.on_activate()
    for _ in range(5):
        app.on_key("8")
    assert display.last[0].startswith("R3")
    for _ in range(5):
        app.on_key("2")
    assert display.last[0].startswith("R1")


def test_arrows_reflect_position():
    app, display = listapp()
    app.on_activate()
    top = display.last[0]
    assert ARROW_UP not in top and ARROW_DOWN in top, "first row: only down"
    app.on_key("8")
    mid = display.last[0]
    assert ARROW_UP in mid and ARROW_DOWN in mid, "middle row: both"
    app.on_key("8")
    end = display.last[0]
    assert ARROW_UP in end and ARROW_DOWN not in end, "last row: only up"


def test_single_row_gets_full_width_and_no_arrows():
    display = RecordingDisplay()
    app = ListApp(display, KM, [("ONLY", "one")])
    app.on_activate()
    assert ARROW_UP not in display.last[0]
    assert ARROW_DOWN not in display.last[0]


def test_empty_list_is_inert_and_says_so():
    display = RecordingDisplay()
    app = ListApp(display, KM, [])
    app.on_activate()
    assert "(empty)" in display.last[1]
    app.on_key("8")        # must not raise or move
    app.on_key("2")
    assert "(empty)" in display.last[1]


def test_rows_are_clipped_to_the_panel_width():
    display = RecordingDisplay(cols=20)
    app = ListApp(display, KM, [("X" * 40, "Y" * 40)])
    app.on_activate()
    assert len(display.last[0]) <= 20
    assert len(display.last[1]) <= 20


# -- selection and exit ---------------------------------------------------

def test_select_switches_to_the_target_app():
    targets = []
    app, _ = menu(switch_to=targets.append)
    app.on_activate()
    app.on_key("8")
    app.on_key("A")
    assert targets == ["two"]


def test_select_without_a_switch_handler_is_a_noop():
    app, _ = menu()
    app.on_activate()
    app.on_key("A")        # must not raise


def test_back_exits_the_app():
    exits = []
    app, _ = menu(exit_app=lambda: exits.append(True))
    app.on_activate()
    app.on_key("C")
    assert exits == [True]


def test_device_exit_key_also_exits():
    exits = []
    app, _ = menu(exit_app=lambda: exits.append(True))
    app.on_activate()
    app.on_key("NC")
    assert exits == [True]


def test_exit_without_a_handler_is_a_noop():
    app, _ = menu()
    app.on_activate()
    app.on_key("C")        # must not raise


def test_empty_menu_select_is_safe():
    display = RecordingDisplay()
    app = MenuApp(display, KM, [], switch_to=lambda n: pytest.fail("nothing to select"))
    app.on_activate()
    app.on_key("A")


# -- mutation -------------------------------------------------------------

def test_set_items_repoints_the_scroller():
    app, display = menu()
    app.on_activate()
    app.set_items([MenuItem("ONLY", "x")])
    app.render()
    assert "ONLY" in display.last[0]
    app.on_key("8")
    assert "ONLY" in display.last[0], "a one-item menu has nowhere to go"


def test_set_rows_keeps_position_when_it_still_exists():
    app, display = listapp()
    app.on_activate()
    app.on_key("8")
    app.set_rows([("A1", "x"), ("B2", "y"), ("C3", "z")])
    app.render()
    assert display.last[0].startswith("B2")


# -- live rows ------------------------------------------------------------

def test_live_list_recomputes_rows_on_tick():
    class Live(LiveListApp):
        def __init__(self, display):
            self.counter = 0
            super().__init__(display, KM, [("start", "")])

        def rows(self):
            return [(f"count {self.counter}", "live")]

    display = RecordingDisplay()
    app = Live(display)
    app.on_activate()
    app.counter = 7
    app.tick()
    assert "count 7" in display.last[0]


def test_live_list_handles_a_shrinking_row_count():
    class Shrinking(LiveListApp):
        def __init__(self, display):
            self.n = 3
            super().__init__(display, KM, [("a", ""), ("b", ""), ("c", "")])

        def rows(self):
            return [(f"row{i}", "") for i in range(self.n)]

    display = RecordingDisplay()
    app = Shrinking(display)
    app.on_activate()
    app.on_key("8")
    app.on_key("8")        # at the last row
    app.n = 1              # rows vanish underneath the cursor
    app.tick()             # must not raise or render a stale index
    assert "row0" in display.last[0]


# -- RecordApp (both lines are content) -----------------------------------

def record(rows=None, **kw):
    from lcdshell.apps import RecordApp

    display = RecordingDisplay()
    app = RecordApp(display, KM, rows if rows is not None else ROWS, **kw)
    return app, display


def test_record_puts_one_arrow_on_each_line():
    """The layout that distinguishes RecordApp from MenuApp: no spare line for
    soft-keys, so the arrows form a scrollbar down the right edge."""
    app, display = record()
    app.on_activate()
    top, bottom = display.last
    assert top.endswith(" "), "first row has nothing above"
    assert bottom.endswith(ARROW_DOWN)
    app.on_key("8")
    top, bottom = display.last
    assert top.endswith(ARROW_UP)
    assert bottom.endswith(ARROW_DOWN)
    app.on_key("8")
    top, bottom = display.last
    assert top.endswith(ARROW_UP)
    assert bottom.endswith(" "), "last row has nothing below"


def test_record_numbers_rows_by_default():
    app, display = record()
    app.on_activate()
    assert display.last[0].startswith("1/3 R1")


def test_record_numbering_can_be_turned_off():
    from lcdshell.apps import RecordApp

    class Unnumbered(RecordApp):
        numbered = False

    display = RecordingDisplay()
    app = Unnumbered(display, KM, ROWS)
    app.on_activate()
    assert display.last[0].startswith("R1")


def test_record_lines_fit_the_panel_exactly():
    """Every line must be exactly `cols` wide: content padded, then the arrow."""
    app, display = record([("N" * 40, "V" * 40)])
    app.on_activate()
    top, bottom = display.last
    assert len(top) == 20
    assert len(bottom) == 20


def test_record_rows_recompute_while_the_screen_is_open():
    from lcdshell.apps import RecordApp

    class Live(RecordApp):
        def __init__(self, display):
            self.value = "DOWN"
            super().__init__(display, KM, [("LINK", "DOWN")])

        def rows(self):
            return [("LINK", self.value)]

    display = RecordingDisplay()
    app = Live(display)
    app.on_activate()
    app.value = "UP"
    app.tick()
    assert display.last[1].startswith("UP")


def test_record_tolerates_non_string_values():
    app, display = record([("COUNT", 42)])
    app.on_activate()
    assert display.last[1].startswith("42")
