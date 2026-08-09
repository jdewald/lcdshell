"""lcdshell -- a small app shell for character LCDs.

One active app at a time, a nav stack, and a crash-to-home guardrail, over a
2-line display and a matrix keypad.

    from lcdshell import Shell, Keymap, Scroller
    from lcdshell.hal import Keypad, NullDisplay
"""

from .core import (
    App,
    Display,
    Keymap,
    Scroller,
    Shell,
)

__version__ = "0.1.0"
__all__ = ["Shell", "App", "Display", "Keymap", "Scroller"]
