"""Shared helpers for M-VAVE FM-1 packages (.fwsc) and 1 MiB flash dumps. Standard library only.

Layout, as fm1-emu documents and as checked against stock V15 and V16:
  file    20 blocks of 47 data bytes + 1 marker byte, then plain data ("stream" = without markers)
  stream  0x000 masked header (crc16 of the entry table at +2, crc16 of the rest at +0)
          0x040 masked 0x50-byte entries: type +0, crc16 of the data +4, offset +8, length +12
  image   the type 0 entry, flash.bin: masked 32-byte directory heads, app area scrambled per 32 bytes
  heads   crc16 of the rest +0, crc16 of the data +2, offset +4, size +8, flags +12, last +14, name +16
"""
import hashlib
import struct

FLASH_SIZE = 0x100000
BLOCKS = 20


def u16(b, o):
    return struct.unpack_from("<H", b, o)[0]


def u32(b, o):
    return struct.unpack_from("<I", b, o)[0]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def crc16(data):
    c = 0
    for x in data:
        c ^= x << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021 if c & 0x8000 else c << 1) & 0xFFFF
    return c


def mask(data, key=0xFFFF):
    """XOR with the LFSR stream; its own inverse."""
    o = bytearray(data)
    for i in range(len(o)):
        o[i] ^= key & 0xFF
        key = ((key << 1) ^ (0x1021 if key & 0x8000 else 0)) & 0xFFFF
    return bytes(o)


def scramble(area, key):
    """The app area's scrambling, from the area's start; its own inverse."""
    o = bytearray(area)
    for i in range(0, len(o), 32):
        o[i:i + 32] = mask(o[i:i + 32], key ^ ((i >> 2) & 0xFFFF))
    return bytes(o)


class FwscError(Exception):
    pass


class Package:
    def __init__(self, data):
        self.markers = data[47:BLOCKS * 48:48]
        self.stream = bytearray(b"".join(data[i * 48:i * 48 + 47] for i in range(BLOCKS)) + data[BLOCKS * 48:])
        if len(data) < 0x400 + BLOCKS:
            raise FwscError("not an FM-1 package (too short)")
        h = mask(self.stream[:0x40])
        if crc16(h[2:]) != u16(h, 0):
            raise FwscError("not an FM-1 package (header checksum)")
        self.count = u16(h, 8)
        self.entries = [mask(self.stream[0x40 + k * 0x50:0x90 + k * 0x50]) for k in range(self.count)]
        first = [k for k, e in enumerate(self.entries) if u16(e, 0) == 0]
        if not first:
            raise FwscError("no flash image in the package")
        self.image_entry = first[0]
        e = self.entries[self.image_entry]
        self.image_at, self.image_len = u32(e, 8), u32(e, 12)
        if self.image_at + self.image_len > len(self.stream) or self.image_len > FLASH_SIZE:
            raise FwscError("the flash image is incomplete")

    @property
    def image(self):
        return bytes(self.stream[self.image_at:self.image_at + self.image_len])

    def has_resources(self):
        return any(u16(e, 0) == 101 for e in self.entries)

    def replace_image(self, image):
        """Put a changed image of the same length back, with the package's checksums."""
        assert len(image) == self.image_len
        self.stream[self.image_at:self.image_at + self.image_len] = image
        k = self.image_entry
        e = bytearray(self.entries[k])
        struct.pack_into("<H", e, 4, crc16(image))
        self.entries[k] = bytes(e)
        self.stream[0x40 + k * 0x50:0x90 + k * 0x50] = mask(e)
        h = bytearray(mask(self.stream[:0x40]))
        struct.pack_into("<H", h, 2, crc16(self.stream[0x40:0x40 + self.count * 0x50]))
        struct.pack_into("<H", h, 0, crc16(h[2:]))
        self.stream[:0x40] = mask(h)

    def to_bytes(self):
        n = BLOCKS
        return b"".join(bytes(self.stream[i * 47:i * 47 + 47]) + self.markers[i:i + 1] for i in range(n)) \
            + bytes(self.stream[n * 47:])


def boot_directory(flash):
    """The masked heads at the start of a flash image or dump: {name: (offset, size)}."""
    out = {}
    for o in range(32, 0x400, 32):
        h = mask(flash[o:o + 32])
        if len(h) < 32 or crc16(h[2:]) != u16(h, 0):
            break
        out[h[16:].split(b"\0")[0].decode("latin1")] = (u32(h, 4), u32(h, 8))
        if u16(h, 14):
            break
    return out


def app_start(flash):
    d = boot_directory(flash)
    if "app_dir_head" not in d:
        raise FwscError("no app area in the flash directory")
    return d["app_dir_head"][0]


def chip_key(flash):
    """The 16-bit key the app area is scrambled with, from isd_config.ini."""
    d = boot_directory(flash)
    if "isd_config.ini" not in d:
        raise FwscError("no isd_config.ini in the flash directory")
    c = flash[d["isd_config.ini"][0]:][:34]
    s = sum(c[:16]) & 0xFF
    s = 0xAA if s >= 0xE0 else 0x55 if s <= 0x10 else s
    return sum(1 << i for i in range(16) if (c[16 + i] ^ c[15 - i]) < s)


# ---- V16's bank store: six 12 KiB slots at 0xED000; a slot is a 20-byte head and its payload ----
STORE_AT, SLOT, SLOTS, RECORD = 0xED000, 0x3000, 6, 315
STORE_MAGIC = 0x32523744


def bank_store(flash):
    """{bank: (sequence, slot, payload)}: the newest copy of each bank (0-3 = A-D, 5 = patterns)."""
    out = {}
    for s in range(SLOTS):
        o = STORE_AT + s * SLOT
        magic, seq, bank, length = struct.unpack_from("<IIHH", flash, o)
        if magic == STORE_MAGIC and length <= SLOT - 20 and (bank not in out or out[bank][0] < seq):
            out[bank] = (seq, s, bytes(flash[o + 20:o + 20 + length]))
    return out


def voices(payload):
    """A bank's 32 records as (current voice, stored backup voice, the other 59 bytes)."""
    r = [payload[i * RECORD:(i + 1) * RECORD] for i in range(32)]
    return [(x[:128], x[128:256], x[256:]) for x in r]


def voice_name(v):
    return "".join(chr(c) if 32 <= c < 127 else "." for c in v[118:128])
