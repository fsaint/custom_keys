"""Map Mirabox N3 controls to macOS actions. Edit MODES, then run:

    .venv/bin/python mapper.py

The three plain buttons pick a mode. Each mode has its own six LCD keys, and may
override what the knobs do; anything a mode leaves out falls back to the shared
KNOB_PRESS / TURN / HOLD tables.
  Press-type controls (key1-6, knob1-3 press) fire on "down".
  Knob turns call the turn function with delta +1 (right) / -1 (left).
"""
import time

from PIL import Image, ImageDraw, ImageFont
from n3 import N3
import macos as mac

# ---- shared knob behaviour (used unless the current mode overrides it) ---------
KNOB_PRESS = {
    "knob1": lambda: mac.hotkey("return"),               # Enter
    "knob2": lambda: (mac.hotkey("tab"), time.sleep(0.05), mac.hotkey("return")),   # Tab, then Enter
    "knob3": lambda: mac.hotkey("opt+space"),            # Option+Space
}
TURN = {
    "knob1": lambda d: mac.hotkey("down" if d > 0 else "up"),   # arrow keys (right = down)
    "knob2": lambda d: mac.hotkey("cmd+shift+]" if d > 0 else "cmd+shift+["),   # next / previous tab
    "knob3": lambda d: mac.scroll(-3 * d),                 # scroll (right = down)
}
# Controls that act as a held key: down = press, keep holding = auto-repeat, up = release.
HOLD = {
}

# ---- modes -------------------------------------------------------------------
# "keys":  key1..key6 -> (label on the key or image path, background color, action).
#          Keys left out are blank and do nothing.
# "press" / "turn" / "hold": optional per-mode knob overrides.
CLAUDE = (217, 119, 87)
SHARE = (13, 128, 120)
EDIT = (120, 70, 190)

MODES = {
    "button1": {
        "name": "Claude Code",
        "keys": {
            "key1": ("Ship",   CLAUDE, lambda: mac.type_text("Commit, push, and deploy", enter=True)),
            "key2": ("Status", CLAUDE, lambda: mac.type_text("status?", enter=True)),
            "key3": ("Steps",  CLAUDE, lambda: mac.type_text("/smallsteps", enter=True)),
            "key4": ("Jump",   CLAUDE, lambda: mac.type_text("/spine-jump", enter=True)),
            "key5": ("Close",  CLAUDE, lambda: mac.exit_and_close_iterm_tab()),   # /exit, wait, close the iTerm tab
            "key6": ("Term",   CLAUDE, lambda: mac.toggle_iterm_terminal()),         # open / close a small shell under this session
        },
    },
    "button2": {
        "name": "Just Share",
        "keys": {
            "key1": ("Copy",  (40, 110, 200), lambda: mac.hotkey("cmd+c")),
            "key2": ("Paste", (30, 150, 90),  lambda: mac.hotkey("cmd+v")),
            "key3": ("Shot",  (200, 120, 30), lambda: mac.hotkey("ctrl+cmd+shift+4")),   # screenshot area -> clipboard
            # Just Share (pw.btv.justshare) -- its default global hotkeys, one tap each
            "key4": ("JS Up",   SHARE, lambda: mac.hotkey("ctrl+cmd+c")),  # copy selection -> new share
            "key5": ("JS Link", SHARE, lambda: mac.hotkey("ctrl+cmd+v")),  # type current share URL
            "key6": ("JS Shot", SHARE, lambda: mac.hotkey("ctrl+cmd+s")),  # region screenshot -> share
        },
    },
    "button3": {
        # Placeholder for a video editor. Shortcuts are CapCut guesses, NOT verified.
        "name": "Editor",
        "keys": {
            "key1": ("Split",  EDIT, lambda: mac.hotkey("cmd+b")),
            "key2": ("Delete", EDIT, lambda: mac.hotkey("delete")),
            "key3": ("Play",   EDIT, lambda: mac.hotkey("space")),
            "key4": ("Undo",   EDIT, lambda: mac.hotkey("cmd+z")),
            "key5": ("Redo",   EDIT, lambda: mac.hotkey("cmd+shift+z")),
            "key6": ("Export", EDIT, lambda: mac.hotkey("cmd+e")),
        },
        "press": {
            "knob2": lambda: mac.hotkey("space"),                               # play / pause
        },
        "turn": {
            "knob1": lambda d: mac.hotkey("down" if d > 0 else "up"),           # next / previous cut
            "knob2": lambda d: mac.hotkey("right" if d > 0 else "left"),        # step one frame
            "knob3": lambda d: mac.hotkey("cmd+=" if d > 0 else "cmd+-"),       # zoom the timeline
        },
    },
}
START_MODE = "button2"
current = START_MODE


def lookup(table: str, shared: dict, control: str):
    """The current mode's entry for a control, else the shared one."""
    return MODES[current].get(table, {}).get(control) or shared.get(control)


# ---- plumbing ------------------------------------------------------------------
def label_tile(text: str, rgb) -> Image.Image:
    img = Image.new("RGB", (120, 120), rgb)
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    d.text((60, 60), text, fill="white", font=font, anchor="mm")
    return img


def paint(deck: N3) -> None:
    keys = MODES[current]["keys"]
    for i in range(1, 7):
        entry = keys.get(f"key{i}")
        if entry:
            label, color, _ = entry
            src = label if label.endswith((".png", ".jpg", ".jpeg")) else label_tile(label, color)
            deck.set_key_image(i, src)
        else:
            deck.clear_key(i)


def handle(ev, deck: N3) -> None:
    global current
    try:
        if ev.kind == "down" and ev.control in MODES:
            if ev.control != current:
                mac.release_all()            # a key held in the old mode must not stay down
                current = ev.control
                paint(deck)
            print(f"mode: {MODES[current]['name']}", flush=True)
            return
        hold = lookup("hold", HOLD, ev.control)
        if ev.kind == "turn":
            turn = lookup("turn", TURN, ev.control)
            if turn:
                turn(ev.delta)
        elif ev.kind in ("down", "up") and hold:
            (mac.key_down if ev.kind == "down" else mac.key_up)(hold)
        elif ev.kind == "down":
            key = MODES[current]["keys"].get(ev.control)
            action = key[2] if key else lookup("press", KNOB_PRESS, ev.control)
            if action:
                action()
        print(f"{ev.control:8} {ev.kind:5} {ev.delta:+d}", flush=True)
    except Exception as e:   # never let one bad action kill the loop
        print(f"action for {ev.control} failed: {e}", flush=True)


if __name__ == "__main__":
    deck = N3()
    paint(deck)
    deck.on_reconnect = lambda: (mac.release_all(), paint(deck))
    import Quartz
    if not Quartz.CGPreflightPostEventAccess():   # keystrokes/scroll are silently dropped without it
        Quartz.CGRequestPostEventAccess()         # shows the macOS prompt and lists Python in Settings
        print("WARNING: no Accessibility permission -- keystrokes and scrolling will not work", flush=True)
    print("running -- Ctrl-C to stop", flush=True)
    try:
        deck.run(lambda ev: handle(ev, deck))
    except KeyboardInterrupt:
        pass
    finally:
        mac.release_all()
        deck.close()
