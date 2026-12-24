#!/usr/bin/env python3
"""Run Reset Patches in fm1-live, headless, and save the LCD after every input.

usage: reproduce.py --live FM1-LIVE --fwsc PACKAGE.fwsc --out DIR
                    [--dump DUMP.bin] [--state idle|boot|played] [--bank A|B|C|D] [--port 8137]

Without --dump the package first boots once on its own, which gives the flash of a clean install.
With a dump, the package's app image is laid over it first (as fm1-install.py does). The dump
itself is only read. DIR gets:
  start.bin    the flash the run started from (tools/replay.py uses it)
  flash.bin    the flash afterwards
  NN-*.png     the LCD after each input
  inputs.json  the inputs with their emulated times
Needs the Python package websockets.
"""
import argparse
import base64
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import zlib

from websockets.sync.client import connect

from fwsc import FwscError, Package, bank_store, voices
import importlib
install = importlib.import_module("fm1-install").install

BUTTONS = {n: i for i, n in enumerate(
    "OCT- OCT+ FX SEL ENV LFO EDIT GLO HOME SAVE ARP SEQ PLAY REC".split())}
ENCODERS = dict(SELECT=0, ALGORITHM=1, K1=2, K2=3, K3=4, K4=5, PRESETS=6)


def write_png(path, w, h, rgba, scale=2):
    rows = b""
    for y in range(h):
        line = rgba[y * w * 4:(y + 1) * w * 4]
        rows += (b"\0" + b"".join(line[x * 4:x * 4 + 3] * scale for x in range(w))) * scale

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w * scale, h * scale, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


class Live:
    """fm1-live --headless --remote (see "Remote control" in the fm1-emu README)."""

    def __init__(self, live, fwsc, flash, out, port):
        self.out, self.n, self.inputs = out, 0, []
        self.log_path = os.path.join(out, "fm1-live.log")
        self.log = open(self.log_path, "w")
        self.proc = subprocess.Popen(
            [live, "--fwsc", fwsc, "--flash", flash, "--headless", "--remote", str(port)],
            cwd=out, stdout=self.log, stderr=subprocess.STDOUT)
        for _ in range(100):
            if self.proc.poll() is not None:
                break
            try:
                self.ws = connect(f"ws://127.0.0.1:{port}", max_size=None)
                return
            except OSError:
                time.sleep(0.1)
        self.proc.kill()
        sys.exit("fm1-live did not start:\n" + open(self.log_path).read())

    def call(self, method, **params):
        self.ws.send(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))
        r = json.loads(self.ws.recv())
        if "error" in r:
            raise RuntimeError(r["error"]["message"])
        return r["result"]

    def ms(self):
        s = self.call("FM1.getEngineState")
        if s["halted"]:
            raise RuntimeError("the firmware halted, see fm1-live.log")
        return s["ms"]

    def wait_until(self, ms):
        while self.ms() < ms:
            time.sleep(0.01)

    def wait(self, ms):
        self.wait_until(self.ms() + ms)

    def shot(self, label):
        r = self.call("FM1.getLcd")
        path = os.path.join(self.out, f"{self.n:02d}-{label}.png")
        self.n += 1
        write_png(path, r["w"], r["h"], base64.b64decode(r["data"]))
        print(f"{self.ms():7d} ms  {os.path.basename(path)}")

    def do(self, what, arg=None, settle=450):
        self.inputs.append((self.ms(), what, arg))
        if what in BUTTONS:
            self.call("FM1.pressButton", id=BUTTONS[what], ms=100)
        elif what == "KEY":
            self.call("FM1.pressButton", id=arg, ms=200)
        else:
            self.call("FM1.turnEncoder", encoder=ENCODERS[what], clicks=arg)
        self.wait(settle)
        self.shot(what + ("" if arg is None else f"{arg}" if what == "KEY" else f"{arg:+d}"))

    def quit(self):
        self.call("FM1.quit")
        self.proc.wait(30)
        self.log.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", required=True)
    ap.add_argument("--fwsc", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dump")
    ap.add_argument("--state", choices=["idle", "boot", "played"], default="idle")
    ap.add_argument("--bank", choices=list("ABCD"), default="C")
    ap.add_argument("--port", type=int, default=8137)
    a = ap.parse_args()
    live, fwsc, out = map(os.path.abspath, (a.live, a.fwsc, a.out))
    if os.path.exists(out):
        sys.exit(f"{out} exists already, choose a new directory")
    start, flash = os.path.join(out, "start.bin"), os.path.join(out, "flash.bin")
    if a.dump:
        with open(fwsc, "rb") as f, open(a.dump, "rb") as g:
            image = install(Package(f.read()), g.read())[0]
        os.makedirs(out)
        with open(start, "wb") as f:
            f.write(image)
    else:
        os.makedirs(out)
        print("first boot of a clean install ...")
        m = Live(live, fwsc, start, out, a.port)
        m.wait_until(8000)
        m.quit()
    shutil.copyfile(start, flash)

    m = Live(live, fwsc, flash, out, a.port)
    try:
        if a.state == "boot":
            m.wait_until(600)               # the UI takes input from about here
        else:
            m.wait_until(5000)
            m.shot("boot")
        if a.state == "played":
            for k in (14, 21, 25, 28, 40):
                m.do("KEY", k)
            for c in (1, 3, -2, 10):
                m.do("PRESETS", c)
                m.do("KEY", 21)
            m.wait(4000)
        settle = 250 if a.state == "boot" else 450
        m.do("GLO", settle=settle)
        m.do("SELECT", 4, settle)           # page 5/5
        m.do("K2", 1, settle)               # opens Reset Patches
        m.do("K" + str("ABCD".index(a.bank) + 1), 1, settle)
        m.do("SELECT", 1, 700)              # confirms
        m.wait(3000)
        m.shot("after")
        m.quit()
    except BaseException:
        m.proc.kill()
        raise
    with open(os.path.join(out, "inputs.json"), "w") as f:
        json.dump(m.inputs, f)

    before, after = (open(p, "rb").read() for p in (start, flash))
    print(next((x for x in open(m.log_path).read().splitlines() if x.startswith("flash:")), "flash: not reported"))
    b = "ABCD".index(a.bank)
    old, new = bank_store(before).get(b), bank_store(after).get(b)
    if not new or (old and new[0] == old[0]):
        print(f"RESULT: bank {a.bank} was NOT written (look at the last PNG)")
    elif not old:
        print(f"RESULT: bank {a.bank} was written (a clean install has no stored copy to compare with)")
    else:
        want = [(v[1], v[1], v[2]) for v in voices(old[2])]
        ok = voices(new[2]) == want
        print(f"RESULT: bank {a.bank} was written, sequence {old[0]} -> {new[0]}; "
              f"every voice equals its stored backup: {'yes' if ok else 'NO'}")


if __name__ == "__main__":
    try:
        main()
    except (FwscError, OSError, RuntimeError) as e:
        sys.exit(f"error: {e}")
