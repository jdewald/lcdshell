"""Tests for the Scroller index primitive (lcdshell/core/scroll.py)."""

from lcdshell.core.scroll import ARROW_DOWN, ARROW_UP, Scroller


def test_starts_at_top_with_no_above_and_more_below():
    s = Scroller(3)
    assert s.index == 0
    assert not s.has_above
    assert s.has_below


def test_down_advances_then_clamps_or_wraps():
    clamp = Scroller(3, wrap=False)
    clamp.down(); clamp.down()
    assert clamp.index == 2 and clamp.has_above and not clamp.has_below
    clamp.down()  # already at the bottom -> stays
    assert clamp.index == 2

    wrap = Scroller(3, wrap=True)
    wrap.down(); wrap.down(); wrap.down()  # 0->1->2->wrap to 0
    assert wrap.index == 0


def test_up_retreats_then_clamps_or_wraps():
    clamp = Scroller(3, wrap=False)
    clamp.up()  # already at the top -> stays
    assert clamp.index == 0

    wrap = Scroller(3, wrap=True)
    wrap.up()   # 0 -> wrap to 2 (bottom)
    assert wrap.index == 2 and wrap.has_above and not wrap.has_below


def test_middle_has_both_above_and_below():
    s = Scroller(3)
    s.down()
    assert s.index == 1 and s.has_above and s.has_below


def test_empty_is_inert():
    s = Scroller(0)
    s.up(); s.down()
    assert s.index == 0
    assert not s.has_above and not s.has_below


def test_single_item_has_no_arrows_and_does_not_move():
    s = Scroller(1)
    assert not s.has_above and not s.has_below
    s.down(); s.up()
    assert s.index == 0


def test_starting_index_is_clamped_into_range():
    assert Scroller(3, index=99).index == 2
    assert Scroller(3, index=-5).index == 0
    assert Scroller(0, index=4).index == 0


def test_arrow_glyph_codes_are_the_cgram_slots():
    # Apps render these characters; display.py loads the matching bitmaps into
    # CGRAM slots 0 and 1, so the codes must be chr(0)/chr(1).
    assert ARROW_UP == "\x00"
    assert ARROW_DOWN == "\x01"
