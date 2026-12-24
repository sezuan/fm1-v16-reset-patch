#!/usr/bin/env python3
"""Simulate installing a firmware package on a dumped FM-1, for fm1-live --flash.

usage: fm1-install.py PACKAGE.fwsc DUMP.bin OUT.bin

OUT is the dump with the package's app image in place of the old one. Where the image starts and
ends is read from the package. The dump's boot area and everything after the image (sounds,
settings) stay. Needed because fm1-live --flash lays the whole dump over the package, the dump's
old firmware included.
"""
import os
import sys

from fwsc import FLASH_SIZE, FwscError, Package, app_start


def install(package, dump):
    """The dump with the package's app image; raises FwscError where that would be a guess."""
    if len(dump) != FLASH_SIZE:
        raise FwscError("the dump is not 1 MiB")
    if package.has_resources():
        raise FwscError("the package has an extra resource region, which this script does not install")
    image = package.image
    start, old = app_start(image), app_start(dump)
    if start != old:
        raise FwscError(f"app area at {start:#x} in the package but {old:#x} in the dump")
    if not 0 < start < len(image):
        raise FwscError(f"bad app area {start:#x}")
    return bytes(dump[:start]) + image[start:] + bytes(dump[len(image):]), start, len(image)


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    pkg, dump, out = sys.argv[1:]
    if os.path.exists(out):
        sys.exit(f"{out} exists already, not overwritten")
    with open(pkg, "rb") as f, open(dump, "rb") as g:
        merged, start, end = install(Package(f.read()), g.read())
    with open(out, "xb") as f:
        f.write(merged)
    print(f"{out}: app image {start:#x}-{end:#x} from {pkg}, the rest from {dump}")


if __name__ == "__main__":
    try:
        main()
    except (FwscError, OSError) as e:
        sys.exit(f"error: {e}")
