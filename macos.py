"""macOS actions the N3 can trigger: keystrokes, scrolling, volume, apps, clipboard.

Keystrokes and scrolling need Accessibility permission for the app that runs
this script (System Settings > Privacy & Security > Accessibility > your terminal).
"""
import json
import os
import subprocess
import threading
import time
from pathlib import Path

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


def exit_and_close_iterm_tab(wait: float = 2.0) -> None:
    """Type /exit into the focused iTerm session, then close that same tab after `wait` seconds.

    The session id is captured first, so switching windows during the wait cannot close the
    wrong tab. Runs in a thread so the deck stays responsive while it waits.
    """
    if frontmost_app() != "iTerm2":
        return
    sid = osascript('tell application "iTerm2" to id of current session of current window')
    if not sid:
        return
    type_text("/exit", enter=True)

    def close_later():
        time.sleep(wait)
        osascript(f'''tell application "iTerm2"
    repeat with w in windows
        repeat with t in tabs of w
            repeat with s in sessions of t
                if id of s is "{sid}" then
                    close t
                    return
                end if
            end repeat
        end repeat
    end repeat
end tell''')

    threading.Thread(target=close_later, daemon=True).start()


_TERM_MARK = "user.deckTerminal"   # iTerm2 session variable that marks the split we opened

# Closes the marked split in the front tab and answers "closed", or answers the tty of the
# focused session ("/dev/ttys012") when there is no split to close.
_TERM_CLOSE = f'''tell application "iTerm2"
  set t to current tab of current window
  repeat with s in sessions of t
    set mark to ""
    try
      tell s to set mark to (variable named "{_TERM_MARK}") as text
    end try
    if mark is "1" then
      close s
      return "closed"
    end if
  end repeat
  return tty of current session of t
end tell'''

# argv: fraction of the tab's height, folder to start in (or ""). Cuts the split under the
# focused session, marks it and puts the cursor in it.
_TERM_OPEN = f'''on run argv
  set frac to (item 1 of argv) as real
  set theDir to item 2 of argv
  tell application "iTerm2"
    set w to current window
    set s to current session of current tab of w
    tell s to set theNew to (split horizontally with same profile)
    tell theNew to set variable named "{_TERM_MARK}" to "1"
    -- Setting one pane's rows resizes the window, so set both: shrink the new pane first
    -- (window never grows past the screen), grow the top back, then pin the exact bounds.
    try
      set theBounds to bounds of w
      set total to (rows of s) + (rows of theNew)
      set want to round (total * frac)
      if want < 3 then set want to 3
      set rows of theNew to want
      set rows of s to (total - want)
      set bounds of w to theBounds
    end try
    if theDir is not "" then tell theNew to write text "cd " & quoted form of theDir & " && clear"
    tell theNew to select
  end tell
end run'''


def _tty_cwd(tty: str) -> str:
    """Working folder of whatever runs in the foreground of a tty (e.g. claude), or ""."""
    ps = subprocess.run(["ps", "-t", tty.replace("/dev/", ""), "-o", "pid=,stat="],
                        capture_output=True, text=True).stdout
    pids = [pid for pid, stat in (line.split()[:2] for line in ps.splitlines() if line.strip()) if "+" in stat]
    if not pids:
        return ""
    out = subprocess.run(["lsof", "-a", "-d", "cwd", "-Fn", "-p", pids[-1]], capture_output=True, text=True).stdout
    return next((line[1:] for line in out.splitlines() if line.startswith("n")), "")


def toggle_iterm_terminal(fraction: float = 0.2) -> None:
    """One press opens a small shell under the focused iTerm session (same folder, the bottom
    `fraction` of the tab) and focuses it; the next press in that tab closes it again."""
    if frontmost_app() != "iTerm2":
        return
    r = subprocess.run(["osascript", "-e", _TERM_CLOSE], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    tty = r.stdout.strip()
    if tty == "closed":
        return
    r = subprocess.run(["osascript", "-e", _TERM_OPEN, str(fraction), _tty_cwd(tty)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())



_COLOR_MARK = "user.deckColor"   # iTerm2 session variable: fallback state when Claude's color can't be read

# Answers "<mark> <tty>" for the focused session, e.g. "1 /dev/ttys012" ("" mark if never set).
_COLOR_SESSION = f'''tell application "iTerm2"
  set s to current session of current window
  set mark to ""
  try
    tell s to set mark to (variable named "{_COLOR_MARK}") as text
  end try
  return mark & " " & (tty of s)
end tell'''

_COLOR_SET_MARK = f'''on run argv
  tell application "iTerm2" to tell current session of current window to set variable named "{_COLOR_MARK}" to (item 1 of argv)
end run'''

CLAUDE_DIR = Path.home() / ".claude"


# The colors /color accepts, in the order the key hands them out, with the iTerm tab tint for each.
CLAUDE_COLORS = {
    "red": (200, 60, 60), "blue": (40, 110, 200), "green": (30, 150, 90), "yellow": (210, 180, 30),
    "purple": (130, 80, 200), "orange": (220, 120, 30), "pink": (220, 90, 160), "cyan": (30, 170, 190),
}


def _transcript_color(sid: str) -> str:
    """Last /color set in a session's transcript ({"type": "agent-color"} entries), or "default"."""
    color = "default"
    for transcript in (CLAUDE_DIR / "projects").glob(f"*/{sid}.jsonl"):
        with open(transcript, encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"agent-color"' in line:
                    try:
                        color = json.loads(line).get("agentColor") or "default"
                    except ValueError:
                        pass
        break
    return color


def _session_id(pid: str) -> str | None:
    try:
        return json.loads((CLAUDE_DIR / "sessions" / f"{pid}.json").read_text())["sessionId"]
    except (OSError, ValueError, KeyError):
        return None


def _claude_session(tty: str) -> tuple[str, str] | None:
    """(pid, session id) of the Claude Code session in the foreground of `tty`, or None."""
    ps = subprocess.run(["ps", "-t", tty.replace("/dev/", ""), "-o", "pid=,stat=,comm="],
                        capture_output=True, text=True).stdout
    for f in (line.split(None, 2) for line in ps.splitlines() if line.strip()):
        if len(f) == 3 and "+" in f[1] and Path(f[2]).name == "claude":
            sid = _session_id(f[0])
            if sid:
                return f[0], sid
    return None


def _colors_in_use(skip_pid: str = "") -> dict[str, int]:
    """How many other live Claude Code sessions use each color."""
    used: dict[str, int] = {}
    for f in (CLAUDE_DIR / "sessions").glob("*.json"):
        pid = f.stem
        if not pid.isdigit() or pid == skip_pid:
            continue
        try:
            os.kill(int(pid), 0)        # still running?
        except ProcessLookupError:
            continue
        except PermissionError:
            pass
        sid = _session_id(pid)
        if sid:
            c = _transcript_color(sid)
            if c != "default":
                used[c] = used.get(c, 0) + 1
    return used


def _free_color(skip_pid: str = "") -> str:
    """The first color no other session uses; if all are taken, the least used one."""
    used = _colors_in_use(skip_pid)
    return min(CLAUDE_COLORS, key=lambda c: used.get(c, 0))   # ties keep CLAUDE_COLORS order


def toggle_claude_color() -> None:
    """Toggle the color of the focused Claude Code session in iTerm. Reads the session's real
    /color first: if it has one, types `/color default` and resets the tab; if not, picks a
    color no other running session uses (the least used one if all are taken), types
    `/color <it>` and tints the iTerm tab to match.

    If the Claude session can't be found, falls back to a flag kept on the iTerm session."""
    if frontmost_app() != "iTerm2":
        return
    r = subprocess.run(["osascript", "-e", _COLOR_SESSION], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    mark, tty = r.stdout.rstrip("\n").split(" ", 1)
    session = _claude_session(tty)
    if session:
        colored = _transcript_color(session[1]) != "default"
    else:
        colored = mark == "1"
    on = not colored
    name = _free_color(session[0] if session else "") if on else "default"
    subprocess.run(["osascript", "-e", _COLOR_SET_MARK, "1" if on else "0"], capture_output=True)
    type_text(f"/color {name}", enter=True)
    # iTerm2's tab-color escape, written straight to the session's tty so it reaches iTerm
    # even while Claude Code owns the screen.
    if on:
        seq = "".join(f"\033]6;1;bg;{c};brightness;{v}\a"
                      for c, v in zip(("red", "green", "blue"), CLAUDE_COLORS[name]))
    else:
        seq = "\033]6;1;bg;*;default\a"
    try:
        with open(tty, "w") as f:
            f.write(seq)
    except OSError:
        pass   # the prompt bar still changed; only the tab tint is lost
