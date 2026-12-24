#!/usr/bin/env python3
"""Build the patched FM-1 V16 package from M-VAVE's original.

usage: apply_patch.py FM-1.fwsc FM-1_016-resetfix.fwsc

Changes one instruction of app.bin (the heap grows in steps of 1024 instead of 4096 bytes) and
brings the checksums over it up to date. Refuses any input but the V16 package it was made for,
and checks the result against its known SHA-256.
"""
import os
import struct
import sys

from fwsc import FwscError, Package, app_start, chip_key, crc16, scramble, sha256, u16, u32

ORIGINAL = "d017fb65e70aca97ee29d944470c3515a74581df5c0576bf70de917c7b2b61d5"
PATCHED = "0a5680d86a2a843adcc3e59b542e3b66e90b6bcefdfb5e49d1e3c37596408007"
AT = 0x5517C                           # in the app area; the CPU sees it at 0x0205517C
OLD = bytes.fromhex("14e10030")        # r4 = r3 + 4096
NEW = bytes.fromhex("04e10034")        # r4 = r3 + 1024


def patch(data, old=OLD, new=NEW):
    p = Package(data)
    image = bytearray(p.image)
    start, key = app_start(image), chip_key(image)
    a = bytearray(scramble(image[start:], key))
    if a[0x30:0x37] != b"app.bin" or a[AT:AT + 4] != old:
        raise FwscError("the code to change is not where it should be")
    a[AT:AT + 4] = new
    # checksums, inside out: app.bin's data, its head, the area's data, the area's head
    off, size, area = u32(a, 0x24), u32(a, 0x28), u32(a, 8)
    struct.pack_into("<H", a, 0x22, crc16(a[off:off + size]))
    struct.pack_into("<H", a, 0x20, crc16(a[0x22:0x40]))
    struct.pack_into("<H", a, 0x02, crc16(a[0x20:area]))
    struct.pack_into("<H", a, 0x00, crc16(a[0x02:0x20]))
    image[start:] = scramble(a, key)
    p.replace_image(bytes(image))
    return p.to_bytes()


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    src, dst = sys.argv[1:]
    with open(src, "rb") as f:
        data = f.read()
    have = sha256(data)
    if have == PATCHED:
        sys.exit(f"{src} is already the patched package")
    if have != ORIGINAL:
        sys.exit(f"{src} is not the V16 package this patch is for\n  expected {ORIGINAL}\n  got      {have}")
    if os.path.exists(dst):
        sys.exit(f"{dst} exists already, not overwritten")
    # the same steps with nothing changed must give the original back
    if patch(data, OLD, OLD) != data:
        sys.exit("self-test failed: an unchanged rebuild differs from the original")
    out = patch(data)
    if sha256(out) != PATCHED:
        sys.exit(f"the result is not the expected package, nothing written (sha256 {sha256(out)})")
    with open(dst, "xb") as f:
        f.write(out)
    print(f"{dst}: ok, sha256 {PATCHED}")
    print(f"{sum(x != y for x, y in zip(data, out))} of {len(data)} bytes differ from the original")


if __name__ == "__main__":
    try:
        main()
    except (FwscError, OSError) as e:
        sys.exit(f"error: {e}")
