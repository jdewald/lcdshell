"""Ready-made app bases: a menu, a scrolling list, and their shared plumbing."""

from .base import ScrollApp
from .listapp import ListApp, LiveListApp
from .menu import MenuApp, MenuItem, SOFT_KEY_LABELS
from .record import RecordApp

__all__ = [
    "ScrollApp", "MenuApp", "MenuItem", "SOFT_KEY_LABELS",
    "ListApp", "LiveListApp", "RecordApp",
]
