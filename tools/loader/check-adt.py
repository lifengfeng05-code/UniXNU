#!/usr/bin/env python3
"""Check that a generated ADT describes everything the kernel reads before it has a console.

A kernel that stops before serial_init prints nothing, and the launcher cannot say why.
Most of those stops come from a missing or wrong device tree property rather than bad code,
so the build checks the properties here instead of the next hardware boot doing it.

usage: check-adt.py PHONE.adt
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import adt  # noqa: E402

# Every entry is a property the kernel reads on this port, or one the launcher relies on.
# The list is deliberately explicit: a silently absent property is exactly the failure this
# script exists to catch.
REQUIRED = [
    ('dram-base', 'chosen: physical base of the kernel RAM window'),
    ('dram-size', 'chosen: size of that window'),
    ('random-seed', 'chosen: entropy the kernel hashes at startup'),
    ('timebase-frequency', 'cpus: counter frequency for the architected timer'),
    ('clock-frequency', 'cpus: CPU frequency baseline'),
    ('interrupt-controller', 'arm-io plus the GIC nodes the kernel maps'),
    ('chip-id', 'chosen: SoC identity the kernel matches'),
    ('unique-chip-id', 'chosen: per-unit identity'),
    ('sweet-fbcon', 'the framebuffer console node this port adds'),
]

FBCON_PROPERTIES = ['reg', 'width', 'height', 'stride']


def dump(root):
    import contextlib
    import io

    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        adt.dump(root)
    return buf.getvalue()


def main():
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[0], file=sys.stderr)
        print('usage: check-adt.py PHONE.adt', file=sys.stderr)
        return 2
    path = sys.argv[1]
    if not os.path.isfile(path):
        print(f'{path}: missing', file=sys.stderr)
        return 1

    text = dump(adt.parse(adt.load(path))[0])
    failed = 0
    print(f'{path}: ADT preflight')
    for name, why in REQUIRED:
        present = name in text
        print(f'  {"ok  " if present else "MISS"} {name:<22} {why}')
        failed += 0 if present else 1

    node = None
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.strip().startswith('sweet-fbcon'):
            node = lines[index:index + 8]
            break
    if node is None:
        print('  MISS sweet-fbcon node body, so the kernel console cannot register')
        failed += 1
    else:
        body = '\n'.join(node)
        for prop in FBCON_PROPERTIES:
            if prop not in body:
                print(f'  MISS sweet-fbcon/{prop}')
                failed += 1

    if failed:
        print(f'{path}: {failed} missing')
        return 1
    print(f'{path}: properties the kernel needs before the console are all present')
    return 0


if __name__ == '__main__':
    sys.exit(main())
