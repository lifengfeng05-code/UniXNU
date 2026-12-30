#!/usr/bin/env python3
"""Verify a boot image this device repository produces, without touching hardware.

Checks the Android boot header, the ARM64 image header of the BootShim, the UEFI
firmware volume inside it and the device tree appended after the kernel. Everything is
read from the file, so a mismatch is reported before anyone runs fastboot.

Usage: python3 tools/verify-bootimg.py out/boot.img [--dtb out/pandora.dtb]
"""
import argparse
import hashlib
import io
import struct
import sys
import zlib
from pathlib import Path

ANDROID_MAGIC = b'ANDROID!'
ARM64_IMAGE_MAGIC = 0x644D5241  # "ARMd", little endian at offset 56 of the image header
FDT_MAGIC = b'\xd0\x0d\xfe\xed'
FV_SIGNATURE = b'_FVH'


def parse_boot_header(blob):
    if blob[:8] != ANDROID_MAGIC:
        raise SystemExit('not an Android boot image: magic is %r' % blob[:8])
    version = struct.unpack_from('<I', blob, 40)[0]
    if version < 3:
        raise SystemExit(f'header version {version} has no kernel_size field layout here')
    kernel_size = struct.unpack_from('<I', blob, 8)[0]
    ramdisk_size = struct.unpack_from('<I', blob, 12)[0]
    page = 4096
    kernel_off = page
    ramdisk_off = kernel_off + ((kernel_size + page - 1) // page) * page
    return version, kernel_size, ramdisk_size, kernel_off, ramdisk_off


def find_fv(blob):
    """The firmware volume starts at its 16-byte-aligned FV header inside the shim."""
    at = blob.find(FV_SIGNATURE)
    if at < 0:
        return None
    start = at - 40  # _FVH sits at offset 40 of EFI_FIRMWARE_VOLUME_HEADER
    if start >= 0 and blob[start:start + 4] == b'\x00' * 4:
        return start
    return start if start >= 0 else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('image', type=Path)
    parser.add_argument('--dtb', type=Path, help='the device tree the image should carry')
    options = parser.parse_args()

    blob = options.image.read_bytes()
    version, kernel_size, ramdisk_size, kernel_off, ramdisk_off = parse_boot_header(blob)
    print(f'boot header      version {version}, kernel {kernel_size} B, ramdisk {ramdisk_size} B')

    kernel = blob[kernel_off:kernel_off + kernel_size]
    if len(kernel) != kernel_size:
        raise SystemExit(f'kernel segment is {len(kernel)} B, the header says {kernel_size} B')
    # [boot_image_kernel] kernel_compression decides whether the shim and the volume are
    # compressed; gzip is what this board selects.
    appended = b''
    if kernel[:2] == b'\x1f\x8b':
        # The segment is one gzip member followed by the device tree, so whatever remains
        # after the member is what --dtb contributed, not part of the shim.
        stream = zlib.decompressobj(31)
        kernel = stream.decompress(kernel) + stream.flush()
        appended = stream.unused_data
        print(f'kernel segment   gzip, {len(kernel)} B decompressed, {len(appended)} B after it')
    magic = struct.unpack_from('<I', kernel, 56)[0] if len(kernel) > 60 else 0
    print(f'arm64 image      magic {"ARMd" if magic == ARM64_IMAGE_MAGIC else hex(magic)} at offset 56')

    fv = find_fv(kernel)
    if fv is None:
        raise SystemExit('no _FVH signature: the firmware volume is not inside the kernel segment')
    print(f'firmware volume  header at kernel+{fv:#x}')

    tail = appended
    fdt_at = tail.find(FDT_MAGIC)
    if fdt_at >= 0:
        total = struct.unpack_from('>I', tail, fdt_at + 4)[0]
        print(f'device tree      FDT at +{fdt_at:#x}, {total} B')
        if options.dtb:
            wanted = options.dtb.read_bytes()
            got = tail[fdt_at:fdt_at + total]
            print(f'                 {"matches" if got[:len(wanted)] == wanted else "differs from"} {options.dtb}')
    elif options.dtb:
        print('device tree      none appended, but --dtb was given')
    else:
        print('device tree      none appended')

    print(f'sha256           {hashlib.sha256(blob).hexdigest()}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
