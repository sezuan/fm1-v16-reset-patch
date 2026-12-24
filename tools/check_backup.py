#!/usr/bin/env python3
"""What would Reset Patches restore? Reads a V16 flash dump, changes nothing.

usage: check_backup.py DUMP.bin

Every stored voice has a backup copy next to it, and Reset Patches copies the backup over the
voice. This lists the backups of each bank.
"""
import sys

from fwsc import FLASH_SIZE, bank_store, voice_name, voices


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    with open(sys.argv[1], "rb") as f:
        flash = f.read()
    if len(flash) != FLASH_SIZE:
        sys.exit("error: the dump is not 1 MiB")
    store = bank_store(flash)
    if not any(b in store for b in range(4)):
        sys.exit("no V16 bank store found (V16 creates it when it first starts)")
    for b in range(4):
        if b not in store:
            print(f"Bank {'ABCD'[b]}: not in the store")
            continue
        seq, slot, payload = store[b]
        v = voices(payload)
        names = [voice_name(x[1]) for x in v]
        changed = sum(x[0] != x[1] for x in v)
        print(f"Bank {'ABCD'[b]} (slot {slot}, sequence {seq}): a reset would change {changed} of 32 voices")
        if len({x[1] for x in v}) == 1:
            print(f"  WARNING: all 32 backups are the same voice, {names[0].strip()!r}")
        for i in range(0, 32, 4):
            print("  " + "  ".join(f"{b * 32 + i + k + 1:03d} {names[i + k]}" for k in range(4)))


if __name__ == "__main__":
    main()
