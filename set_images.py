"""Set images on the N3's 6 LCD keys.

Usage:
  .venv/bin/python set_images.py 1=icons/mail.png 4=icons/zoom.jpg
  .venv/bin/python set_images.py 2=#ff8800        # solid color
  .venv/bin/python set_images.py clear            # blank all keys
  .venv/bin/python set_images.py clear=3          # blank key 3

Images persist on the device after this script exits (until power loss or
another app overwrites them).
"""
import sys
from n3 import N3

deck = N3()
for arg in sys.argv[1:]:
    if arg == "clear":
        deck.clear_key(0)
    elif arg.startswith("clear="):
        deck.clear_key(int(arg.split("=")[1]))
    else:
        key, src = arg.split("=", 1)
        key = int(key)
        assert 1 <= key <= 6, "key must be 1..6"
        if src.startswith("#"):
            deck.set_key_color(key, tuple(int(src[i:i + 2], 16) for i in (1, 3, 5)))
        else:
            deck.set_key_image(key, src)
    print("ok:", arg)
deck.close()
