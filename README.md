# lcdshell

[![tests](https://github.com/jdewald/lcdshell/actions/workflows/test.yml/badge.svg)](https://github.com/jdewald/lcdshell/actions/workflows/test.yml)
[![python](https://img.shields.io/badge/python-3.10%2B-blue)](https://pypi.org/project/lcdshell/)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)

An app shell for character LCDs. One active app at a time, a nav stack so BACK
returns you where you were, and a guardrail that keeps a crashing app from
taking the device with it.

Built for a 20x2 HD44780 on a Raspberry Pi, driven by a matrix keypad. If that's
what's on your bench, this is the part you'd otherwise write yourself.

---

## Why this exists

<!-- Josh: your commentary goes here. Some prompts, delete what you don't want:

  - Where this came from: the DEF CON cube contest, the card payphone, the
    Nortel shell with a Pi inside it.
  - Why a framework fell out of it at all -- that the phone turned out to be
    just one app on something more general.
  - What you'd want someone to use it for.
-->

## On how this was built

This library was extracted from a working device — [ccphone](https://github.com/jdewald/ccphone),
a payphone built for a DEF CON contest — by an LLM (Claude) over a single
directed session. The device's own code was also largely
LLM-written, for the contest build.

Worth saying plainly. Also worth recording which decisions were human, because
they are the ones that set the library's shape:

<!-- Josh: edit or cut freely. -->

- **The three-layer split** (shell / desk phone / payphone) followed from the
  observation that the hardware is a re-gutted office phone, so a plain SIP
  dialer is something people would want on its own. `CallPolicy` exists because
  of that reframing.
- **`RecordApp` is here rather than in the device.** The first attempt put the
  two-line record layout in the phone as a "house style"; that was challenged,
  and it didn't survive the challenge — it is the right layout for any two-line
  panel showing records.
- **GPIO is configurable** because the question got asked: the LCD pins were
  hardcoded while the keypad's were already in config. Now neither is.

Claims here were checked rather than asserted: the examples in the docs were
executed, the diagrams parsed against mermaid's own grammar, and the built wheel
installed into a clean virtualenv before any of it was called done.

---

## Usage

```python
from lcdshell import Shell, Keymap
from lcdshell.apps import MenuApp, MenuItem
from lcdshell.hal import Keypad
from lcdshell.drivers.hd44780 import HD44780Display

keymap = Keymap(select="A", back="C", up="2", down="8")

# Your wiring. See "Wiring" below -- these are GPIO.BOARD pin numbers and the
# defaults are almost certainly not yours.
display = HD44780Display(cols=20, rows=2,
                         pin_rs=11, pin_e=13, pins_data=[16, 18, 15, 22])
keypad = Keypad(rows=(29, 31, 33, 35), cols=(36, 38, 40),
                keymap=(("1","2","3"), ("4","5","6"), ("7","8","9"), ("*","0","#")))

shell = Shell(display, {"home": HomeApp(display)}, home="home",
              launch_key="A", launch_app="menu", keypad=keypad)
shell.register("menu", MenuApp(display, keymap,
                               [MenuItem("SETTINGS", "settings")],
                               switch_to=shell.switch_to, exit_app=shell.pop))
shell.run()
```

## Try it without hardware

```sh
python -m lcdshell.simulator     # or: lcdshell-sim
```

A curses window draws the panel in a bezel and maps your keyboard to the
keypad, so you can feel a two-line UX before wiring anything. The demo is four
small apps — a home screen, a menu, a counter and a scrolling list — and it's
also the shortest complete example of the API (`lcdshell/simulator/demo.py`).

## The pieces

```mermaid
flowchart TB
    subgraph yours["your code"]
        A1[HomeApp]
        A2[MenuApp]
        A3[YourApp]
    end

    R["Router (Shell)<br/>one active app · nav stack · crash→home"]

    subgraph hal["HAL — swap any of these"]
        D["Display<br/>HD44780 · curses · null"]
        K["Keypad<br/>GPIO matrix"]
        I["InputHub<br/>background events"]
    end

    yours -->|"on_key · tick · on_activate"| R
    R --> D
    K -->|poll| R
    I -->|poll| R
```

Apps never touch hardware. They receive key labels and paint two lines; the
router owns the devices.

## The app contract

An app implements as much of this as it needs — the router skips what you don't
define, so a minimal app is just `on_key` and `tick`:

| Hook | When |
|---|---|
| `on_activate` | Entered **fresh**. Reset transient state (cursor, half-typed buffer), then paint. |
| `on_resume` | **Re-revealed** after a child popped. Repaint but *keep* state. |
| `on_deactivate` | About to be replaced. |
| `on_key(label)` | A debounced key press. |
| `on_event(event)` | Something from the background input hub. |
| `tick()` | Once per loop pass; service your own background work. |

The `on_activate` / `on_resume` split is the one thing worth reading twice: it's
what makes BACK out of a sub-screen land on the menu with the cursor where you
left it, instead of jumping to the top. See
[docs/writing-an-app.md](docs/writing-an-app.md).

## Guardrails

These exist because a device on a wall has nobody to restart it:

- An app that raises out of any hook is logged, and the router falls back to the
  home app — so a broken sub-screen degrades to "that menu item does nothing,"
  never to a dead device.
- `switch_to()` naming an app that isn't registered logs and does nothing,
  leaving the screen untouched.
- The home app is never displaced by the router's own logic. It's the spine.

## Wiring

Every pin is yours to supply — the library ships defaults so the examples run,
but they describe one particular build and will not match yours.

```python
HD44780Display(pin_rs=11, pin_e=13, pins_data=[16, 18, 15, 22])
Keypad(rows=(29, 31, 33, 35), cols=(36, 38, 40))
```

Numbers are **GPIO.BOARD** (physical header position 1–40), not BCM, because
that is what `RPi.GPIO` is initialised with here. Mixing the two schemes is the
usual reason a first build shows nothing.

Two things that aren't pins but bite anyway:

- Tie the LCD's **RW to ground**. This driver only writes; a floating RW leaves
  the panel unresponsive.
- Set contrast (V0) with the trim pot before assuming the pins are wrong. A row
  of solid blocks means power and contrast are fine but the panel never received
  a valid init — look at RS/E/D4–D7. A *blank* panel usually means contrast.

`Keypad` rejects a duplicate pin within rows or cols, because a repeated pin
aliases two lines together and makes those keys indistinguishable — a miserable
fault to chase on a bench, so it fails loudly at construction instead.

## Threading

All GPIO — keypad scan and display writes — happens on the single thread running
`Shell.run()`. That's why no lock is needed anywhere in this library.

Inputs that *block* (an evdev read, a socket) run on their own thread via
`InputHub`, which hands events to the main loop through a queue. An `InputHub`
producer must not touch GPIO.

## Install

```sh
pip install lcdshell             # core: stdlib only, runs anywhere
pip install 'lcdshell[rpi]'      # + the HD44780 driver (Raspberry Pi)
```

Not on PyPI yet — until it is:

```sh
pip install git+https://github.com/jdewald/lcdshell
```

The core has no dependencies and imports on any machine — that's deliberate, and
it's what lets the router and your apps be unit-tested off-device. `RecordingDisplay`
in `lcdshell.hal` captures what was painted so tests can assert on the screen.

## Built with it

[ccphone](https://github.com/jdewald/ccphone) — a Nortel-style desk phone with a
Raspberry Pi where its guts used to be: SIP dialer, service menu, diagnostics,
call log. The phone is just one app.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The short version: `pip install -e .
pytest`, no hardware required — and the test for whether something belongs here
is "would a thermostat with a 20x2 panel want this?"

## License

[MIT](LICENSE)
