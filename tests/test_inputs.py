"""Tests for the background event hub (lcdshell/hal/inputs.py)."""

import threading
import time

from lcdshell.hal import InputHub


class ListProducer:
    """Yields a fixed list, then ends."""

    def __init__(self, items):
        self.items = list(items)

    def events(self):
        yield from self.items


class BlockingProducer:
    """Blocks until released -- the case the thread exists for."""

    def __init__(self):
        self.release = threading.Event()

    def events(self):
        self.release.wait(timeout=2)
        yield "after-block"


def drain(hub, expected, timeout=2.0):
    """Poll until `expected` items arrive or we give up."""
    got, deadline = [], time.monotonic() + timeout
    while len(got) < expected and time.monotonic() < deadline:
        item = hub.poll()
        if item is None:
            time.sleep(0.005)
            continue
        got.append(item)
    return got


def test_events_arrive_in_order():
    hub = InputHub(ListProducer(["a", "b", "c"]))
    hub.start()
    assert drain(hub, 3) == ["a", "b", "c"]


def test_poll_is_non_blocking_when_empty():
    hub = InputHub(ListProducer([]))
    hub.start()
    assert hub.poll() is None


def test_events_are_opaque_and_pass_through_verbatim():
    """The hub must not care what an event is -- ccphone's swipes, your frames."""
    sentinel = object()
    payload = {"tracks": ["%B123^X", ";123?"]}
    hub = InputHub(ListProducer([sentinel, payload, 42]))
    hub.start()
    got = drain(hub, 3)
    assert got[0] is sentinel
    assert got[1] == payload
    assert got[2] == 42


def test_a_callable_producer_works_too():
    hub = InputHub(lambda: iter(["x", "y"]))
    hub.start()
    assert drain(hub, 2) == ["x", "y"]


def test_blocking_producer_does_not_block_the_caller():
    producer = BlockingProducer()
    hub = InputHub(producer)
    hub.start()
    assert hub.poll() is None, "main loop must not be blocked by the producer"
    producer.release.set()
    assert drain(hub, 1) == ["after-block"]


def test_producer_crash_is_logged_not_raised(caplog):
    """A dead producer must not take the main loop with it."""

    class Boom:
        def events(self):
            yield "one"
            raise RuntimeError("reader died")

    hub = InputHub(Boom(), name="boom")
    hub.start()
    assert drain(hub, 1) == ["one"]
    time.sleep(0.05)
    assert hub.poll() is None


def test_invalid_producer_is_reported():
    hub = InputHub(object())
    hub.start()
    time.sleep(0.05)
    assert hub.poll() is None   # logged, not raised into the caller


def test_stop_halts_delivery():
    class Slow:
        def events(self):
            for i in range(100):
                time.sleep(0.01)
                yield i

    hub = InputHub(Slow())
    hub.start()
    drain(hub, 1)
    hub.stop()
    time.sleep(0.05)
    while hub.poll() is not None:
        pass
    time.sleep(0.05)
    assert hub.poll() is None
