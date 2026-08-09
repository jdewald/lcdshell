"""What the shell hands to whichever app is active."""

from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class App(Protocol):
    """The contract a hosted app satisfies.

    The lifecycle hooks the router calls:

    * `on_activate` -- entered **fresh** (forward navigation via `switch_to`);
      reset any transient entry-state (a menu's cursor, a half-typed buffer),
      then paint.
    * `on_resume` -- **re-revealed** after the app above it popped (`pop`);
      repaint but *keep* state, so BACK-ing out of a child returns you exactly
      where you were.
    * `on_deactivate` -- about to be replaced (either direction).

    An app that has no transient state can point `on_resume` at `on_activate`;
    an app that doesn't care about entry/exit at all just implements them as a
    pass. Every hook is optional at runtime -- the router skips what an app
    doesn't define -- so a minimal app is really just `on_key` and `tick`.
    """

    def start(self) -> None: ...
    def on_key(self, label: str) -> None: ...
    def on_event(self, event: object) -> None: ...
    def tick(self) -> None: ...
    def on_activate(self) -> None: ...
    def on_resume(self) -> None: ...
    def on_deactivate(self) -> None: ...


@runtime_checkable
class Display(Protocol):
    """A small character display, addressed as whole lines.

    `message(top, bottom)` is the one method apps actually use: it overwrites
    each line in place, padded to the panel width, so stale characters are
    covered without ever blanking the screen (blanking reads as flicker on a
    slow bus). `clear` is the router's business, at app transitions.
    """

    def message(self, top: str, bottom: str = "") -> None: ...
    def clear(self) -> None: ...
