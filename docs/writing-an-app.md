# Writing an app

An app is any object with the methods below. There's no base class to inherit
and nothing to register at import time — the router calls what your app defines
and skips what it doesn't, so a minimal app is just `on_key` and `tick`.

## The lifecycle

```mermaid
stateDiagram-v2
    [*] --> Active: switch_to(name)
    Active --> Hidden: switch_to(other)
    Hidden --> Active: pop() → on_resume()<br/>(state KEPT)
    Active --> [*]: pop()
    Active --> Active: on_key · on_event · tick

    note right of Hidden
        on_activate = fresh entry (reset)
        on_resume   = came back (keep)
    end note
```

| Hook | When | What to do |
|---|---|---|
| `on_activate` | Entered **fresh** via `switch_to` | Reset transient state — cursor, half-typed buffer — then paint |
| `on_resume` | **Re-revealed** after a child popped | Repaint, but *keep* state |
| `on_deactivate` | About to be replaced, either direction | Release anything you're holding |
| `on_key(label)` | A debounced key press | |
| `on_event(event)` | Something from the background input hub | |
| `tick()` | Once per loop pass | Service background work, refresh if needed |

**`on_activate` vs `on_resume` is the distinction worth getting right.** It's
what makes BACK out of a sub-screen land on the menu with the cursor where you
left it, instead of jumping to the top. An app with no transient state can point
`on_resume` at `on_activate` and be done.

### One trap

The router blanks the display on every transition. If your app caches what it
last painted (a good idea — it avoids pointless writes to a slow bus), that
cache is stale on re-entry: it still believes the old content is on screen, so
an identical repaint gets suppressed and the screen stays blank.

Drop the cache when you (re)enter. `ScrollApp` and friends already do:

```python
def _repaint(self):
    self._last_shown = None   # the router blanked the panel; forget what we knew
    self.render()
```

This is a real bug that shipped once — a menu that couldn't be re-entered.

## A complete app

`ContactsApp` — a phone book that dials the selected entry. About 40 lines,
because `MenuApp` already does the scrolling, the arrows, and BACK.

```python
from lcdshell.apps import MenuApp, MenuItem


class ContactsApp(MenuApp):
    """Pick a name, place a call.

    MenuItem carries a label and a target; here the "target" is the number to
    dial rather than an app to switch to, so `on_select` is overridden to place
    a call instead of navigating.
    """

    title = "CONTACTS"

    def __init__(self, display, keymap, contacts, *, dial, exit_app=None):
        # contacts: [("ALICE", "5551212"), ...]
        super().__init__(
            display, keymap,
            [MenuItem(name, number) for name, number in contacts],
            exit_app=exit_app,
            hint="OK=call   BACK",
        )
        self.dial = dial

    def on_select(self):
        if not self.items:
            return
        entry = self.items[self.index]
        self.display.message("Calling...", entry.label[:20])
        self.dial(entry.target)
```

Register it and add a menu entry:

```python
shell.register("contacts", ContactsApp(
    display, keymap,
    [("ALICE", "5551212"), ("BOB", "5551213")],
    dial=transport.dial,
    exit_app=shell.pop,
))
```

That's the whole change. The dialer doesn't know contacts exist, and contacts
doesn't know the dialer exists — they're siblings the router hosts.

## Starting from scratch instead

When your screen isn't a list, skip the bases. This is a complete app:

```python
class CounterApp:
    def __init__(self, display, keymap, exit_app=None):
        self.display, self.keymap, self._exit = display, keymap, exit_app
        self.total = 0

    def on_activate(self):
        self.total = 0          # fresh entry resets
        self.render()

    def on_resume(self):
        self.render()           # coming back keeps the tally

    def on_key(self, label):
        if self.keymap.is_back(label):
            self._exit and self._exit()
        elif label.isdigit():
            self.total += int(label)
            self.render()

    def tick(self):
        pass

    def render(self):
        self.display.message(f"TOTAL {self.total}", "digits add, back=exit")
```

No `on_deactivate`, no `on_event`, no `start` — the router skips what isn't
there.

## Testing it

`RecordingDisplay` captures what was painted, so a test asserts on the screen
without any hardware:

```python
from lcdshell.core import Keymap
from lcdshell.hal import RecordingDisplay

def test_selecting_a_contact_dials_it():
    dialed = []
    display = RecordingDisplay()
    app = ContactsApp(display, Keymap(select="A", back="C", up="2", down="8"),
                      [("ALICE", "5551212"), ("BOB", "5551213")],
                      dial=dialed.append)
    app.on_activate()
    app.on_key("8")     # scroll to BOB
    app.on_key("A")     # select
    assert dialed == ["5551213"]
    assert display.last[0] == "Calling..."
```

`display.last` is the most recent `(top, bottom)` pair; `display.frames` is
every frame in order, which is how you assert on a transient message that gets
overwritten.

## Seeing it

`python -m lcdshell.simulator` runs the bundled demo. To drive your own device
off-hardware, build your shell against `CaptureDisplay` and `SimKeypad` from
`lcdshell.simulator` — see `lcdshell/simulator/demo.py`, which is the shortest
complete example of wiring a device.
