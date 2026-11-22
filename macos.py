"""macOS actions the N3 can trigger: keystrokes, scrolling, volume, apps, clipboard.

Keystrokes and scrolling need Accessibility permission for the app that runs
this script (System Settings > Privacy & Security > Accessibility > your terminal).
"""
import subprocess
import threading
import time

import AppKit
import Quartz

# macOS virtual key codes (US layout positions)
KEYCODES = {
    "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9,
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19,
    "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28,
    "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "l": 37, "j": 38,
    "k": 40, "n": 45, "m": 46, "tab": 48, "space": 49, "delete": 51, "escape": 53,
    "return": 36, "left": 123, "right": 124, "down": 125, "up": 126,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97,
}
MODS = {
    "cmd": Quartz.kCGEventFlagMaskCommand, "shift": Quartz.kCGEventFlagMaskShift,
    "alt": Quartz.kCGEventFlagMaskAlternate, "opt": Quartz.kCGEventFlagMaskAlternate,
    "ctrl": Quartz.kCGEventFlagMaskControl,
}


def hotkey(combo: str) -> None:
    """hotkey("cmd+c"), hotkey("cmd+shift+4"), hotkey("space")"""
    *mods, key = combo.lower().split("+")
    flags = 0
    for m in mods:
        flags |= MODS[m]
    code = KEYCODES[key]
    for down in (True, False):
        ev = Quartz.CGEventCreateKeyboardEvent(None, code, down)
        Quartz.CGEventSetFlags(ev, flags)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def type_text(text: str, enter: bool = False) -> None:
    """Type a string at the cursor (any characters, independent of keyboard layout),
    optionally followed by Enter."""
    for ch in text:
        for down in (True, False):
            ev = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
            Quartz.CGEventSetFlags(ev, 0)
            Quartz.CGEventKeyboardSetUnicodeString(ev, len(ch.encode("utf-16-le")) // 2, ch)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)
        time.sleep(0.005)
    if enter:
        time.sleep(0.15)   # let the app take in the text (e.g. a slash-command menu) first
        hotkey("return")


def _post_key(code: int, down: bool, repeat: bool = False) -> None:
    ev = Quartz.CGEventCreateKeyboardEvent(None, code, down)
    Quartz.CGEventSetFlags(ev, 0)
    if repeat:
        Quartz.CGEventSetIntegerValueField(ev, Quartz.kCGKeyboardEventAutorepeat, 1)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


_held: dict[str, threading.Event] = {}
MAX_HOLD_S = 30   # safety: a lost "up" event must not type forever


def key_down(key: str) -> None:
    """Hold a key like a real keyboard: one press now, then auto-repeat (using the
    system's Key Repeat settings) until key_up(key)."""
    key_up(key)
    code, stop = KEYCODES[key], threading.Event()
    _held[key] = stop
    _post_key(code, True)

    def repeat() -> None:
        delay, interval = AppKit.NSEvent.keyRepeatDelay(), AppKit.NSEvent.keyRepeatInterval()
        left = MAX_HOLD_S - delay
        if not stop.wait(delay):
            while left > 0 and not stop.wait(interval):
                _post_key(code, True, repeat=True)
                left -= interval
        _post_key(code, False)

    threading.Thread(target=repeat, daemon=True).start()


def key_up(key: str) -> None:
    stop = _held.pop(key, None)
    if stop:
        stop.set()


def release_all() -> None:
    for key in list(_held):
        key_up(key)


def scroll(lines: int, horizontal: bool = False) -> None:
    """Positive = up/left... negative = down/right, like a mouse wheel."""
    if horizontal:
        ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 2, 0, lines)
    else:
        ev = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 1, lines)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, ev)


def osascript(script: str) -> str:
    return subprocess.run(["osascript", "-e", script], capture_output=True, text=True).stdout.strip()


def volume(step: int) -> None:
    osascript(f"set volume output volume ((output volume of (get volume settings)) + {step})")


def toggle_mute() -> None:
    osascript("set volume output muted (not (output muted of (get volume settings)))")


def open_app(name: str) -> None:
    subprocess.Popen(["open", "-a", name])


def open_url(url: str) -> None:
    subprocess.Popen(["open", url])


def shortcut(name: str) -> None:
    """Run a Shortcuts.app shortcut by name."""
    subprocess.Popen(["shortcuts", "run", name])


def copy_image_file(path: str) -> None:
    """Put an image file on the clipboard (as PNG) so ⌘V pastes it anywhere."""
    osascript(f'set the clipboard to (read (POSIX file "{path}") as «class PNGf»)')


_CHROME_FLIP = '''
on run argv
  set prevKey to item 1 of argv
  tell application "Google Chrome"
    set w to front window
    set curKey to (id of active tab of w) as text
    set n to count of tabs of w
    set target to 0
    if prevKey is not "" and prevKey is not curKey then
      repeat with i from 1 to n
        if ((id of tab i of w) as text) is prevKey then set target to i
      end repeat
    end if
    if target is 0 then set target to ((active tab index of w) mod n) + 1
    set active tab index of w to target
    return curKey
  end tell
end run'''

_SAFARI_FLIP = '''
on run argv
  set prevKey to item 1 of argv
  tell application "Safari"
    set w to front window
    set curKey to URL of current tab of w
    set n to count of tabs of w
    set target to 0
    if prevKey is not "" and prevKey is not curKey then
      repeat with i from 1 to n
        if (URL of tab i of w) is prevKey then set target to i
      end repeat
    end if
    if target is 0 then set target to ((index of current tab of w) mod n) + 1
    set current tab of w to tab target of w
    return curKey
  end tell
end run'''

_flip_prev: dict[str, str] = {}


def frontmost_app() -> str:
    return osascript('tell application "System Events" to get name of first application process whose frontmost is true')


def flip_tab(default_browser: str = "Google Chrome") -> None:
    """Each press jumps between two tabs: the current one and the one you were on
    at the previous press (first press: the next tab to the right).
    Works on the frontmost browser (Chrome or Safari); otherwise brings default_browser forward."""
    app = frontmost_app()
    if app not in ("Google Chrome", "Safari"):
        app = default_browser
        osascript(f'tell application "{app}" to activate')
    script = _CHROME_FLIP if app == "Google Chrome" else _SAFARI_FLIP
    r = subprocess.run(["osascript", "-e", script, _flip_prev.get(app, "")],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    _flip_prev[app] = r.stdout.strip()


def copy_text(text: str) -> None:
    subprocess.run(["pbcopy"], input=text, text=True)
