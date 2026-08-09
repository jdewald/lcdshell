"""Background event source feeding a queue the main loop can poll.

Some inputs can't be polled: they block until something happens (an evdev read,
a socket recv). Those run on a daemon thread here and hand their results to the
main loop as opaque events, so the loop never blocks and the single-GPIO-owner
rule is preserved -- a producer must not touch GPIO.

The hub doesn't know what an event *is*. Whatever your producer yields is what
the active app receives in `on_event`. ccphone's producer yields magstripe
swipes; yours might yield RFID reads or serial frames.
"""

from __future__ import annotations

import logging
import queue
import threading
from typing import Any, Callable, Iterable, Optional

logger = logging.getLogger(__name__)


class InputHub:
    """Run a blocking producer on a daemon thread; hand out events via poll.

    `producer` is either an object with a `.events()` method or a zero-arg
    callable; either way it returns an iterable that blocks between items. Each
    item yielded is delivered verbatim to the active app.
    """

    def __init__(self, producer: Any, *, name: str = "input"):
        self.producer = producer
        self.name = name
        self.events: "queue.Queue" = queue.Queue()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._pump, name=self.name, daemon=True)
        self._thread.start()

    def poll(self) -> Optional[Any]:
        """Return a pending event without blocking, or None."""
        try:
            return self.events.get_nowait()
        except queue.Empty:
            return None

    def stop(self) -> None:
        self._stop.set()

    def _iter_source(self) -> Iterable:
        source = getattr(self.producer, "events", None)
        if source is None and callable(self.producer):
            source = self.producer
        if source is None:
            raise TypeError(
                f"producer {self.producer!r} has no .events() and isn't callable"
            )
        return source()

    def _pump(self) -> None:
        try:
            for event in self._iter_source():
                if self._stop.is_set():
                    break
                self.events.put(event)
        except Exception:                       # keep a producer crash from being silent
            logger.exception("input producer %r stopped", self.name)
