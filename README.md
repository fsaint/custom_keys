# Mirabox N3 on macOS

A small Python driver and key mapper for the **Mirabox N3 (rev.2)** stream dock. It maps the
dock's 6 LCD keys, 3 buttons and 3 knobs to macOS actions (keystrokes, typed text, scrolling,
AppleScript) without the Mirabox Creator app.

- `n3.py` talks to the device over HID: input events, key images, brightness, auto-reconnect.
- `macos.py` holds the macOS actions.
- `mapper.py` is the table that says which control does what, and the loop that runs it.

Tested on one unit, on macOS, with Python 3.13. Not affiliated with Mirabox.

## Quick start

```sh
uv venv .venv
uv pip install --python .venv/bin/python hidapi pillow pyobjc-framework-Quartz pyobjc-framework-Cocoa
.venv/bin/python mapper.py
```

Quit **Mirabox Creator** first, since it claims the device. Synthesised keystrokes and scrolling
need the Accessibility permission (System Settings → Privacy & Security → Accessibility) for
whatever runs the script: your terminal, or Python itself when run from `launchd`. The mapper
prints a warning at startup if the permission is missing.

## The mapping

Edit the tables at the top of `mapper.py`, then restart it. The mapping in this repo is one
person's setup; treat it as an example.

The three plain buttons pick a **mode**. Each mode repaints the six LCD keys and can change what
the knobs do. The mapper starts in the mode named by `START_MODE`.

| Button | Mode | Keys 1–6 | Knobs |
|---|---|---|---|
| 1 | Claude Code | Ship / Color / Steps / Jump / Close / Term. Color toggles the session's color: a `/color` no other running session uses (plus a matching iTerm tab), then `/color default` | Shared |
| 2 | Just Share | Copy / Paste / Screenshot area, then three global hotkeys of a share app (Ctrl+Cmd+C / V / S) | Shared |
| 3 | Simulcast | Cues for the video-editing agent while recording, sent as Ctrl+Opt+1–6 (see below) | Shared |

Shared knob behaviour, used by any mode that does not override it:

| Control | Action |
|---|---|
| Big knob (knob 2) | Turn: previous / next tab (Cmd+{ / Cmd+}). Press: Tab, then Enter |
| Small knob (knob 1) | Turn: Up / Down arrow. Press: Enter |
| Small knob (knob 3) | Turn: scroll. Press: Option+Space |

Simulcast keys:

| Key | Sends | Cue |
|---|---|---|
| 1 Take | Ctrl+Opt+1 | Take: press to start, press again to end |
| 2 Direct | Ctrl+Opt+2 | Direction start / stop. Works inside a take; the take keeps going |
| 3 Redo | Ctrl+Opt+3 | Starts a new take marked as a redo of the last one, ending the current take if one is open |
| 4 Good | Ctrl+Opt+4 | Good take |
| 5 Star | Ctrl+Opt+5 | Highlight: a moment worth featuring |
| 6 Shot | Ctrl+Opt+6 | Screenshot onto the timeline |

The tables:

- `MODES`: one entry per button. `keys` maps `key1`..`key6` to `(label, color, action)`; the
  label is drawn on the key, or pass an image path instead. Keys left out stay blank. Optional
  `press`, `turn` and `hold` entries override the shared knob tables for that mode.
- `KNOB_PRESS`: what a knob press does.
- `TURN`: what a knob notch does. The function gets `+1` (right) or `-1` (left).
- `HOLD`: controls that behave like a held keyboard key. Down presses the key, holding repeats
  it using the system Key Repeat settings, up releases it.

Building blocks in `macos.py`:

| Function | What it does |
|---|---|
| `hotkey("cmd+shift+4")` | One keystroke with modifiers |
| `type_text("hello", enter=True)` | Type a string at the cursor, optionally followed by Enter |
| `key_down(key)` / `key_up(key)` | Hold a key with auto-repeat (used by `HOLD`) |
| `scroll(lines)` | Scroll wheel |
| `volume(step)` / `toggle_mute()` | Output volume |
| `open_app(name)` / `open_url(url)` / `shortcut(name)` | Launch apps, URLs, Shortcuts |
| `flip_tab()` | Jump between two browser tabs (Chrome or Safari) |
| `osascript(script)` | Anything AppleScript can do |

## Run at login

Save this as `~/Library/LaunchAgents/com.example.n3-mapper.plist`, with the paths changed to
where you cloned the repo:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>             <string>com.example.n3-mapper</string>
    <key>ProgramArguments</key>
    <array>
        <string>/path/to/repo/.venv/bin/python</string>
        <string>-u</string>
        <string>/path/to/repo/mapper.py</string>
    </array>
    <key>WorkingDirectory</key>  <string>/path/to/repo</string>
    <key>RunAtLoad</key>         <true/>
    <key>KeepAlive</key>         <true/>
    <key>ThrottleInterval</key>  <integer>10</integer>
    <key>ProcessType</key>       <string>Interactive</string>
    <key>StandardOutPath</key>   <string>/tmp/n3-mapper.log</string>
    <key>StandardErrorPath</key> <string>/tmp/n3-mapper.log</string>
</dict>
</plist>
```

```sh
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.n3-mapper.plist   # start
launchctl kickstart -k gui/$(id -u)/com.example.n3-mapper                             # restart after editing the mapping
launchctl bootout gui/$(id -u)/com.example.n3-mapper                                  # stop
```

Under `launchd` the process is Python itself, so grant Accessibility to **Python**, not the
terminal. The grant is tied to the interpreter's path, so upgrading Python can require granting
it again. Actions that use AppleScript to control another app prompt for Automation permission
the first time.

# Protocol reference

## The device

| | |
|---|---|
| Model | Mirabox N3 rev.2 (same family as Ajazz AKP03 / SOOMFON Stream Controller SE) |
| USB name | `HOTSPOTEKUSB HID DEMO` (manufacturer `HOTSPOTEKUSB`) |
| Vendor / product ID | `0x6603` / `0x1003` |
| Protocol | "mirajazz v3" over HID |
| Controls | 6 LCD keys, 3 plain buttons, 3 rotary knobs (each knob also clicks) = **15 inputs** |

It exposes two HID interfaces:

| Interface | Usage page | Purpose |
|---|---|---|
| 0 | `0xFFA0` (vendor) | **What we use.** Commands, key images, input events. 1024-byte OUT / 512-byte IN reports. |
| 1 | `0x01` / `0x06` (keyboard) | Standard keyboard used by the factory/Creator presets. Not needed; reading it requires macOS Input Monitoring permission. |

> Quit **Mirabox Creator** before using this driver — it claims the device.

## Inputs (all verified on this unit, 2026-11-15)

Every event is an IN report starting `41 43 4B` (`ACK`). **Byte 9** = control code, **byte 10** = state.

| Control | Code (byte 9) | Events |
|---|---|---|
| LCD key 1 | `0x01` | down (`01`) / up (`00`) |
| LCD key 2 | `0x02` | down / up |
| LCD key 3 | `0x03` | down / up |
| LCD key 4 | `0x04` | down / up |
| LCD key 5 | `0x05` | down / up |
| LCD key 6 | `0x06` | down / up |
| Button 1 | `0x25` | down / up |
| Button 2 | `0x30` | down / up |
| Button 3 | `0x31` | down / up |
| Knob 1 press | `0x33` | down / up |
| Knob 2 press | `0x35` | down / up |
| Knob 3 press | `0x34` | down / up |
| Knob 1 turn | `0x90` left · `0x91` right | one event per detent, state always `00` |
| Knob 2 turn | `0x50` left · `0x51` right | one event per detent |
| Knob 3 turn | `0x60` left · `0x61` right | one event per detent |

Example raw report (key 1 pressed): `41 43 4b 00 00 4f 4b 00 00 01 01 00` → `ACK..OK..` + code `01` + state `01`.

What this gives you to build on:

- **Press and release are separate** for all 12 keys/buttons/knob-presses → tap vs. long-press,
  hold-to-repeat, and modifier-style chords in software are all possible.
- **Knobs are relative encoders** (no absolute position) → ideal for volume, scroll, zoom,
  brightness, timeline scrubbing. Speed can be derived from event rate.
- **Combos** (two controls at once): the hardware reports each event individually; whether two
  simultaneous presses are both reported is not yet tested (the Companion docs say the N3 only does
  one key at a time).

## Outputs

All commands are OUT reports of 1025 bytes: `0x00` report-ID + 1024 bytes beginning with `CRT\0\0`.

| Command | Bytes after `CRT\0\0` | Effect |
|---|---|---|
| Wake display | `DIS` | Turn screen on (sent on connect) |
| Brightness | `LIG\0\0` + `pct` (0–100) | Backlight for all keys |
| Set key image | `BAT\0\0` + size hi + size lo + key (1–6), then JPEG in 1024-byte chunks | Image on one key |
| Refresh | `STP` | Commit pending image changes |
| Clear key | `CLE\0\0\0` + key (1–6, or `FF` for all) | Blank key(s) |
| Keep-alive | `CONNECT` | Prevents the device from going idle; driver sends it every 10 s |
| Sleep | `HAN` | Screen off |

**Images:** JPEG, 60×60 px, quality 90, rotated 270° before encoding (the driver does this —
pass any image, any size). Per-key brightness, animation, or a full-screen background are not
supported by this protocol version; animation could be faked by re-sending frames.

## Files

| File | What it does |
|---|---|
| `n3.py` | Driver: `N3()` class — events, images, brightness, auto-reconnect |
| `macos.py` | macOS actions: keystrokes, typed text, held keys, scroll, volume, AppleScript |
| `mapper.py` | The control → action tables and the run loop |
| `set_images.py` | CLI to put images/colors on keys |
| `demo.py` | Numbered colored tiles on all keys + live event log |
| `probe.py` | Low-level raw-report logger (debugging) |

Do **not** install the `soomfon` pip package in the same venv: it pulls in a different `hid` module that
breaks `hidapi`.

### Set images

```sh
.venv/bin/python set_images.py 1=icons/mail.png 2=icons/zoom.jpg 3=#ff8800
.venv/bin/python set_images.py clear        # all keys
.venv/bin/python set_images.py clear=3      # one key
```

### Read events

```python
from n3 import N3

deck = N3(brightness=70)
deck.set_key_image(1, "icons/mail.png")

def handle(ev):
    # ev.control: key1..key6, button1..button3, knob1..knob3
    # ev.kind: "down" | "up" | "turn"; ev.delta: +1 right / -1 left
    print(ev.control, ev.kind, ev.delta)

deck.run(handle)        # blocks; Ctrl-C to stop
```

## Robustness notes

- The device sometimes **drops off USB and re-enumerates** (seen once during testing: `read error`).
  `N3.read_event()` catches this and reconnects; set `deck.on_reconnect` to re-send images.
- If nothing is talking to the device it idles; the driver's keep-alive covers this while running.

## Ideas not built yet

- Knob acceleration: the knobs send one event per notch with no magnitude, so speed has to be
  derived from how close together the events arrive.
- Tap versus long-press.
- LCD keys whose image updates to show state.
