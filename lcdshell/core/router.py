"""The app shell: owns the devices and the single input loop.

`Shell` hosts a small registry of apps keyed by name, with one designated
**home** app that is always present. Exactly one app is active at a time; the
loop routes key presses, background events and ticks to it and only it.

Extracted from ccphone's `CCPhone`, which is now a thin wiring layer over this.
"""

from __future__ import annotations

import logging
import time
from typing import Callable, Optional

logger = logging.getLogger(__name__)

DEFAULT_HOME = "home"


class Shell:
    """Hardware shell: owns the devices and the single GPIO-owning input loop.

    All GPIO — keypad scan and display writes — happens on this one thread; a
    background event source (`InputHub`) may run on its own thread, but it must
    not touch GPIO. That single-owner rule is why no lock is needed here.

    The shell doesn't know what its apps do: it drains events and keypresses and
    hands each to the **active** app, then ticks it so the app can service its
    own background work and refresh the screen.

    **Guardrail (spine):** the home app is never modified by the router in a way
    that changes its behavior -- the router is a layer *above* it. A sibling app
    that raises is caught and logged, and the router falls back to home; a
    `switch_to()` naming an app that isn't registered just logs and does
    nothing. Either way, a broken or absent sibling app degrades to "the launch
    key does nothing," never to a broken home app.
    """

    def __init__(
        self,
        display,
        apps: dict,
        *,
        keypad=None,
        hub=None,
        home: str = DEFAULT_HOME,
        launch_key: str = "",
        launch_app: str = "",
        scan_interval: float = 0.02,
    ):
        if home not in apps:
            raise ValueError(f"apps must include a {home!r} (home) app")
        self.display = display
        self.apps = dict(apps)
        self.keypad = keypad
        self.hub = hub
        self.home = home
        # Optional host-level shortcut: while the home app is active, this key
        # opens `launch_app` instead of reaching the home app. Keeping it here
        # means the home app stays completely unaware of its siblings. An unset
        # launch_key can never match a real label, so this is inert by default.
        self.launch_key = launch_key
        self.launch_app = launch_app
        self.scan_interval = scan_interval

        self.active_name = home
        self.active = self.apps[home]
        # Forward-navigation breadcrumb: switch_to() pushes the app it left so
        # pop() can return there (a child -> BACK lands on the menu that
        # launched it, not all the way home). Empty == "at the home app."
        self._nav_stack: list[str] = []

    def run(self) -> None:
        if self.hub is not None:
            self.hub.start()
        self._safe_invoke(self.active, "start")
        while True:
            self.pump()
            time.sleep(self.scan_interval)

    def register(self, name: str, app) -> None:
        """Add an app after construction (e.g. one that needs the shell itself)."""
        self.apps[name] = app

    def switch_to(self, name: str) -> None:
        """Forward-navigate to `name`, entering it fresh and remembering where
        we came from.

        The current app is pushed onto the nav stack so a later `pop()` can
        re-reveal it -- this is what makes the menu -> child -> BACK path land
        back on the menu. The incoming app is entered **fresh**
        (`on_activate`). Unknown or absent app names are logged and ignored --
        the guardrail that lets a missing sibling degrade to "the launch key
        does nothing" rather than a crash -- and in that case nothing is pushed
        and the screen is untouched. Lifecycle-hook failures are caught the same
        way `_route` catches them, so a broken hook can't wedge the switch.
        """
        prev = self.active_name
        if self._activate(name, "on_activate"):
            self._nav_stack.append(prev)

    def pop(self) -> None:
        """An app has signalled it's done ('exit me'); pop it and RESUME the one
        beneath.

        The cooperative-loop equivalent of a function return: the active app
        (via its injected `exit_app`) tells the router it's finished, so the
        router removes it and re-reveals whoever launched it -- the home app if
        the stack is empty -- calling `on_resume` (not `on_activate`) so the
        revealed app repaints while keeping its state (e.g. a menu's cursor
        position). Apps own their own keys; a sibling maps its BACK key to this,
        but nothing here intercepts BACK globally. If the remembered app has
        gone missing, fall back to a fresh home app rather than stranding the
        user on the current screen.
        """
        target = self._nav_stack.pop() if self._nav_stack else self.home
        if not self._activate(target, "on_resume") and self.active_name != self.home:
            self._activate(self.home, "on_activate")

    def _activate(self, name: str, lifecycle: str) -> bool:
        """Deactivate the current app, blank the display, activate `name`, and
        call its `lifecycle` entry hook.

        Shared mechanism under `switch_to` (`lifecycle="on_activate"`, fresh
        entry) and `pop` (`lifecycle="on_resume"`, a return that keeps state);
        it does no nav-stack bookkeeping of its own. Returns False and changes
        nothing if `name` isn't registered.
        """
        target = self.apps.get(name)
        if target is None:
            logger.warning("activate(%r): no such app registered, ignoring", name)
            return False
        self._safe_invoke(self.active, "on_deactivate")
        self._clear_display()
        self.active = target
        self.active_name = name
        self._safe_invoke(self.active, lifecycle)
        return True

    def _recover_to_home(self) -> None:
        """Reset navigation to a FRESH home app (used when a sibling raises).

        Clears the nav stack too: recovery is an escape hatch, not a normal pop,
        so there's no breadcrumb worth keeping and no state worth resuming.
        """
        self._nav_stack.clear()
        self._activate(self.home, "on_activate")

    def _clear_display(self) -> None:
        """Blank the display on an app transition so the incoming app paints
        onto a clean slate. Each app also drops its own display cache on
        on_activate so it actually repaints after this clear. Guarded like the
        app hooks -- a display hiccup here must not wedge the switch."""
        clear = getattr(self.display, "clear", None)
        if clear is None:
            return
        try:
            clear()
        except Exception:
            logger.exception("display.clear() raised during app switch")

    def pump(self) -> None:
        """One loop pass: fan events and keypresses to the active app, then tick it.

        Background events arrive via the hub's queue (no GPIO); the keypad is
        polled here so all GPIO stays on this thread. Only the **active** app
        sees any of this -- `pump` never fans out to more than one app.
        """
        if self.hub is not None:
            event = self.hub.poll()
            if event is not None:
                self._route("on_event", event)

        if self.keypad is not None:
            key = self.keypad.poll()
            if key is not None:
                if self._is_launch_key(key):
                    self.switch_to(self.launch_app)
                else:
                    self._route("on_key", key)

        self._route("tick")

    def _is_launch_key(self, key: str) -> bool:
        return (
            self.active_name == self.home
            and bool(self.launch_key)
            and bool(self.launch_app)
            and key == self.launch_key
        )

    def _route(self, method_name: str, *args) -> None:
        """Dispatch to the active app; recover to home if it raises.

        This is the router half of the spine guardrail: a raising or misbehaving
        sibling app is logged and never allowed to propagate into the shell's
        loop, and control falls back to the home app so the device keeps working
        on the very next pass. If the home app itself is what raised, there's
        nowhere safer to fall back to, so it just stays active (logged, not
        crashed -- the loop keeps running).
        """
        failing_name = self.active_name
        ok = self._safe_invoke(self.active, method_name, *args)
        if not ok and failing_name != self.home:
            logger.warning(
                "recovering to %r after %s() failed in app %r",
                self.home, method_name, failing_name,
            )
            self._recover_to_home()

    @staticmethod
    def _safe_invoke(app, method_name: str, *args) -> bool:
        """Call `app.method_name(*args)`, swallowing any exception. Returns success."""
        method = getattr(app, method_name, None)
        if method is None:
            return True
        try:
            method(*args)
            return True
        except Exception:
            logger.exception("%s.%s() raised", type(app).__name__, method_name)
            return False
