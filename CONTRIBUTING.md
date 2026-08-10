# Contributing

## Running the tests

```sh
pip install -e . pytest
pytest -q
```

No hardware needed — that's deliberate. The core is stdlib-only and the display,
keypad and input hub all have test doubles, so the whole suite runs anywhere.
If a change can only be tested on a Pi, it probably belongs behind the `rpi`
extra rather than in the core.

## Seeing a change

```sh
python -m lcdshell.simulator
```

Renders the panel in a curses window and maps your keyboard to the keypad.
`lcdshell/simulator/demo.py` is the shortest complete example of wiring a device
and is worth reading before adding an app base.

## What belongs here

lcdshell is the shell, not the device. A good test: **would a thermostat with a
20x2 panel want this?** If yes it belongs here; if it only makes sense for one
kind of device, it belongs in that device's code.

Two things were moved *out* during the initial extraction for exactly this
reason — a SIP link indicator and a phone's GPIO pin map. Both are device
concerns wearing framework clothes.

## Style

Match the surrounding code. Comments explain *why*, especially where behavior
looks arbitrary — several of the non-obvious details here (the display cache
drop on re-entry, the single-GPIO-thread rule) are load-bearing and were paid
for with real debugging.
