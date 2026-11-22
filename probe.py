"""Probe a Mirabox/HOTSPOTEK Stream Dock (VID 0x6603 PID 0x1003).

Wakes the device, then logs every raw input report from both HID interfaces
(vendor 0xFFA0 and the boot keyboard) to stdout and to probe_log.txt.

Usage: .venv/bin/python probe.py [seconds]
"""
import sys, threading, time, hid

VID, PID = 0x6603, 0x1003
PKT = 1024  # vendor interface output report size
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 90
log = open("probe_log.txt", "w")
lock = threading.Lock()
t0 = time.time()


def out(msg):
    line = f"{time.time() - t0:7.2f}  {msg}"
    with lock:
        print(line, flush=True)
        log.write(line + "\n"); log.flush()


def crt(dev, *payload):
    """Send a 'CRT\\0\\0' command, zero-padded to PKT (plus report-id 0)."""
    body = b"CRT\x00\x00" + b"".join(p if isinstance(p, bytes) else bytes(p) for p in payload)
    dev.write(b"\x00" + body.ljust(PKT, b"\x00"))


# Known codes (mirajazz v3 / soomfon driver), byte 9 of an ACK report
KNOWN = {**{i: f"LCD key {i}" for i in range(1, 7)},
         0x25: "button 1", 0x30: "button 2", 0x31: "button 3",
         0x33: "knob 1 press", 0x35: "knob 2 press", 0x34: "knob 3 press",
         0x90: "knob 1 left", 0x91: "knob 1 right",
         0x50: "knob 2 left", 0x51: "knob 2 right",
         0x60: "knob 3 left", 0x61: "knob 3 right"}


def reader(dev, name):
    while time.time() - t0 < DURATION:
        data = dev.read(PKT, 200)
        if data:
            raw = bytes(data)
            trimmed = raw.rstrip(b"\x00")
            decoded = ""
            if raw[:3] == b"ACK" and len(raw) > 10:
                code, state = raw[9], raw[10]
                decoded = f"  => code=0x{code:02x} state={state} {KNOWN.get(code, '?? UNKNOWN')}"
            out(f"[{name}] len={len(raw)} hex={trimmed[:16].hex(' ')}{decoded}")


def main():
    infos = hid.enumerate(VID, PID)
    vendor_path = next(d["path"] for d in infos if d["usage_page"] == 0xFFA0)
    kbd_path = next((d["path"] for d in infos if d["usage_page"] == 1), None)

    v = hid.device(); v.open_path(vendor_path)
    out(f"opened vendor iface: {v.get_manufacturer_string()} / {v.get_product_string()} / {v.get_serial_number_string()}")
    threads = [threading.Thread(target=reader, args=(v, "VENDOR"), daemon=True)]

    if kbd_path:
        try:
            k = hid.device(); k.open_path(kbd_path)
            out("opened keyboard iface")
            threads.append(threading.Thread(target=reader, args=(k, "KBD"), daemon=True))
        except OSError as e:
            out(f"keyboard iface not readable ({e}); grant Input Monitoring to the terminal to see it")

    for t in threads: t.start()

    crt(v, b"DIS")              # wake display
    crt(v, b"LIG\x00\x00", [80])  # brightness 80%
    crt(v, b"CONNECT")          # keep-alive / handshake
    out("sent DIS / LIG 80 / CONNECT -- press every key and turn/press every knob now")

    while time.time() - t0 < DURATION:
        time.sleep(10)
        try: crt(v, b"CONNECT")
        except OSError as e: out(f"write failed: {e}")
    out("done")


if __name__ == "__main__":
    main()
