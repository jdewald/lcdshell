"""The navigation key contract: which labels mean select/back/up/down.

Hosted apps compare key labels against this rather than reaching into a
host-specific config object, which is what lets MenuApp/ListApp ship here
without knowing what device they're running on.

Note `exit_key`: a device-wide "get me out" button (a phone's hangup key). Not
every device has one, so it is Optional and treated as an extra back key.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# Conventional labels an app accepts regardless of hardware binding, so a
# 3x4 DTMF pad with no soft keys can still drive a menu.
DEFAULT_SELECT = "#"
DEFAULT_BACK = "*"
DEFAULT_UP = "2"
DEFAULT_DOWN = "8"
DEFAULT_CLEAR = "*"


@dataclass(frozen=True)
class Keymap:
    """Which key labels mean select / back / up / down for hosted apps.

    Labels are whatever the input source emits (lcdshell never interprets them,
    it only compares). Defaults are the DTMF-pad fallbacks above so an app is
    usable on bare hardware; a device with soft keys passes its own.
    """

    select: str = DEFAULT_SELECT
    back: str = DEFAULT_BACK
    up: str = DEFAULT_UP
    down: str = DEFAULT_DOWN
    # Entry screens (a PIN, an account number) need a third action: wipe the
    # buffer. Scrolling screens ignore it. Defaults to the same label as `back`
    # because on a bare DTMF pad "*" is conventionally both.
    clear: str = DEFAULT_CLEAR
    # A device-wide "escape" (ccphone: the hangup key). Treated as back.
    exit_key: Optional[str] = None
    # Extra accepted aliases, so a soft-key device can also honor the DTMF
    # convention without the app writing set-union logic.
    also_select: frozenset[str] = field(default_factory=frozenset)
    also_back: frozenset[str] = field(default_factory=frozenset)
    also_clear: frozenset[str] = field(default_factory=frozenset)

    def is_select(self, label: str) -> bool:
        return label == self.select or label in self.also_select

    def is_back(self, label: str) -> bool:
        if label == self.back or label in self.also_back:
            return True
        return self.exit_key is not None and label == self.exit_key

    def is_clear(self, label: str) -> bool:
        return label == self.clear or label in self.also_clear

    def is_up(self, label: str) -> bool:
        return label == self.up

    def is_down(self, label: str) -> bool:
        return label == self.down


# A host builds its Keymap once at wiring time from whatever config it has:
#
#     Keymap(
#         select=cfg.softkey_ok or DEFAULT_SELECT,
#         back=cfg.softkey_back or DEFAULT_BACK,
#         up=cfg.scroll_up_key,
#         down=cfg.scroll_down_key,
#         exit_key=cfg.hangup_key,
#         also_select=frozenset({"#"}),
#         also_back=frozenset({"*"}),
#     )
