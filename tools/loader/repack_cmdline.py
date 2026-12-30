#!/usr/bin/env python3
"""Rewrite the command line inside a sweet payload without the original kernel.

mkpayload.py needs the kernel to rebuild a payload, but the only field we change between
two loader builds here is the boot-args string. The payload carries it as a fixed 608-byte
field, so patching it in place keeps every segment offset valid.

usage: repack_cmdline.py IN OUT "boot-args"
"""
import struct
import sys

MAGIC = b'SWEETXNU'
BOOT_LINE_LENGTH = 608


def main():
    if len(sys.argv) != 4:
        print('usage: repack_cmdline.py IN OUT "boot-args"', file=sys.stderr)
        return 2
    src, dst, line = sys.argv[1], sys.argv[2], sys.argv[3]
    data = bytearray(open(src, 'rb').read())
    if bytes(data[:8]) != MAGIC:
        print(f'{src}: not a sweet payload', file=sys.stderr)
        return 1
    encoded = line.encode('ascii')
    if len(encoded) >= BOOT_LINE_LENGTH:
        print(f'boot-args is {len(encoded)} bytes; the field holds {BOOT_LINE_LENGTH - 1}',
              file=sys.stderr)
        return 1

    version, nsegs = struct.unpack_from('<II', data, 8)
    if version != 1:
        print(f'{src}: payload version {version}, expected 1', file=sys.stderr)
        return 1

    # The struct starts with magic, version, nsegs, then the scalars the loader prints.
    # CommandLine sits after the segment table, so find the current string and replace it
    # in place rather than recomputing the layout.
    offset = data.find(b'debug=0x')
    if offset < 0:
        print(f'{src}: no boot-args found', file=sys.stderr)
        return 1
    end = data.find(b'\0', offset)
    current = bytes(data[offset:end]).decode('ascii', 'replace')
    field = struct.unpack_from('<I', data, 12 + 4 + 8 + 8 + 8 + 8 + 8 + 8 + 8)[0] \
        if len(data) > 96 else 0

    data[offset:offset + BOOT_LINE_LENGTH] = encoded.ljust(BOOT_LINE_LENGTH, b'\0')
    open(dst, 'wb').write(data)
    print(f'{src} -> {dst}')
    print(f'  segments      {nsegs}')
    print(f'  was           {current}')
    print(f'  now           {line}')
    print(f'  field offset  {offset:#x}, {BOOT_LINE_LENGTH} bytes zero-padded')
    return 0


if __name__ == '__main__':
    sys.exit(main())
