# Changelog

Notable changes to lcdshell, following
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] — 2026-08-09

First release. Extracted from the firmware of a card payphone built for a
DEF CON contest, where the router, the scroll primitive and the curses
simulator were already device-agnostic but entangled with the phone's config.

### Added

- **`Shell`** — the app router. One active app, a nav stack so BACK returns you
  where you were, an optional launch key, and a guardrail that recovers to the
  home app when a sibling raises.
- **`App` / `Display` protocols** — the contract a hosted app satisfies. Every
  hook is optional at runtime; the router skips what an app doesn't define.
- **`Keymap`** — which key labels mean select / back / clear / up / down, so
  apps don't reach into a device-specific config object.
- **`Scroller`** — index bookkeeping over N rows, wrapping or clamping, with
  has-above/has-below for the arrow indicators. Plus the two CGRAM bitmaps for
  the up/down arrows the HD44780 A00 ROM lacks.
- **`Keypad`** — matrix scanner with debounce and injectable GPIO, so the scan
  logic unit-tests off-device.
- **`InputHub`** — runs a blocking producer (evdev, a socket) on a daemon
  thread and hands opaque events to the main loop through a queue.
- **`NullDisplay` / `RecordingDisplay`** — hardware-free displays;
  `RecordingDisplay` captures frames so tests can assert on the screen.
- **`HD44780Display`** — 4-bit GPIO driver via RPLCD, behind the `rpi` extra.
- **App bases** — `MenuApp` (wrapping, launches other apps), `ListApp` /
  `LiveListApp` (clamping, rows recomputed on tick), and `RecordApp` for
  (name, value) screens where both lines are content and each carries one
  scroll arrow.
- **Simulator** — a curses LCD panel, fake keypad/hub, and key translation, so
  a device can be driven from a keyboard off-hardware. `python -m
  lcdshell.simulator` (or `lcdshell-sim`) runs a small demo device.

### Notes

- The core has no dependencies and imports on any host; hardware is confined to
  the `rpi` extra. That separation is what makes the router testable off-device.
- 96 tests, no hardware required.
