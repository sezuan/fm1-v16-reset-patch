# AGENTS.md

Instructions for AI coding agents working in this repository. Humans: see [README.md](README.md).

## What this is

A one-instruction fix for "Reset Patches" in the M-VAVE FM-1's stock V16 firmware, and the tools
that found and verify it. All results are from the emulator (fm1-emu 0.6.0). Nothing here has been
confirmed on hardware.

## Rules

- **Never commit firmware or anything taken from it**: `.fwsc` files (original or patched), flash
  dumps, RAM dumps, XIP windows, long disassembly listings. `.gitignore` covers the usual names;
  check `git status` anyway. Quoting single instructions is fine.
- Flash dumps are private data (unit ID, Bluetooth address and pairings, the user's sounds). Never
  upload them.
- Work on copies. `fm1-live --flash FILE` writes back to FILE when it ends.
- Never run `m-flasher` or anything else that writes to a real device unless the user explicitly
  asks for exactly that.
- Report what you observed. Keep emulator results and hardware results apart, and say what was not
  tested. A breakpoint that is never hit means an earlier step failed.
- `tools/apply_patch.py` must stay strict: exact input and output SHA-256, no "patch anyway" option.

## Checksums

| File | SHA-256 |
|---|---|
| `FM-1.fwsc`, V16, original | `d017fb65e70aca97ee29d944470c3515a74581df5c0576bf70de917c7b2b61d5` |
| `FM-1_016-resetfix.fwsc` | `0a5680d86a2a843adcc3e59b542e3b66e90b6bcefdfb5e49d1e3c37596408007` |

The original comes from <https://m-vave.com/download>. If it is missing, ask the user for it.

## Setup

```sh
pip install -r requirements.txt          # websockets, for tools/reproduce.py only
git clone --branch v0.6.0 https://github.com/joakimeriksson/fm1-emu.git
git -C fm1-emu apply ../patches/fm1-emu-0.6.0-raw-flash-fwsc.patch
cargo build --release --manifest-path fm1-emu/Cargo.toml -p fm1-emu
```

`fm1-live` 0.6.0 comes from the fm1-emu release page, or from the same checkout (`-p fm1-live`; it
needs the ALSA development files on Linux).

## Verify

```sh
python3 tools/apply_patch.py FM-1.fwsc FM-1_016-resetfix.fwsc
python3 tools/reproduce.py --live ./fm1-live --fwsc FM-1.fwsc --out run-stock
python3 tools/replay.py --emu fm1-emu/target/release/fm1-emu --fwsc FM-1.fwsc --run run-stock
python3 tools/reproduce.py --live ./fm1-live --fwsc FM-1_016-resetfix.fwsc --out run-fixed
python3 tools/replay.py --emu fm1-emu/target/release/fm1-emu --fwsc FM-1_016-resetfix.fwsc --run run-fixed
```

Expected:

| | `run-stock` | `run-fixed` |
|---|---|---|
| `reproduce.py` RESULT | bank C was NOT written, 0 erases / programs | bank C was written |
| LCD after the confirming input | "Bank C Not Reset" | "Bank Reset", on the Reset Patches tile |
| r0 at `0x0200EE1E` | 1 | 1 |
| r0 at `0x0200EC6E` | 0 | not 0 |
| r0 at `0x0200ECDC` | never hit | 0 |

Look at the PNGs as well; the RESULT line is computed from the flash, not from the LCD. `--out` has
to be a new directory. Runs use real time: about 20 s for `reproduce.py`; `replay.py` stops as soon
as the reset is over.

## Facts about V16

CPU addresses: XIP window `0x02000000` = flash `0x4000`, RAM `0x01C00000` (1 MiB).

| Address | What |
|---|---|
| `0x0200EE1E` | r0 = ready flag, read from `0x01C3402C`; 0 skips the reset |
| `0x0200EE26` | r0 = store check, has to be 0 |
| `0x0200EC36` | the reset function; r0 = bank 0-3 |
| `0x0200EC62` | r0 = lock, has to be 0 |
| `0x0200EC6E` | r0 = `malloc(0x2760)` |
| `0x0200EC80` | r0 = bank read: 0 ok, 1 = no stored copy (then built-in sounds are used) |
| `0x0200ECDC` | r0 = bank write, 0 = success |
| `0x0200EE30` | r0 = result of the reset function |
| `0x0205527C` | `malloc` (dlmalloc), state at `0x01C33EE0` |
| `0x020551DA` | `sbrk`; r0 = bytes. Returns at `0x0205523A`. Limit `0x01C7FD2C`, break at `0x01C33574` |
| `0x02055136` | allocator setup; the patched instruction is at `0x0205517C` |

- The patched register is stored as both the page size and the granularity of dlmalloc.
- Bank store: six 12 KiB slots at flash `0xED000`. Slot head, 20 bytes: magic `0x32523744`,
  sequence u32, bank u16 (0-3 = A-D, 5 = patterns), length u16, two more words. The highest
  sequence of a bank counts. A write goes to another slot.
- A bank is 32 records of 315 bytes: current voice (128), its backup (128), 59 more bytes. The reset
  copies backup over current and leaves the 59 bytes alone.
- Package checksums, inside out: `app.bin` data and head, app area data (from +0x20 to its end,
  unscrambled) and head, flash image, entry table, header. All CRC-16, polynomial 0x1021, start 0.
  See `tools/fwsc.py`. `blimit.bin` is not understood and not changed.

## Panel, as the remote control numbers it

Buttons 0-13: OCT-, OCT+, FX, SEL, ENV, LFO, EDIT, GLO, HOME, SAVE, ARP, SEQ, PLAY, REC. Keys 14-40.
Encoders 0-6: SELECT, ALGORITHM, KNOB1 to KNOB4, PRESETS.
Reset bank C: GLO, SELECT +4, KNOB2 +1, KNOB3 +1, SELECT +1. In the panel KNOB1-4 choose bank A-D.

## Pitfalls

- `fm1-live --fwsc NEW --flash OLD-DUMP` runs the dump's old firmware, although it reports the new
  package's name. Merge with `tools/fm1-install.py` first. `tools/reproduce.py --dump` does so.
- Unpatched fm1-emu ignores `--raw-flash` when `--fwsc` is given.
- Without `FM1_FAST_TO`, fm1-emu steps every instruction; a few emulated seconds take many minutes.
- A clean boot of the package formats its storage. Flash writes alone do not prove a reset worked.
- PRESETS turns depend on timing, so a replay of `--state played` can end on another preset.
- V16 converts V15 data only when it finds no slots of its own. See
  [V16-DATA-MIGRATION.md](V16-DATA-MIGRATION.md).
- Several builds call themselves "015". Compare checksums, not version numbers.

## Changing the code

Python 3.8+, standard library only, except `websockets` in `reproduce.py`. No test suite: the
commands under Verify are the test. After changing `fwsc.py` or `apply_patch.py`, build the patched
package again; the SHA-256 check covers the whole format code.
