#!/usr/bin/env python3
"""Show V16's heap (dlmalloc) in a RAM dump.

usage: heap.py RAM.bin

RAM.bin is the 1 MiB fm1-live writes with FM1_DUMPRAM. The addresses are those of stock V16 and
of the patched package.
"""
import struct
import sys

RAM = 0x01C00000
STATE = 0x01C33EE0       # malloc's state; the fields below are word indices into it
GRANULARITY, DV_SIZE, TOP_SIZE, LEAST, TOP, FOOTPRINT = 458, 2378, 2379, 2380, 2382, 2484
BREAK, LIMIT = 0x01C33574, 0x01C7FD2C
NEED = 0x2760 + 8


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    ram = open(sys.argv[1], "rb").read()

    def w(a):
        return struct.unpack_from("<I", ram, a - RAM)[0]

    def g(i):
        return w(STATE + 4 * i)

    base, top = g(LEAST), g(TOP)
    if not RAM < base < top < LIMIT:
        sys.exit("no V16 heap found in this dump")
    for first in range(base, base + 64, 4):             # the first chunk: where the walk reaches top
        p, free, used = first, [], 0
        while p < top and w(p + 4) & ~7 >= 16:
            size = w(p + 4) & ~7
            if w(p + 4) & 2:
                used += size
            else:
                free.append(size)
            p += size
        if p == top:
            break
    else:
        sys.exit("the heap walk did not reach the top chunk")
    print(f"heap            {base:#010x}-{base + g(FOOTPRINT):#010x}, {g(FOOTPRINT)} bytes, limit {LIMIT:#010x}")
    print(f"in use          {used}")
    print(f"free chunks     {len(free)}, {sum(free)} bytes, largest {max(free, default=0)}")
    print(f"top chunk       {g(TOP_SIZE)}")
    print(f"growth step     {g(GRANULARITY)}")
    print(f"left to grow    {LIMIT - w(BREAK)}")
    print(f"the reset needs {NEED} in one piece (with malloc's overhead)")


if __name__ == "__main__":
    main()
