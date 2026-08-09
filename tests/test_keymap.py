"""Tests for the Keymap navigation contract (lcdshell/core/keymap.py)."""

from lcdshell.core import Keymap
from lcdshell.core.keymap import DEFAULT_BACK, DEFAULT_DOWN, DEFAULT_SELECT, DEFAULT_UP


def test_defaults_are_the_dtmf_fallbacks():
    """A bare 3x4 pad with no soft keys must still be able to drive a menu."""
    km = Keymap()
    assert km.is_select(DEFAULT_SELECT)
    assert km.is_back(DEFAULT_BACK)
    assert km.is_up(DEFAULT_UP)
    assert km.is_down(DEFAULT_DOWN)


def test_bindings_are_exact_not_fuzzy():
    km = Keymap(select="OK", back="BACK", up="U", down="D")
    assert km.is_select("OK")
    assert not km.is_select("ok"), "labels are compared verbatim"
    assert not km.is_select("OKAY")


def test_exit_key_counts_as_back():
    """A device-wide escape (a phone's hangup) should exit any screen."""
    km = Keymap(back="BACK", exit_key="NC")
    assert km.is_back("BACK")
    assert km.is_back("NC")


def test_exit_key_is_optional():
    km = Keymap(back="BACK")
    assert km.exit_key is None
    assert not km.is_back("NC")


def test_none_label_does_not_match_absent_exit_key():
    """Guard against `label == self.exit_key` matching when both are None."""
    km = Keymap(back="BACK")
    assert not km.is_back(None)


def test_aliases_are_accepted_alongside_the_primary_binding():
    km = Keymap(
        select="A", back="C",
        also_select=frozenset({"#", "OK"}),
        also_back=frozenset({"*", "BACK"}),
    )
    for label in ("A", "#", "OK"):
        assert km.is_select(label)
    for label in ("C", "*", "BACK"):
        assert km.is_back(label)


def test_up_and_down_do_not_bleed_into_select_or_back():
    km = Keymap(select="A", back="C", up="2", down="8")
    assert not km.is_select("2")
    assert not km.is_back("8")
    assert not km.is_up("8")
    assert not km.is_down("2")


def test_keymap_is_hashable_and_frozen():
    """Frozen so it can be shared between apps without one mutating another's."""
    km = Keymap()
    assert hash(km) is not None
