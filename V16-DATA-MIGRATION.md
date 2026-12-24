# V15 to V16: what happens to your presets

What the M-VAVE FM-1 does with its stored data when you upgrade from V15 to V16, go back to V15, and
upgrade again.

**In short**

- **The first upgrade keeps your presets.** V16 converts them when it first starts.
- **Going back to V15 by installing only the firmware breaks them.** V16 has written its new storage
  over the place where V15 keeps its presets. V15 then shows garbage.
- **Upgrading again does not convert again.** V16 finds its old storage and carries on with it. Whatever
  V15 has overwritten in the meantime is lost, and V16 shows built-in sounds for that bank.
- **The safe way back is a full flash backup made on V15**, not just the V15 firmware.

> [!NOTE]
> Measured in the [fm1-emu](https://github.com/joakimeriksson/fm1-emu) emulator (0.6.0), with all 128
> voices, their backups and settings marked so that each could be recognised, and compared with flash
> dumps of one real FM-1. The up and down path was not repeated step by step on hardware. See
> [How this was measured](#how-this-was-measured).

![Preset list after each step: names intact, garbage in V15, built-in sounds in bank B in V16, built-in sounds after saving in V15](docs/migration.png)

*The voices were named USER 001 to USER 128 before the first upgrade.*

## Overview

| Step | Presets | Backups (what Reset Patches restores) |
|---|---|---|
| V15 to V16, first time | all 128 kept, with their settings | kept, if the installer left the old data alone; otherwise see [PIANO 3](#the-piano-3-backups) |
| Then only the V15 firmware | garbage names and sounds in V15 | A and B intact, C and D destroyed |
| Then V16 again, V15 only started | depends on the V15 build: all kept, or **banks B and C lost** | same as the presets |
| Then V16 again, after **Save** in V15 | **bank A lost**; the slot with the sequencer patterns is damaged too | same as the presets |
| Then V16 again, after **Reset Patches** (bank A) in V15 | **bank A lost**; with the V15 build used, B and C too | same as the presets |
| Restore a full V15 backup | exactly as in the backup | exactly as in the backup |
| Then V16 again | converted afresh, like the first time | like the first time |

"Lost" means V16 shows its built-in sounds there ("PIANO 3", "PIANO 1 V", ... in bank A). The last two
rows follow from the backup replacing the whole flash; they were not run separately.

## Why: both versions use the same flash

| Flash address | V15 | V16 |
|---|---|---|
| `0xEA000` | backup of bank A | not changed |
| `0xEB000` | backup of bank B | not changed |
| `0xEC000` | backup of bank C | overwritten with other data |
| `0xED000` | backup of bank D | slot 0 (`0xED000` - `0xEFFFF`) |
| `0xEE000` - `0xF1FFF` | **the 128 current voices** | slots 0 and 1 |
| `0xF2000` | sequencer patterns | slot 1 |
| `0xF3000` - `0xF9FFF` | (not worked out) | slots 2, 3 and 4 |
| `0xFA000` | 59 bytes of settings per voice, then the global settings | slot 4 |
| `0xFC000` - `0xFEFFF` | (not worked out) | slot 5 |

V16 keeps each bank (voices, their backups and settings together) in one slot of 12 KiB with a sequence
number and a CRC-32. There are six slots for four banks and the patterns. A save goes to another slot
with a higher number, so banks move around over time.

V15 knows nothing about these slots, and V16 leaves no copy of the V15 voices in their old place.

## Step by step

### 1. First upgrade: V15 to V16

At its first start V16 finds no slots of its own, reads the V15 data and writes it in the new format:

- all 128 current voices, with their 59 bytes of settings: identical
- all 128 backups: identical, if they were still in the flash
- a recorded sequencer pattern, and the global settings we checked (MIDI channel, effect channel,
  velocity): taken over

This overwrites the V15 originals, so the conversion can't be undone by installing V15.

#### The PIANO 3 backups

If the area below the voices (`0xDA000` - `0xECFFF`) has been **erased before V16 first starts**, the
backups of banks A, B and C are gone. V16 then stores the same voice, "PIANO 3", as the backup of all
96 of them. Bank D's backup lies just above and survives. The current voices are not affected, so you
notice nothing until you use Reset Patches, which then replaces the whole bank with PIANO 3.

One dump of the real FM-1 is in exactly this state, and the V15 data there is erased. Another dump of
the same unit has all the backups. So it does happen on real units, but we don't know which step or tool
erased the area.

Check your unit with `python3 tools/check_backup.py YOUR-BACKUP.bin`.

### 2. Back to V15, firmware only

V15 reads its voices from the old address, where V16's slots are now. The names are unreadable and the
sounds are random data. **Don't save or reset anything in V15 in this state**, if you want to go on
using the V16 data:

| In V15 | Effect on V16's data |
|---|---|
| Just starting it, build taken from the real unit | no slot damaged |
| Just starting it, build `FM-1_015.fwsc` | writes to `0xF2000` and `0xF3000`: slots 1 and 2 damaged |
| Save | writes to `0xEE000` and `0xFA000`: slots 0 and 4 damaged |
| Reset Patches, bank A | writes to `0xEE000`: slot 0 damaged |

There are at least two builds that call themselves "015", and they behave differently here.

V15's own Reset Patches did bring back the backup of bank A, because `0xEA000` was untouched. Bank B's
backup is intact too, but we didn't try its reset. The backups of C and D are gone.

### 3. V16 again

V16 finds its slots and **does not look at V15 data again**. So:

- **Nothing you did in V15 arrives in V16**, not even if you repaired a bank there first.
- An undamaged slot is used as it was when you left V16.
- A slot that fails its CRC is ignored. If an older slot of the same bank is still intact, V16 uses
  that, so **an older state of the bank can come back**. If there is none, it shows built-in sounds.

Which bank is hit depends on where it happens to be stored. Right after the first upgrade, slots 0 to 4
hold A, B, C, D and the patterns. On a unit that has been used for a while it can be any bank.

Three examples, all measured:

| Before the downgrade | V15 | Result in V16 |
|---|---|---|
| fresh from the first upgrade | real unit's build, started, presets browsed | all four banks intact |
| fresh from the first upgrade | `FM-1_015.fwsc`, the same | **B and C lost**; A and D intact |
| used for two days | `FM-1_015.fwsc`, started | A went back one save (34 to 33); **C lost**; B and D intact |

In a lost bank, Reset Patches (tested with the [patched firmware](README.md), bank B) stores built-in
sounds. It does not bring your own back.

## What to do

**Before the first upgrade**

1. Make a full flash backup while V15 is still installed: `m-flasher backup`. Keep it. It is the only
   thing that brings V15 back with its presets.
2. Upgrade, start V16 once, and make a second backup.
3. Run `python3 tools/check_backup.py` on the second one before you ever use Reset Patches.

**To go back to V15**, restore the V15 backup (`m-flasher restore V15-BACKUP.bin`) instead of
installing the V15 firmware. This replaces everything, so changes made in V16 are gone from the unit:
make a V16 backup first.

**To go to V16 again**, choose what you want:

- your **V16** presets: restore the V16 backup
- your **V15** presets: restore the V15 backup first, then install V16. It converts them afresh

**If you already installed only the V15 firmware** and see garbage: don't save, don't reset, and make a
backup of the current state. If you have an earlier backup, restore it. If not, installing V16 again
may bring back most banks, as shown above.

## How this was measured

- Start: a dump of a real FM-1 with V15, with the voices renamed to USER 001 - 128, the backups to
  BACK 001 - 128, and one of the 59 settings bytes numbered. That byte is how "settings kept" was
  checked in the marked runs.
- Each firmware change replaced only the app image, as `tools/fm1-install.py` does, and left the rest
  of the flash alone. A real installer may write or erase more. The erased area was tested separately.
- After each start in `fm1-live` the flash was compared sector by sector, the slots were read and their
  CRC-32 checked, and the presets were looked at on the LCD.
- Real unit: in the dump made after its first upgrade, all 128 backups and 125 of the 128 current
  voices equal the V15 ones. The unit had been used in V16 before that dump: its slots already had
  sequence numbers up to 3.

| Firmware | SHA-256 |
|---|---|
| V16, `FM-1.fwsc` | `d017fb65e70aca97ee29d944470c3515a74581df5c0576bf70de917c7b2b61d5` |
| V15, `FM-1_015.fwsc` | `db1642b2b6fa5c2cccb11ffd13878068bb28601678d3644049f99dc40e7edb8a` |
| V15, build from the real unit | known from its flash dump only |

To repeat it with your own dump, work on copies:

```sh
python3 tools/fm1-install.py FM-1.fwsc V15-BACKUP.bin step1.bin
./fm1-live --fwsc FM-1.fwsc --flash step1.bin          # first V16 start, then close it
python3 tools/check_backup.py step1.bin
python3 tools/fm1-install.py FM-1_015.fwsc step1.bin step2.bin
./fm1-live --fwsc FM-1_015.fwsc --flash step2.bin      # V15 on V16's data
python3 tools/fm1-install.py FM-1.fwsc step2.bin step3.bin
./fm1-live --fwsc FM-1.fwsc --flash step3.bin          # V16 again
```

**Not tested:** the same path on hardware, M-UPGRADE's own behaviour, other V15 builds, presets
exchanged by SysEx, Bluetooth pairings, and all global settings beyond the ones named above.
