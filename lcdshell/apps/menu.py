"""A scrollable, one-item-at-a-time menu that launches other apps."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Callable, Optional, Sequence

from ..core.keymap import Keymap
from .base import ScrollApp

logger = logging.getLogger(__name__)

SOFT_KEY_LABELS = "OK      CLR     BACK"


@dataclass(frozen=True)
class MenuItem:
    label: str
    target: str  # app name to switch_to() on select


class MenuApp(ScrollApp):
    """A list of (label, target) items; select switches to the target app.

    Wraps past the ends, because a menu should cycle. Line 2 carries soft-key
    hints by default; pass `hint=""` for a bare menu.
    """

    title = "MENU"
    wrap = True

    def __init__(
        self,
        display,
        keymap: Keymap,
        items: Sequence[MenuItem] = (),
        *,
        switch_to: Optional[Callable[[str], None]] = None,
        exit_app: Optional[Callable[[], None]] = None,
        hint: str = SOFT_KEY_LABELS,
        cols: int = 20,
    ):
        self.items = list(items)
        self.hint = hint
        super().__init__(
            display, keymap, count=len(self.items), exit_app=exit_app, cols=cols
        )
        self._switch_to = switch_to

    def render_row(self, index: int) -> tuple[str, str]:
        return (self.with_arrows(self.items[index].label), self.hint)

    def empty_message(self) -> tuple[str, str]:
        return (self.title, "(empty)")

    def on_select(self) -> None:
        if not self.items or self._switch_to is None:
            return
        item = self.items[self.index]
        logger.info("menu: selected %r -> %r", item.label, item.target)
        self._switch_to(item.target)

    def set_items(self, items: Sequence[MenuItem]) -> None:
        self.items = list(items)
        self.set_count(len(self.items))
