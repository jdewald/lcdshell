"""Tests for the app router (lcdshell/core/router.py).

The router's whole value is what it does when things go wrong, so most of these
try to break it: apps that raise, apps that don't exist, hooks that are missing.
"""

import pytest

from lcdshell.core import Shell
from lcdshell.hal import RecordingDisplay


class Spy:
    """Records every lifecycle hook it receives."""

    def __init__(self, name="spy"):
        self.name = name
        self.log = []

    def start(self):
        self.log.append("start")

    def on_activate(self):
        self.log.append("on_activate")

    def on_resume(self):
        self.log.append("on_resume")

    def on_deactivate(self):
        self.log.append("on_deactivate")

    def on_key(self, label):
        self.log.append(f"key:{label}")

    def on_event(self, event):
        self.log.append(f"event:{event}")

    def tick(self):
        pass


class Minimal:
    """An app implementing ONLY on_key -- the router must tolerate the rest."""

    def __init__(self):
        self.keys = []

    def on_key(self, label):
        self.keys.append(label)


class Exploding:
    def __init__(self, fail_on="on_key"):
        self.fail_on = fail_on

    def on_activate(self):
        if self.fail_on == "on_activate":
            raise RuntimeError("boom in on_activate")

    def on_key(self, label):
        if self.fail_on == "on_key":
            raise RuntimeError("boom in on_key")

    def tick(self):
        if self.fail_on == "tick":
            raise RuntimeError("boom in tick")


class FakeKeypad:
    def __init__(self, keys=None):
        self._keys = list(keys or [])
        self.scan_interval = 0.0

    def poll(self):
        return self._keys.pop(0) if self._keys else None


class FakeHub:
    def __init__(self, events=None):
        self._events = list(events or [])
        self.started = False

    def start(self):
        self.started = True

    def poll(self):
        return self._events.pop(0) if self._events else None


def build(apps=None, **kw):
    display = RecordingDisplay()
    apps = apps or {"home": Spy("home")}
    return Shell(display, apps, **kw), display


# -- construction ---------------------------------------------------------

def test_home_app_is_required():
    with pytest.raises(ValueError, match="home"):
        Shell(RecordingDisplay(), {"other": Spy()})


def test_custom_home_name_is_honored():
    shell, _ = build({"dialer": Spy()}, home="dialer")
    assert shell.active_name == "dialer"


# -- navigation -----------------------------------------------------------

def test_switch_to_activates_fresh_and_deactivates_outgoing():
    home, child = Spy("home"), Spy("child")
    shell, _ = build({"home": home, "child": child})
    shell.switch_to("child")
    assert home.log == ["on_deactivate"]
    assert child.log == ["on_activate"]
    assert shell.active_name == "child"


def test_pop_resumes_rather_than_reactivating():
    """The distinction that makes BACK return you where you were."""
    home, child = Spy("home"), Spy("child")
    shell, _ = build({"home": home, "child": child})
    shell.switch_to("child")
    home.log.clear()
    shell.pop()
    assert home.log == ["on_resume"], "pop must resume, not re-activate"
    assert shell.active_name == "home"


def test_nav_stack_returns_through_the_launcher_not_home():
    home, menu, leaf = Spy("home"), Spy("menu"), Spy("leaf")
    shell, _ = build({"home": home, "menu": menu, "leaf": leaf})
    shell.switch_to("menu")
    shell.switch_to("leaf")
    shell.pop()
    assert shell.active_name == "menu", "should land on the launcher, not home"
    shell.pop()
    assert shell.active_name == "home"


def test_pop_at_home_stays_home():
    shell, _ = build()
    shell.pop()
    assert shell.active_name == "home"


def test_display_is_cleared_on_every_transition():
    shell, display = build({"home": Spy(), "child": Spy()})
    shell.switch_to("child")
    assert display.clears == 1
    shell.pop()
    assert display.clears == 2


# -- guardrails -----------------------------------------------------------

def test_switch_to_unknown_app_is_a_noop_not_a_crash():
    home = Spy("home")
    shell, display = build({"home": home})
    shell.switch_to("nope")
    assert shell.active_name == "home"
    assert home.log == [], "the current app must not be disturbed"
    assert display.clears == 0, "screen must be untouched"


def test_unknown_app_is_not_pushed_onto_the_nav_stack():
    """A failed switch that still pushed would make the next pop go backwards."""
    shell, _ = build({"home": Spy(), "child": Spy()})
    shell.switch_to("nope")
    shell.switch_to("child")
    shell.pop()
    assert shell.active_name == "home"


def test_raising_sibling_recovers_to_home():
    shell, _ = build({"home": Spy("home"), "bad": Exploding("on_key")})
    shell.switch_to("bad")
    shell._route("on_key", "5")
    assert shell.active_name == "home"


def test_recovery_clears_the_nav_stack():
    """Recovery is an escape hatch, not a pop -- no breadcrumbs survive it."""
    shell, _ = build({"home": Spy(), "menu": Spy(), "bad": Exploding("on_key")})
    shell.switch_to("menu")
    shell.switch_to("bad")
    shell._route("on_key", "5")
    assert shell.active_name == "home"
    shell.pop()
    assert shell.active_name == "home", "stale breadcrumb resurfaced"


def test_raising_home_app_stays_active_and_loop_survives():
    """There is nowhere safer to fall back to, so it must not thrash."""
    shell, _ = build({"home": Exploding("tick")})
    shell.pump()   # must not raise
    assert shell.active_name == "home"


def test_raising_lifecycle_hook_does_not_wedge_the_switch():
    shell, _ = build({"home": Spy(), "bad": Exploding("on_activate")})
    shell.switch_to("bad")
    assert shell.active_name == "bad", "switch completed despite the bad hook"


def test_app_missing_optional_hooks_is_tolerated():
    minimal = Minimal()
    shell, _ = build({"home": Spy(), "min": minimal})
    shell.switch_to("min")     # no on_activate defined
    shell._route("on_key", "7")
    shell._route("tick")       # no tick defined
    assert minimal.keys == ["7"]


def test_display_clear_failure_does_not_wedge_the_switch():
    class BadDisplay(RecordingDisplay):
        def clear(self):
            raise RuntimeError("bus error")

    shell = Shell(BadDisplay(), {"home": Spy(), "child": Spy()})
    shell.switch_to("child")
    assert shell.active_name == "child"


# -- the loop -------------------------------------------------------------

def test_pump_routes_keys_and_events_to_the_active_app_only():
    home, child = Spy("home"), Spy("child")
    shell, _ = build(
        {"home": home, "child": child},
        keypad=FakeKeypad(["1"]),
        hub=FakeHub(["swipe-a"]),
    )
    shell.switch_to("child")
    child.log.clear()
    shell.pump()
    assert child.log == ["event:swipe-a", "key:1"]
    assert home.log == ["on_deactivate"], "inactive app must see nothing"


def test_launch_key_opens_the_launch_app_only_from_home():
    home, menu = Spy("home"), Spy("menu")
    shell, _ = build(
        {"home": home, "menu": menu, "other": Spy()},
        keypad=FakeKeypad(["A"]),
        launch_key="A", launch_app="menu",
    )
    shell.pump()
    assert shell.active_name == "menu"
    # from a non-home app the same key is just a key
    shell.switch_to("other")
    shell.keypad = FakeKeypad(["A"])
    shell.pump()
    assert shell.active_name == "other"


def test_unset_launch_key_never_matches():
    home = Spy("home")
    shell, _ = build({"home": home, "menu": Spy()}, keypad=FakeKeypad([""]))
    shell.pump()
    assert shell.active_name == "home"


def test_launch_app_that_is_not_registered_degrades_to_nothing():
    """The documented failure mode: a missing sibling makes the key inert."""
    shell, _ = build(
        {"home": Spy()}, keypad=FakeKeypad(["A"]),
        launch_key="A", launch_app="menu",   # never registered
    )
    shell.pump()
    assert shell.active_name == "home"


def test_pump_without_keypad_or_hub_just_ticks():
    home = Spy("home")
    shell, _ = build({"home": home})
    shell.pump()   # must not raise on missing devices
