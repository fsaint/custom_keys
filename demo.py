"""Draw numbered tiles on the 6 LCD keys, then log every event.

Usage: .venv/bin/python demo.py [seconds]
"""
import sys, time
from PIL import Image, ImageDraw, ImageFont
from n3 import N3

COLORS = [(220, 50, 50), (240, 150, 30), (230, 210, 40), (60, 180, 80), (50, 120, 220), (150, 70, 200)]


def tile(n: int, rgb) -> Image.Image:
    img = Image.new("RGB", (120, 120), rgb)
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 80)
    except OSError:
        font = ImageFont.load_default()
    d.text((60, 60), str(n), fill="white", font=font, anchor="mm")
    d.rectangle([0, 0, 119, 20], fill="black")   # black bar marks the TOP edge
    return img


deck = N3()
for k in range(1, 7):
    deck.set_key_image(k, tile(k, COLORS[k - 1]))
print("images sent -- press/turn everything", flush=True)

end = time.time() + (float(sys.argv[1]) if len(sys.argv) > 1 else 120)
while time.time() < end:
    ev = deck.read_event()
    if ev:
        print(f"{time.strftime('%X')}  {ev.control:8} {ev.kind:7} delta={ev.delta:+d} code=0x{ev.code:02x} raw={ev.raw[:12].hex(' ')}", flush=True)
deck.close()
