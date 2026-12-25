# FM-1 V16: "Reset Patches" fix

An unofficial patch for the stock **V16** firmware (`FM-1 016`) of the **M-VAVE FM-1**. In the
original, **GLO > page 5/5 > Reset Patches** always ended with "Bank C Not Reset" in our tests. With
the patch the reset works for all four banks.

## Disclaimer (a.k.a. "You Did This to Yourself")

> [!WARNING]
> This is an **unofficial** patch for the M-VAVE FM-1 firmware. It is not made, endorsed or supported by M-VAVE, so please don't send them your sad emails.

It is provided **"as is", with no warranty of any kind**. It might work. It might crash, hang, eat your presets, mangle your settings, make noises no FM algorithm was ever meant to make, or turn your pocket synth into a very small, very quiet paperweight.

### By flashing it, you agree that

- You read this. *(We both know you skimmed it.)*
- Anything that breaks is yours to keep.
- "But it worked on someone else's unit" is not a warranty.
- Going back to stock firmware is something you checked **before** flashing, not something you google afterwards with shaking hands.
- The author is not liable for damaged hardware, lost data, voided warranties, missed gigs, or the three hours you just spent tweaking a bass patch at 2 a.m.

> [!TIP]
> If any of this worries you, the solution is simple: **don't flash it.** Your FM-1 is perfectly happy the way it is. Probably.

![Left: the original says Bank C Not Reset. Right: the patched firmware says Bank Reset](docs/before-after.png)

> [!WARNING]
> **Tested in the [fm1-emu](https://github.com/joakimeriksson/fm1-emu) emulator only, not on a real
> FM-1.** Flashing firmware is at your own risk. Back up the whole flash first. This project is not
> affiliated with or endorsed by M-VAVE.

This repository does **not** contain any firmware. You download the original from M-VAVE, and the
script here builds the patched file from it.

## Contents

- [Install the patch](#install-the-patch)
- [What was fixed](#what-was-fixed)
- [What was tested](#what-was-tested)
- [Reproduce the debugging](#reproduce-the-debugging)
- [Repository layout](#repository-layout)

## Install the patch

You need Python 3.8 or newer. Building the file needs no other packages.

### 1. Get the original firmware

Download `FM-1.fwsc`, version V16 (2026-10-21), from the
[M-VAVE download page](https://www.m-vave.com/download) and check it:

```sh
sha256sum FM-1.fwsc                      # Linux
shasum -a 256 FM-1.fwsc                  # macOS
certutil -hashfile FM-1.fwsc SHA256      # Windows
```

| File | Size | SHA-256 |
|---|---|---|
| Original `FM-1.fwsc` | 718196 | `d017fb65e70aca97ee29d944470c3515a74581df5c0576bf70de917c7b2b61d5` |
| Patched `FM-1_016-resetfix.fwsc` | 718196 | `0a5680d86a2a843adcc3e59b542e3b66e90b6bcefdfb5e49d1e3c37596408007` |

M-VAVE replaces the file at the same address with each release. If your checksum differs, you have
another build, and the script refuses it.

### 2. Build the patched file

```sh
python3 tools/apply_patch.py FM-1.fwsc FM-1_016-resetfix.fwsc
```

The script checks both checksums itself. The original file is not changed.

### 3. Back up, and look at what a reset will restore

With [M-Flasher](https://github.com/jvitkauskas/m-flasher) and the FM-1 in download mode:

```sh
m-flasher backup
```

**Reset Patches does not necessarily bring back factory sounds.** Every stored voice has a backup
copy next to it, normally the last import, and the reset copies that backup over the voice. In one
of the flash dumps we looked at, all 96 backups of banks A to C were the same "PIANO 3" voice. A
reset there replaces the whole bank with it. If your backup was made while V16 was installed, you
can check it:

```sh
python3 tools/check_backup.py YOUR-BACKUP.bin
```

Coming from V15, or thinking of going back to it? Read
[V16-DATA-MIGRATION.md](V16-DATA-MIGRATION.md) first: installing only the V15 firmware breaks your
presets.

### 4. Install it

```sh
m-flasher firmware FM-1_016-resetfix.fwsc
```

M-Flasher shows what it is going to write before it does; read that first. To go back, install the
original `FM-1.fwsc` the same way, or restore the backup with `m-flasher restore YOUR-BACKUP.bin`.

M-VAVE's own updater, M-UPGRADE, was not tried. It may refuse the file: the package has a small
block (`blimit.bin`) whose purpose we do not know, and it is left as it was.

The patched firmware still shows version `016`.

## What was fixed

**Cause.** The reset needs a 10,080 byte buffer (`malloc(0x2760)`), and the heap is nearly full. No
free block is large enough, so the allocator (dlmalloc) asks for more memory, rounded up to whole
steps of 4,096 bytes:

| | Bytes |
|---|---|
| Largest free chunk / top chunk | 1,216 / 464 |
| Asked for, rounded up to 4,096 byte steps | 12,288 |
| Left below the heap's limit | 11,564 |
| **Missing** | **724** |

The request is refused, `malloc` returns 0 and the firmware shows "Not Reset". Nothing is written
to the flash.

**Fix.** The heap grows in steps of 1,024 bytes. The same request is then rounded to 10,240 bytes,
which fits. It is one instruction in the allocator's setup:

| Address (CPU) | Original | Patched |
|---|---|---|
| `0x0205517C` | `14 e1 00 30` (`r4 = r3 + 4096`) | `04 e1 00 34` (`r4 = r3 + 1024`) |

16 bytes of the package differ in all: this instruction and the checksums over it (`app.bin`, the
app area, the flash image and the package's entry table).

**Limits.** The patch does not make the firmware use less memory. After a reset about 1.3 KB are left
for the heap to grow. If something else, for example Bluetooth, takes more memory first, the reset
may fail again with the same message.

## What was tested

All of this in the emulator, fm1-emu / fm1-live 0.6.0:

| Test | Original | Patched |
|---|---|---|
| Reset bank C on a clean install | fails | works |
| Reset bank C on four V16 flash dumps from one FM-1 | fails | works |
| Reset bank C right after boot, and after playing notes and changing presets | fails | not tested separately |
| Reset banks A, B, D | not tested | works |
| Restored voices equal the stored backups | - | yes, all 32 of each bank |
| Reboot after the reset | - | starts, presets load |
| Notes, SEQ, ARP, FX, preset change, Save | works | works |
| V15 dump with the patched V16 laid over it | - | starts, converts its storage, reset works |

**Not tested:** a real FM-1, M-UPGRADE, Bank Export, SysEx import, USB audio, Bluetooth.

Some users report that the reset works for them on V16. We could not reproduce that with the file
above. If it works for you, the SHA-256 of your `.fwsc` would be very useful: please open an issue.
Please don't attach firmware files or flash dumps.

## Reproduce the debugging

You don't need an FM-1 or a flash dump for this. AI agents: see [AGENTS.md](AGENTS.md).

### Setup

1. Install the Python package the remote control needs: `pip install -r requirements.txt`
2. Get `fm1-live` 0.6.0 from the
   [fm1-emu releases](https://github.com/joakimeriksson/fm1-emu/releases/tag/v0.6.0).
3. For the breakpoints only, build the patched `fm1-emu` (needs [Rust](https://rustup.rs)). Run
   this in this repository's directory:

   ```sh
   git clone --branch v0.6.0 https://github.com/joakimeriksson/fm1-emu.git
   git -C fm1-emu apply ../patches/fm1-emu-0.6.0-raw-flash-fwsc.patch
   cargo build --release --manifest-path fm1-emu/Cargo.toml -p fm1-emu
   ```

The emulator patch makes `--raw-flash` work together with `--fwsc`, and adds `FM1_FAST_TO=MS`:
run compiled up to that time and single-step only from there. Without it, a replay takes many
minutes.

### Step 1: see it fail

```sh
python3 tools/reproduce.py --live ./fm1-live --fwsc FM-1.fwsc --out run-stock
```

This makes a clean install, opens GLO, goes to page 5/5, turns KNOB 2 (Reset Patches) and KNOB 3
(bank C) and confirms with SELECT to the right. After every input it saves the LCD as a PNG. The
last lines with the original firmware:

```
flash: 0 erases / programs
RESULT: bank C was NOT written (look at the last PNG)
```

Options: `--bank A|B|C|D`, `--state boot` (as early as possible), `--state played` (after notes and
preset changes) and `--dump YOUR-BACKUP.bin` (your own flash; the file is only read).

### Step 2: see why

```sh
python3 tools/replay.py --emu fm1-emu/target/release/fm1-emu --fwsc FM-1.fwsc --run run-stock
```

This plays the same inputs again and prints register r0 at the points that decide:

| Address | Meaning | Original | Patched |
|---|---|---|---|
| `0x0200EE1E` | ready flag (0 = not ready) | 1 | 1 |
| `0x020551DA` | bytes the heap asks for | `0x3000` | `0x2800` |
| `0x0205523A` | result (`ffffffff` = refused) | `ffffffff` | `0x01c7d000` |
| `0x0200EC6E` | `malloc(0x2760)` (0 = failed) | **0** | `0x01c7cde0` |
| `0x0200ECDC` | bank write (0 = success) | never hit | 0 |

### Step 3: see the fix

```sh
python3 tools/apply_patch.py FM-1.fwsc FM-1_016-resetfix.fwsc
python3 tools/reproduce.py --live ./fm1-live --fwsc FM-1_016-resetfix.fwsc --out run-fixed
python3 tools/replay.py --emu fm1-emu/target/release/fm1-emu --fwsc FM-1_016-resetfix.fwsc --run run-fixed
```

### Look at the heap

`fm1-live` can write the RAM at the end of a scripted run. This stops with the reset panel open:

```sh
mkdir -p work            # fm1-live puts its screenshot there
FM1_NO_PLAY=1 FM1_DUMPRAM=run-stock/ram.bin \
FM1_BENCH_KEYS='5000:GLO,5100:GLO^,5500:e0:+4,6000:e3:+1,6500:e4:+1' \
  ./fm1-live --fwsc FM-1.fwsc --flash run-stock/flash.bin --shot 7000 --lcd-only
python3 tools/heap.py run-stock/ram.bin
```

### Try a firmware on your own dump

`fm1-live --flash DUMP` lays the whole dump over the package, **including the dump's old firmware**.
`--fwsc NEW --flash OLD-DUMP` therefore does not simulate an update: it runs the old code, or
crashes. Put the new firmware into a copy of the dump first:

```sh
python3 tools/fm1-install.py FM-1_016-resetfix.fwsc YOUR-BACKUP.bin test.bin
./fm1-live --fwsc FM-1_016-resetfix.fwsc --flash test.bin
```

`fm1-live` writes back to the `--flash` file when it closes, so never give it your only backup.

## Repository layout

| Path | What it is |
|---|---|
| `tools/apply_patch.py` | builds the patched package from the original |
| `tools/check_backup.py` | lists what Reset Patches would restore, from a flash dump |
| `tools/fm1-install.py` | puts a package's firmware into a copy of a dump, for `fm1-live --flash` |
| `tools/reproduce.py` | runs the reset in `fm1-live` and saves the LCD after every input |
| `tools/replay.py` | replays such a run in the patched `fm1-emu` with breakpoints |
| `tools/heap.py` | shows the firmware's heap in a RAM dump |
| `tools/fwsc.py` | the package, checksum and bank store formats, shared by the tools |
| `patches/` | the patch for fm1-emu 0.6.0 |
| `V16-DATA-MIGRATION.md` | what happens to the presets between V15 and V16, up, down and up again |
| `AGENTS.md` | the same findings as instructions for AI coding agents |

## Credits

- [fm1-emu](https://github.com/joakimeriksson/fm1-emu) by Joakim Eriksson (MIT, Copyright (c) 2026
  Joakim Eriksson): the emulator, and the source of what `tools/fwsc.py` knows about the package
  format. The file in `patches/` contains parts of its source.
- [M-Flasher](https://github.com/jvitkauskas/m-flasher) by Julius Vitkauskas.
- The firmware belongs to M-VAVE.
- The debugging, the tools and this documentation were made with the help of an AI coding agent.
