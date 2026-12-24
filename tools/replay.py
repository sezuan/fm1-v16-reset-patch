#!/usr/bin/env python3
"""Replay a reproduce.py run in the patched fm1-emu and report r0 at the points that decide.

usage: replay.py --emu FM1-EMU --fwsc PACKAGE.fwsc --run DIR

FM1-EMU is fm1-emu 0.6.0 built with patches/fm1-emu-0.6.0-raw-flash-fwsc.patch, PACKAGE the one
the run was made with, DIR its --out. The run is compiled up to just before the reset and stepped
from there. The full output goes to DIR/replay/out.txt.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

BUTTONS = {n: i for i, n in enumerate(
    "OCT- OCT+ FX SEL ENV LFO EDIT GLO HOME SAVE ARP SEQ PLAY REC".split())}
ENCODERS = dict(SELECT=0, ALGORITHM=1, K1=2, K2=3, K3=4, K4=5, PRESETS=6)
POINTS = [
    (0x0200EE1E, "ready flag (0 = not ready)"),
    (0x0200EE26, "store check (0 = ok)"),
    (0x0200EC62, "lock (0 = taken)"),
    (0x020551DA, "heap growth: bytes asked for"),
    (0x0205523A, "heap growth: result (ffffffff = refused)"),
    (0x0200EC6E, "malloc(0x2760) (0 = failed)"),
    (0x0200EC80, "bank read (0 = ok, 1 = not stored)"),
    (0x0200ECDC, "bank write (0 = success)"),
    (0x0200EE30, "reset as a whole (0 = success)"),
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--emu", required=True)
    ap.add_argument("--fwsc", required=True)
    ap.add_argument("--run", required=True)
    ap.add_argument("--window", type=int, default=400, help="ms to step after the confirming input")
    a = ap.parse_args()
    emu, fwsc, run = map(os.path.abspath, (a.emu, a.fwsc, a.run))
    keys, last = [], 0
    for t, what, arg in json.load(open(os.path.join(run, "inputs.json"))):
        last = t
        if what in BUTTONS:
            keys.append(f"{t}-{t + 100}:k{BUTTONS[what]}")
        elif what == "KEY":
            keys.append(f"{t}-{t + 200}:k{arg}")
        else:
            keys.append(f"{t}:enc{ENCODERS[what]}:{arg:+d}")
    d = os.path.join(run, "replay")
    os.makedirs(os.path.join(d, "work"), exist_ok=True)
    chip = os.path.join(d, "chip.bin")
    shutil.copyfile(os.path.join(run, "start.bin"), chip)
    env = dict(os.environ, FM1_FAST_TO=str(last - 60), FM1_BREAK_MAX="500",
               FM1_BREAK_PCS=",".join(f"{p:08x}" for p, _ in POINTS))
    out = os.path.join(d, "out.txt")
    hits = {p: [] for p, _ in POINTS}
    with open(out, "w") as log:
        p = subprocess.Popen([emu, "--fwsc", fwsc, "--raw-flash", chip, "--ms", str(last + a.window),
                              "--keys", ",".join(keys)],
                             cwd=d, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        laid = False
        for line in p.stdout:
            log.write(line)
            laid |= line.startswith("raw flash laid over the package")
            m = re.match(r"break c0 pc=0x([0-9a-f]+) .* r0-11=\[([0-9a-f]+),", line)
            if m:
                pc, r0 = int(m[1], 16), m[2]
                hits[pc].append(r0)
                print(f"0x{pc:08X}  r0={r0:<9} {dict(POINTS)[pc]}", flush=True)
                if pc == 0x0200EE30:        # the reset is over
                    p.kill()
                    break
        p.wait()
    if not laid:
        sys.exit(f"this fm1-emu does not apply --raw-flash with --fwsc: is it the patched build? See {out}")
    print()
    for pc in (0x0200EE1E, 0x0200EC6E, 0x0200ECDC):
        print(f"0x{pc:08X}  {'r0 = ' + ', '.join(hits[pc]) if hits[pc] else 'never hit':<14} {dict(POINTS)[pc]}")
    if not hits[0x0200EE1E]:
        sys.exit("the reset was not reached: check the run's PNGs, or raise --window")


if __name__ == "__main__":
    main()
