#!/usr/bin/env python3
"""Generate the device patch that marks how far the kernel gets before it has a console.

The framebuffer console registers in serial_init(), which arm_init.c calls at line 585 of
26k lines of setup. Anything that stops before it leaves the screen exactly as the launcher
left it, so this patch draws two solid squares while the MMU is still off, when the
framebuffer is reachable by physical address:

  white square at column 0   common_start: the entry built its bootstrap page tables
  green square at column 80   just before SCTLR_EL1 turns the MMU on

A white square alone means the failure is in the bootstrap mapping; green as well means the
MMU came up and the stop is in arm_init before serial_init(); neither means the kernel never
started. The squares sit in the top-left, where the console later overwrites them.

usage: make-boot-marker-patch.py SRC_TREE OUT.patch
  SRC_TREE holds osfmk/arm64/start.s
"""
import argparse
import difflib
import os
import re
import shutil
import sys
import tempfile

START_REL = os.path.join('osfmk', 'arm64', 'start.s')

# The launcher measured this framebuffer: 1220x2656, stride 4880, 32 bits per pixel.
FB_BASE = 0xfc800000
FB_STRIDE = 4880
SQUARE = 16


def add_immediate(register, value):
    """Emit add instructions for value, because one add encodes at most 4095."""
    out = []
    remaining = value
    while remaining > 4095:
        out.append(f'\tadd\t{register}, {register}, #4095')
        remaining -= 4095
    if remaining:
        out.append(f'\tadd\t{register}, {register}, #{remaining}')
    return '\n'.join(out) + '\n' if out else ''


def marker(color, column):
    """Assembly that fills one square, touching only x9-x12."""
    lines = [
        '',
        '\t/* pandora boot marker: one square, drawn while the MMU is still off. */',
        '\tmovz\tx9, #0x0000',
        '\tmovk\tx9, #0xfc80, lsl #32\t\t// framebuffer physical address',
    ]
    if column:
        lines.append(add_immediate('x9', column * 4).rstrip('\n'))
    lines += [
        f'\t{color}',
        f'\tmov\tx11, #{SQUARE}',
        f'1:\tmov\tx12, #{SQUARE}',
        '2:\tstr\tw10, [x9], #4',
        '\tsubs\tx12, x12, #1',
        '\tb.ne\t2b',
        add_immediate('x9', FB_STRIDE - SQUARE * 4).rstrip('\n'),
        '\tsubs\tx11, x11, #1',
        '\tb.ne\t1b',
    ]
    return '\n'.join(line for line in lines if line != '') + '\n'


MARKER_ENTRY = marker('mov\tw10, #-1', 0)         # white
MARKER_MMU = marker('mov\tw10, #0xff00', 20)      # green


def apply_unified(before, diff_lines):
    out = []
    index = 0
    i = 0
    while i < len(diff_lines):
        if not diff_lines[i].startswith('@@ '):
            i += 1
            continue
        match = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', diff_lines[i])
        if not match:
            return None
        start = int(match.group(1)) - 1
        if start < index:
            return None
        out.extend(before[index:start])
        index = start
        i += 1
        while i < len(diff_lines) and not diff_lines[i].startswith('@@ '):
            body = diff_lines[i]
            if body.startswith(('--- ', '+++ ', 'diff ')):
                return None
            if body.startswith(' '):
                out.append(body[1:])
                index += 1
            elif body.startswith('-'):
                index += 1
            elif body.startswith('+'):
                out.append(body[1:])
            elif body.startswith('\\'):
                pass
            else:
                return None
            i += 1
    out.extend(before[index:])
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source')
    parser.add_argument('patch')
    args = parser.parse_args()

    source = os.path.join(args.source, START_REL)
    if not os.path.isfile(source):
        raise SystemExit(f'{args.source}: no {START_REL}')

    work = tempfile.mkdtemp(prefix='marker-patch-')
    try:
        os.makedirs(os.path.join(work, 'a', os.path.dirname(START_REL)), exist_ok=True)
        os.makedirs(os.path.join(work, 'b', os.path.dirname(START_REL)), exist_ok=True)
        shutil.copyfile(source, os.path.join(work, 'a', START_REL))
        text = open(source, encoding='utf-8').read()

        anchors = [
            ('common_start:\n', MARKER_ENTRY,
             'common_start label not found once'),
            ('\t// Enable caches, MMU, ROP and JOP\n', MARKER_MMU,
             'MMU enable comment not found once'),
        ]
        for anchor, block, error in anchors:
            if text.count(anchor) != 1:
                raise SystemExit(error)
            # The marker goes in front of the anchor so both read in program order.
            if anchor.startswith('common_start'):
                text = text.replace(anchor, anchor + block, 1)
            else:
                text = text.replace(anchor, block + anchor, 1)

        target = os.path.join(work, 'b', START_REL)
        open(target, 'w', encoding='utf-8', newline='\n').write(text)

        before = open(os.path.join(work, 'a', START_REL), encoding='utf-8').read().splitlines(keepends=True)
        after = open(target, encoding='utf-8').read().splitlines(keepends=True)
        path = START_REL.replace(os.sep, '/')
        chunks = [f'diff --git a/{path} b/{path}\n']
        chunks.extend(difflib.unified_diff(before, after, fromfile=f'a/{path}', tofile=f'b/{path}', n=3))
        diff = ''.join(chunks)
        if not diff.endswith('\n'):
            diff += '\n'

        body = [line for line in diff.splitlines(keepends=True)
                if not line.startswith('diff --git') and line.strip('\n')]
        section = []
        inside = False
        for line in body:
            if line.startswith(f'--- a/{path}'):
                inside = True
                continue
            if inside and line.startswith(f'+++ b/{path}'):
                continue
            if inside:
                section.append(line)
        if apply_unified(before, section) != after:
            raise SystemExit('the generated patch does not reproduce the edit')

        open(args.patch, 'w', encoding='utf-8', newline='\n').write(diff)
        print(f'{args.patch}: {len(diff.splitlines())} lines')
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
