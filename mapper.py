"""Map Mirabox N3 controls to macOS actions. Edit MAPPING, then run:

    .venv/bin/python mapper.py

Each entry: control name -> action.
  Press-type controls (key1-6, button1-3, knob1-3 press) fire on "down".
  Knob turns call TURN[knobN](delta) with delta +1 (right) / -1 (left).
"""
import time

from PIL import Image, ImageDraw, ImageFont
from n3 import N3
import macos as mac

# ---- what each control does ------------------------------------------------
MAPPING = {
    # LCD keys:     (label on the key, background color, action)
    "key1": ("Copy",  (40, 110, 200), lambda: mac.hotkey("cmd+c")),
    "key2": ("Paste", (30, 150, 90),  lambda: mac.hotkey("cmd+v")),
    "key3": ("Shot",  (200, 120, 30), lambda: mac.hotkey("ctrl+cmd+shift+4")),   # screenshot area -> clipboard
    # Just Share (pw.btv.justshare) -- its default global hotkeys, one tap each
    "key4": ("JS Up",   (13, 128, 120), lambda: mac.hotkey("ctrl+cmd+c")),  # copy selection -> new share
    "key5": ("JS Link", (13, 128, 120), lambda: mac.hotkey("ctrl+cmd+v")),  # type current share URL
    "key6": ("JS Shot", (13, 128, 120), lambda: mac.hotkey("ctrl+cmd+s")),  # region screenshot -> share
    # plain buttons and knob presses: just an action
    "button1": lambda: mac.type_text("Commit, push, and deploy", enter=True),
    "button2": lambda: mac.type_text("status?", enter=True),
    "button3": lambda: mac.type_text("/smallsteps", enter=True),
    "knob1":   lambda: mac.hotkey("return"),               # Enter
    "knob2":   lambda: (mac.hotkey("tab"), time.sleep(0.05), mac.hotkey("return")),   # Tab, then Enter
    "knob3":   lambda: mac.hotkey("opt+space"),            # Option+Space
}
# Controls that act as a held key: down = press, keep holding = auto-repeat, up = release.
HOLD = {
}
TURN = {
    "knob1": lambda d: mac.hotkey("down" if d > 0 else "up"),   # arrow keys (right = down)
    "knob2": lambda d: mac.hotkey("cmd+shift+]" if d > 0 else "cmd+shift+["),   # next / previous tab
    "knob3": lambda d: mac.scroll(-3 * d),                 # scroll (right = down)
}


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
    for i in range(1, 7):
        entry = MAPPING.get(f"key{i}")
        if isinstance(entry, tuple):
            label, color, _ = entry
            src = label if label.endswith((".png", ".jpg", ".jpeg")) else label_tile(label, color)
            deck.set_key_image(i, src)
        else:
            deck.clear_key(i)


def handle(ev) -> None:
    try:
        if ev.kind == "turn" and ev.control in TURN:
            TURN[ev.control](ev.delta)
        elif ev.kind in ("down", "up") and ev.control in HOLD:
            (mac.key_down if ev.kind == "down" else mac.key_up)(HOLD[ev.control])
        elif ev.kind == "down" and ev.control in MAPPING:
            entry = MAPPING[ev.control]
            (entry[2] if isinstance(entry, tuple) else entry)()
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
        deck.run(handle)
    except KeyboardInterrupt:
        pass
    finally:
        mac.release_all()
        deck.close()
