#!/usr/bin/env python3
"""Generate the device patch that gives the pandora kernel a framebuffer console.

The kernel has no usable UART on this board, so without this patch kprintf output goes
nowhere and a stalled boot is indistinguishable from a crashed one. The console draws onto
the boot framebuffer that the ADT node "sweet-fbcon" describes; tools/loader/mkadt_pandora.py
already writes that node, so only the kernel side is missing.

The patch is produced from the pinned source rather than written by hand: the script takes
pe_serial.c and protos.h from a downloaded xnu tree, applies the edits, and lets git diff
emit the hunks. The font comes from the loader's own table (ASCII 0x20-0x7e, 8x16), so the
kernel draws the same glyphs the loader does.

usage: make-fbcon-patch.py SRC_TREE OUT.patch [--xnu PREFIX]
  SRC_TREE holds pexpert/arm/pe_serial.c and pexpert/pexpert/arm/protos.h
"""
import argparse
import difflib
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_HEADER = os.path.join(HERE, 'font.h')

SERIAL_BLOCK = r'''
/*
 * pandora: framebuffer console. The debug UART on this board is not connected to anything
 * the kernel can drive, so kprintf output is drawn onto the boot framebuffer instead. The
 * ADT node "sweet-fbcon" describes it:
 *
 *   reg     <phys size>      absolute physical address, 32 bits per pixel
 *   width, height            pixels
 *   stride                   bytes per line
 *
 * Output wraps back to the top instead of scrolling, and the row below the cursor stays
 * clear so the newest line is easy to find.
 */
#define FBCON_SCALE 2
#define FBCON_FG    0xffffffffu
#define FBCON_BG    0xff000000u

static const unsigned char fbcon_font[95][16] = {
__FONT__
};

static volatile uint32_t *fbcon_base;
static uint32_t fbcon_width, fbcon_height, fbcon_stride;
static uint32_t fbcon_cols, fbcon_rows, fbcon_col, fbcon_row;

static void
fbcon_clear_row(uint32_t row)
{
	for (uint32_t y = row * 16 * FBCON_SCALE; y < (row + 1) * 16 * FBCON_SCALE; y++) {
		volatile uint32_t *line = fbcon_base + y * (fbcon_stride / 4);

		for (uint32_t x = 0; x < fbcon_width; x++) {
			line[x] = FBCON_BG;
		}
	}
}

static void
fbcon_newline(void)
{
	fbcon_col = 0;
	fbcon_row = (fbcon_row + 1) % fbcon_rows;
	fbcon_clear_row(fbcon_row);
	fbcon_clear_row((fbcon_row + 1) % fbcon_rows);
}

static void
fbcon_init(void)
{
	fbcon_cols = fbcon_width / (8 * FBCON_SCALE);
	fbcon_rows = fbcon_height / (16 * FBCON_SCALE);
	fbcon_col = 0;
	fbcon_row = 0;
	for (uint32_t row = 0; row < fbcon_rows; row++) {
		fbcon_clear_row(row);
	}
}

static unsigned int
fbcon_transmit_ready(void)
{
	return 1;
}

static void
fbcon_transmit_data(uint8_t c)
{
	if (c == '\r') {
		fbcon_col = 0;
		return;
	}
	if (c == '\n') {
		fbcon_newline();
		return;
	}
	if ((c < 0x20) || (c > 0x7e)) {
		c = '?';
	}
	if (fbcon_col >= fbcon_cols) {
		fbcon_newline();
	}
	const unsigned char *glyph = fbcon_font[c - 0x20];
	uint32_t x0 = fbcon_col * 8 * FBCON_SCALE;
	uint32_t y0 = fbcon_row * 16 * FBCON_SCALE;

	for (uint32_t gy = 0; gy < 16; gy++) {
		for (uint32_t sy = 0; sy < FBCON_SCALE; sy++) {
			volatile uint32_t *line =
			    fbcon_base + (y0 + gy * FBCON_SCALE + sy) * (fbcon_stride / 4) + x0;

			for (uint32_t gx = 0; gx < 8; gx++) {
				uint32_t pixel = (glyph[gy] & (1u << gx)) ? FBCON_FG : FBCON_BG;

				for (uint32_t sx = 0; sx < FBCON_SCALE; sx++) {
					line[gx * FBCON_SCALE + sx] = pixel;
				}
			}
		}
	}
	fbcon_col++;
}

static unsigned int
fbcon_receive_ready(void)
{
	return 0;
}

static uint8_t
fbcon_receive_data(void)
{
	return 0;
}

SECURITY_READ_ONLY_LATE(static struct pe_serial_functions) fbcon_serial_functions =
{
	.init = fbcon_init,
	.transmit_ready = fbcon_transmit_ready,
	.transmit_data = fbcon_transmit_data,
	.receive_ready = fbcon_receive_ready,
	.receive_data = fbcon_receive_data,
	.device = SERIAL_SWEET_FBCON
};

/*
 * Register the framebuffer console when the device tree describes one. It goes in before
 * the UART drivers, which have nothing to bind to on this board.
 */
static void
fbcon_probe(void)
{
	DTEntry entry;
	uint64_t const *reg;
	uint32_t const *value;
	unsigned int size;

	if (SecureDTFindEntry("name", "sweet-fbcon", &entry) != kSuccess) {
		return;
	}
	if ((SecureDTGetProperty(entry, "reg", (void const **)&reg, &size) != kSuccess) ||
	    (size < 2 * sizeof(uint64_t))) {
		return;
	}
	if (SecureDTGetProperty(entry, "width", (void const **)&value, &size) == kSuccess) {
		fbcon_width = *value;
	}
	if (SecureDTGetProperty(entry, "height", (void const **)&value, &size) == kSuccess) {
		fbcon_height = *value;
	}
	if (SecureDTGetProperty(entry, "stride", (void const **)&value, &size) == kSuccess) {
		fbcon_stride = *value;
	}
	if ((fbcon_width == 0) || (fbcon_height == 0) || (fbcon_stride < fbcon_width * 4)) {
		return;
	}
	fbcon_base = (volatile uint32_t *)ml_io_map(reg[0], reg[1]);
	if (fbcon_base != NULL) {
		register_serial_functions(&fbcon_serial_functions);
	}
}
'''


def read_font():
    text = open(FONT_HEADER, encoding='utf-8').read()
    rows = re.findall(r'\{((?:0x[0-9a-fA-F]{2},){15}0x[0-9a-fA-F]{2})\}', text)
    if len(rows) != 95:
        raise SystemExit(f'{FONT_HEADER}: found {len(rows)} glyphs, expected 95')
    return [row.split(',') for row in rows]


def fmt_font(glyphs):
    out = []
    for i, cells in enumerate(glyphs):
        body = ','.join(cell.strip() for cell in cells)
        tail = ',' if i != len(glyphs) - 1 else ''
        out.append(f'\t{{ {body} }}{tail}')
    return '\n'.join(out)


def apply_unified(before, diff_lines):
    """Apply a unified diff to a list of lines, so the emitted patch is checked here rather
    than on the build machine. Returns None when a hunk does not match."""
    out = []
    index = 0
    i = 0
    while i < len(diff_lines):
        line = diff_lines[i]
        if not line.startswith('@@ '):
            i += 1
            continue
        match = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', line)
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
            if body.startswith('--- ') or body.startswith('+++ ') or body.startswith('diff '):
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

    serial_rel = os.path.join('pexpert', 'arm', 'pe_serial.c')
    protos_rel = os.path.join('pexpert', 'pexpert', 'arm', 'protos.h')
    for rel in (serial_rel, protos_rel):
        if not os.path.isfile(os.path.join(args.source, rel)):
            raise SystemExit(f'{args.source}: no {rel}')

    work = tempfile.mkdtemp(prefix='fbcon-patch-')
    try:
        for root in ('a', 'b'):
            for rel in (serial_rel, protos_rel):
                dst = os.path.join(work, root, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copyfile(os.path.join(args.source, rel), dst)

        serial = os.path.join(work, 'b', serial_rel)
        text = open(serial, encoding='utf-8').read()

        anchor = ('static void\nregister_serial_functions(struct pe_serial_functions *fns)\n'
                  '{\n\tfns->next = gPESF;\n\tgPESF = fns;\n}\n')
        if text.count(anchor) != 1:
            raise SystemExit('register_serial_functions anchor not found once')
        block = SERIAL_BLOCK.replace('__FONT__', fmt_font(read_font()))
        text = text.replace(anchor, anchor + block)

        init_anchor = ('serial_init(void)\n{\n\tvm_offset_t     soc_base;\n\n'
                       '\tstruct pe_serial_functions *fns = gPESF;\n')
        if text.count(init_anchor) != 1:
            raise SystemExit('serial_init anchor not found once')
        text = text.replace(init_anchor, init_anchor +
                            '\n\t/* pandora: draw kprintf on the boot framebuffer when the ADT offers one. */\n'
                            '\tfbcon_probe();\n')
        open(serial, 'w', encoding='utf-8').write(text)

        protos = os.path.join(work, 'b', protos_rel)
        text = open(protos, encoding='utf-8').read()
        enum = '\tSERIAL_DCC_UART=0x8\n} serial_device_t;'
        if text.count(enum) != 1:
            raise SystemExit('serial_device_t anchor not found once')
        text = text.replace(enum, '\tSERIAL_DCC_UART=0x8,\n\tSERIAL_SWEET_FBCON=0x10\n} serial_device_t;')
        open(protos, 'w', encoding='utf-8').write(text)

        # git is not installed on this machine, so the hunks come from difflib in the same
        # shape git diff would print: git apply reads them either way.
        chunks = []
        for rel in (serial_rel, protos_rel):
            before = open(os.path.join(work, 'a', rel), encoding='utf-8').read().splitlines(keepends=True)
            after = open(os.path.join(work, 'b', rel), encoding='utf-8').read().splitlines(keepends=True)
            if before == after:
                continue
            path = rel.replace(os.sep, '/')
            chunks.append(f'diff --git a/{path} b/{path}\n')
            chunks.extend(difflib.unified_diff(before, after, fromfile=f'a/{path}', tofile=f'b/{path}', n=3))
        if not chunks:
            raise SystemExit('empty diff')
        diff = ''.join(chunks)
        if not diff.endswith('\n'):
            diff += '\n'
        # Check the hunks here: a diff generated locally is only useful if it applies.
        for rel in (serial_rel, protos_rel):
            before = open(os.path.join(work, 'a', rel), encoding='utf-8').read().splitlines(keepends=True)
            after = open(os.path.join(work, 'b', rel), encoding='utf-8').read().splitlines(keepends=True)
            if before == after:
                continue
            path = rel.replace(os.sep, '/')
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
                if inside and line.startswith('--- a/') and not line.startswith(f'--- a/{path}'):
                    break
                if inside:
                    section.append(line)
            applied = apply_unified(before, section)
            if applied != after:
                raise SystemExit(f'{path}: the generated patch does not reproduce the edit')
        open(args.patch, 'w', encoding='utf-8', newline='\n').write(diff)
        print(f'{args.patch}: {len(diff.splitlines())} lines')
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
