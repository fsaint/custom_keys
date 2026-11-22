"""Mirabox N3 (rev.2, VID 0x6603 PID 0x1003) driver for macOS/Linux.

Protocol: mirajazz v3 (same family as Ajazz AKP03 / SOOMFON SE).
  OUT: 1025 bytes = report-id 0x00 + 1024 data, commands start with b"CRT\\0\\0"
  IN : up to 512 bytes, events start with b"ACK"; byte 9 = control code,
       byte 10 = state (1 down / 0 up). Knob turns arrive as single codes.
  Key images: JPEG, 60x60, sent with BAT then raw 1024-byte chunks, then STP.
"""
from __future__ import annotations

import io
import threading
import time
from dataclasses import dataclass
from typing import Callable

import hid
from PIL import Image

VID, PID = 0x6603, 0x1003
PKT = 1024

# ---- control map (byte 9 of ACK report) -------------------------------------
KEYS = {1: "key1", 2: "key2", 3: "key3", 4: "key4", 5: "key5", 6: "key6",   # LCD keys
        0x25: "button1", 0x30: "button2", 0x31: "button3",               # plain buttons
        0x33: "knob1", 0x35: "knob2", 0x34: "knob3"}                      # knob presses
TURNS = {0x90: ("knob1", -1), 0x91: ("knob1", +1),
         0x50: ("knob2", -1), 0x51: ("knob2", +1),
         0x60: ("knob3", -1), 0x61: ("knob3", +1)}


@dataclass
class Event:
    control: str          # "key1".."key6", "button1".."button3", "knob1".."knob3"
    kind: str             # "down" | "up" | "turn" | "unknown"
    delta: int = 0        # +1 clockwise / -1 counter-clockwise for "turn"
    code: int = 0         # raw byte-9 code
    raw: bytes = b""


class N3:
    IMAGE_SIZE = (60, 60)
    IMAGE_ROTATE = 270    # degrees PIL rotates the image before encoding

    def __init__(self, brightness: int = 80) -> None:
        self.lock = threading.Lock()
        self._running = False
        self.brightness = brightness
        self.on_reconnect: Callable[[], None] | None = None   # e.g. re-send key images
        self._open()

    def _open(self) -> None:
        devs = [d for d in hid.enumerate(VID, PID) if d["usage_page"] == 0xFFA0]
        if not devs:
            raise RuntimeError("Mirabox N3 (6603:1003) not found")
        self.dev = hid.device()
        self.dev.open_path(devs[0]["path"])
        self._last_io = time.time()
        self.wake()
        self.set_brightness(self.brightness)

    def reconnect(self, retry_s: float = 1.0) -> None:
        """Block until the device is back (it can drop off USB and re-enumerate)."""
        try:
            self.dev.close()
        except Exception:
            pass
        while True:
            try:
                self._open()
                break
            except (RuntimeError, OSError):
                time.sleep(retry_s)
        if self.on_reconnect:
            self.on_reconnect()

    # ---- low level -----------------------------------------------------------
    def _send(self, payload: bytes) -> None:
        with self.lock:
            self.dev.write(b"\x00" + payload.ljust(PKT, b"\x00"))
            self._last_io = time.time()

    def _cmd(self, tail: bytes) -> None:
        self._send(b"CRT\x00\x00" + tail)

    # ---- device commands -------------------------------------------------------
    def wake(self) -> None:            self._cmd(b"DIS")
    def keep_alive(self) -> None:      self._cmd(b"CONNECT")
    def sleep(self) -> None:           self._cmd(b"HAN")
    def refresh(self) -> None:         self._cmd(b"STP")

    def set_brightness(self, pct: int) -> None:
        self._cmd(b"LIG\x00\x00" + bytes([max(0, min(100, pct))]))

    def clear_key(self, key: int) -> None:
        """key 1..6, or 0 to clear all keys."""
        self._cmd(b"CLE\x00\x00\x00" + bytes([0xFF if key == 0 else key]))
        self.refresh()

    def set_key_image(self, key: int, image: Image.Image | str) -> None:
        """key 1..6. image: PIL Image or path to any image file."""
        if isinstance(image, str):
            image = Image.open(image)
        img = image.convert("RGB").resize(self.IMAGE_SIZE, Image.LANCZOS).rotate(self.IMAGE_ROTATE)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=90)
        data = buf.getvalue()
        with self.lock:
            hdr = b"CRT\x00\x00BAT\x00\x00" + bytes([(len(data) >> 8) & 0xFF, len(data) & 0xFF, key])
            self.dev.write(b"\x00" + hdr.ljust(PKT, b"\x00"))
            for off in range(0, len(data), PKT):
                self.dev.write(b"\x00" + data[off:off + PKT].ljust(PKT, b"\x00"))
        self.refresh()

    def set_key_color(self, key: int, rgb: tuple[int, int, int]) -> None:
        self.set_key_image(key, Image.new("RGB", self.IMAGE_SIZE, rgb))

    # ---- events ------------------------------------------------------------------
    @staticmethod
    def decode(raw: bytes) -> Event | None:
        if raw[:3] != b"ACK" or len(raw) < 11 or raw[9] == 0:
            return None
        code, state = raw[9], raw[10]
        if code in TURNS:
            name, d = TURNS[code]
            return Event(name, "turn", d, code, raw)
        if code in KEYS:
            return Event(KEYS[code], "down" if state else "up", 0, code, raw)
        return Event(f"0x{code:02x}", "unknown", 0, code, raw)

    def read_event(self, timeout_ms: int = 200) -> Event | None:
        try:
            data = self.dev.read(512, timeout_ms)
            if time.time() - self._last_io > 10:   # device sleeps without traffic
                self.keep_alive()
        except OSError:
            self.reconnect()                       # unplugged / re-enumerated
            return None
        return self.decode(bytes(data)) if data else None

    def run(self, callback: Callable[[Event], None]) -> None:
        self._running = True
        while self._running:
            ev = self.read_event()
            if ev:
                callback(ev)

    def stop(self) -> None:
        self._running = False

    def close(self) -> None:
        self.stop()
        self.dev.close()
