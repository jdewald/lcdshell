"""A tiny three-app device, so a fresh install has something to run.

    python -m lcdshell.simulator

Not a showcase -- a smoke test you can see. It's also the shortest complete
example of the API: a home app, a menu that launches siblings, a scrolling list,
and the router wiring them together. Real devices built on lcdshell look like
this, just longer.
"""

from __future__ import annotations

import curses
import locale

from ..apps import ListApp, MenuApp, MenuItem
from ..core import Keymap, Shell
from .core import Action, CaptureDisplay, LcdPanel, SimKeypad, translate_key

KEYMAP = Keymap(select="A", back="C", up="2", down="8")

LEGEND = [
    "KEYS  0-9 * #  keypad    a=OK/select   c=BACK   arrows=scroll",
    "SIM   q=quit",
    "",
    "Try: a -> opens the menu.  Pick COUNTER or ABOUT with the arrows, a to enter.",
    "     In COUNTER, any digit adds to the tally.  c goes back.",
]


class CounterApp:
    """The minimum viable app: react to keys, paint two lines.

    Note what it does NOT implement -- on_swipe, on_event, start. The router
    skips hooks an app doesn't define, so this is genuinely all you need.
    """

    def __init__(self, display, keymap, exit_app=None):
        self.display = display
        self.keymap = keymap
        self._exit = exit_app
        self.total = 0

    def on_activate(self) -> None:
        self.total = 0
        self.render()

    def on_resume(self) -> None:
        self.render()

    def on_key(self, label: str) -> None:
        if self.keymap.is_back(label):
            if self._exit:
                self._exit()
            return
        if label.isdigit():
            self.total += int(label)
            self.render()

    def tick(self) -> None:
        pass

    def render(self) -> None:
        self.display.message(f"TOTAL {self.total}".ljust(20), "digits add, c=back")


class HomeApp:
    """The home app: says hello, and hands off to the menu via the launch key.

    It knows nothing about the menu -- the router intercepts the launch key
    while home is active. That's the point: siblings can be added without home
    ever learning they exist.
    """

    def __init__(self, display):
        self.display = display

    def on_activate(self) -> None:
        self.render()

    on_resume = on_activate

    def on_key(self, label: str) -> None:
        self.render()

    def tick(self) -> None:
        pass

    def render(self) -> None:
        self.display.message("LCDSHELL DEMO", "press a for menu")


def build(display) -> Shell:
    """Wire the demo device. This function is the API tour."""
    shell = Shell(
        display,
        {"home": HomeApp(display)},
        home="home",
        launch_key="A",       # while home is active, 'a' opens the menu
        launch_app="menu",
    )
    shell.register("counter", CounterApp(display, KEYMAP, exit_app=shell.pop))
    shell.register("about", ListApp(
        display, KEYMAP,
        rows=[
            ("LCDSHELL", "v0.1.0"),
            ("ROUTER", "one active app"),
            ("NAV", "stack + crash-home"),
            ("DISPLAY", "20x2 character"),
        ],
        exit_app=shell.pop,
    ))
    shell.register("menu", MenuApp(
        display, KEYMAP,
        [MenuItem("COUNTER", "counter"), MenuItem("ABOUT", "about")],
        switch_to=shell.switch_to,
        exit_app=shell.pop,
    ))
    return shell


def run(stdscr) -> None:
    curses.curs_set(0)
    stdscr.timeout(50)

    panel_holder = {}
    display = CaptureDisplay(on_change=lambda: panel_holder["panel"].draw())
    panel_holder["panel"] = LcdPanel(stdscr, display)
    panel = panel_holder["panel"]

    shell = build(display)
    keypad = SimKeypad()
    shell.keypad = keypad
    shell.active.on_activate()

    while True:
        ch = stdscr.getch()
        if ch != -1:
            action = translate_key(ch, KEYMAP, extras={
                ord("a"): Action("key", "A"),
                ord("c"): Action("key", "C"),
            })
            if action is not None:
                if action.kind == "quit":
                    return
                if action.kind == "key":
                    keypad.push(action.label)

        shell.pump()
        panel.draw()
        panel.safe_addstr(0, 2, "lcdshell demo  (20x2 LCD preview)", curses.A_BOLD)
        panel.safe_addstr(7, 4, f"active app: {shell.active_name}".ljust(60))
        for i, line in enumerate(LEGEND):
            panel.safe_addstr(9 + i, 4, line.ljust(72))
        stdscr.refresh()


def main() -> None:
    locale.setlocale(locale.LC_ALL, "")
    curses.wrapper(run)


if __name__ == "__main__":
    main()
