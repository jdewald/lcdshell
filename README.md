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

For DefCon 34's (August 2026) ?Cube contest (the 3'x3' lit up puzzle cube), I had a mid-1980s (I'm not sure the exact year) ProTel hotel-style credit card accepting payphone. However... I was never able to get it to power back on on its own and I also wanted to be able to fully control it for the contenst.

And so, I ended up replacing the circuit board with a Raspberry Pi 4 (but tbh I'm nearly certain that a Pi Zero would have worked fine except for the lack of audio output on board) and attaching the LCD and keypad to the Pi's GPIO pins. I didn't end up re-using the credit card reader and instead attached a separate USB one (shame, shame).

In any case, in order to do all the things I needed, I built up a sort of mini-OS/shell on top of RPLCD and `evdev` which became [ccphone](https://github.com/jdewald/ccphone). I sort of figured that the use case for a credit-card paypone was... pretty limited but I thought that the application shell might be of use to someone building something similar (though I suspect there are a ton of these). So that became this repo. 


In the incredibly-unlikely scenario that you're also gutting an Nortel-style office phone (or building one), hopefully the `ccphone` is of some value to you. It can be used as both a SIP dialer or an actual payphone (the most unlikely aspect of all of this).


**To be very clear**: Everything other than this one section was LLM-generated. That's likely the state of any repo these days, but we're in early enough days that I still think it's important to make that clear (all the commits are likely labelled as such anyway). I shaped what this is quite a bit as I have certain opinions about how it should work. In particular I enjoyed yelling at Claude to get rid of the insane flicker that originally existed whenever a key was pressed.

---

## What it gives you

Most of this is the stuff you'd write yourself on the second screen, once you
notice the first one wasn't enough.

**Apps, not a state machine.** Screens are objects with `on_key`/`tick`; the
shell runs exactly one at a time and routes input to it. Adding a screen is
adding a class, not another branch in a growing `if`.

**A navigation stack.** `switch_to()` remembers where you came from, `pop()`
goes back — and the app you return to gets `on_resume`, not `on_activate`, so it
repaints *keeping* its state. BACK out of a sub-screen lands on the menu with
the cursor where you left it.

**BACK is a first-class concept.** Every app base handles the back key, mapped
through `Keymap` to whatever your hardware calls it — a soft key, `*`, or a
device-wide escape like a phone's hangup button (`exit_key`).

**Scrolling lists and menus, done.** `MenuApp` (wraps, launches other apps),
`ListApp` (clamps), `RecordApp` (name/value rows where both lines are content),
`LiveListApp` (rows recomputed each tick, for a screen watching live state).
Up/down arrow indicators, the CGRAM glyphs for them, and paint-only-on-change
all come with it.

**It stays up.** An app that raises is logged and the shell falls back to home,
so a broken sub-screen degrades to "that menu item does nothing" instead of a
dead device on a wall. Switching to an app that isn't registered is a no-op, not
a crash. The home app is the spine — the router never displaces it on its own.

**No flicker.** Screens are repainted in place, padded, never blanked — a
`clear()` on a slow bus is visible as a flash on every keystroke. The one clear
that does happen is at app transitions, and the bases know to drop their paint
cache so the incoming screen actually redraws.

**It runs without hardware.** Nothing but the panel driver needs a hardware
library, so the router and your apps import and unit-test on a laptop. `RecordingDisplay` captures frames for
assertions, and `python -m lcdshell.simulator` draws the panel in a curses
window so you can feel the UX before soldering anything.

**One thread owns the GPIO.** Keypad scan and display writes happen on the loop
thread; blocking inputs (evdev, a socket) run behind `InputHub` and arrive as
queued events. That rule is why there isn't a lock anywhere in the library.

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

## Install

```sh
pip install lcdshell             # core: stdlib only, runs anywhere
pip install 'lcdshell[rpi]'      # + the HD44780 driver (Raspberry Pi)
```

Not on PyPI yet — until it is:

```sh
pip install git+https://github.com/jdewald/lcdshell
```

### What depends on what

`pip install lcdshell` pulls **nothing** — the shell, `Keymap`, `Scroller`, the
app bases and the simulator are stdlib-only. That's deliberate: it's what lets
the router and your apps be unit-tested on a laptop.

The hardware libraries live behind the `rpi` extra, and only two modules want
them:

| Module | Needs | When |
|---|---|---|
| `lcdshell.drivers.hd44780` | `RPLCD`, `RPi.GPIO` | at import — this is the actual panel driver |
| `lcdshell.hal.keypad` | `RPi.GPIO` | only if you construct `Keypad()` without passing `gpio=` |

`Keypad` imports its GPIO lazily, so the class imports and its scan/debounce
logic tests fine anywhere — inject a fake `gpio=` and it runs on any machine.
The driver is stricter, because there's nothing useful it can do without a
panel; importing it off-Pi raises with a message telling you to install the
extra.

`RecordingDisplay` in `lcdshell.hal` captures what was painted, so tests can
assert on the screen with no hardware at all.

## Built with it

[ccphone](https://github.com/jdewald/ccphone) — a mid-1980s ProTel payphone with
a Raspberry Pi where its circuit board used to be: SIP dialer, service menu,
diagnostics, call log. The phone is just one app.

<a href="https://github.com/jdewald/ccphone"><img src="https://raw.githubusercontent.com/jdewald/ccphone/main/images/service-menu.jpg" alt="A 20x2 LCD in a payphone showing a scrollable menu with OK/CLR/BACK soft-key labels" width="460"></a>

*`MenuApp` on the panel it was written for.*

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The short version: `pip install -e .
pytest`, no hardware required — and the test for whether something belongs here
is "would a thermostat with a 20x2 panel want this?"

## License

[MIT](LICENSE)
