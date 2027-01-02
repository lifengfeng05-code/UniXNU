#!/usr/bin/env python3
"""Build the pandora platform stub archive from the compile record of the XNU build.

package/PandoraPlatformStubs.c holds the six symbols ArmCpu expects from the board. On
sheng they come from kits/sheng/ShengPlatformPower.cpp, which drives SM8550 PMGR hardware;
pandora has no SM8850 power driver yet, so this archive satisfies the link with explicit
no-ops.

The compiler command is the one XNU used for a kernel C file of the same build, so the
object matches the kernel's target, SDK and headers.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The archive builders run inside the assembled tree, which does not carry the device
# package directory; unixnu exports the device repository as UNIXNU_DEVICE.
DEVICE = Path(os.environ['UNIXNU_DEVICE']) if os.environ.get('UNIXNU_DEVICE') else ROOT
SOURCE = next((p for p in (ROOT / 'package/PandoraPlatformStubs.c',
                           DEVICE / 'package/PandoraPlatformStubs.c') if p.is_file()),
              ROOT / 'package/PandoraPlatformStubs.c')
OBJECT_DIR = ROOT / 'build/pandora-platform'
RECORD = ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/bsd/DEVELOPMENT/vfs_conf.o.json'


def main():
    if not SOURCE.is_file():
        raise SystemExit(f'missing source: {SOURCE}')
    if not RECORD.is_file():
        raise SystemExit(f'missing compile record: {RECORD}; run the kernel bootstrap pass first')
    record = json.loads(RECORD.read_text().strip().rstrip(','))
    OBJECT_DIR.mkdir(parents=True, exist_ok=True)
    destination = OBJECT_DIR / 'PandoraPlatformStubs.o'

    command = []
    arguments = record['arguments']
    index = 0
    while index < len(arguments):
        value = arguments[index]
        if value == record['file']:
            command.append(str(SOURCE))
        elif value == '-o':
            command.extend(['-o', str(destination)])
            index += 1
        elif value == '-Xclang' and arguments[index + 1].startswith('-W'):
            index += 1
        elif not value.startswith('-W'):
            command.append(value)
        index += 1
    # The stub is C, and it must not be treated as the record's precompiled-header input.
    if '-x' in command:
        at = command.index('-x')
        command[at + 1] = 'c'
    else:
        command[1:1] = ['-x', 'c']
    command.extend(['-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter', '-Wno-macro-redefined', '-std=gnu11'])

    (OBJECT_DIR / 'compile-command.json').write_text(json.dumps(command, indent=2) + '\n')
    result = subprocess.run(command, cwd=record['directory'], stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    (OBJECT_DIR / 'compile.log').write_text(result.stdout)
    if result.returncode:
        sys.stderr.write(result.stdout[-3500:])
        raise SystemExit(1)

    archive = OBJECT_DIR / 'libPandoraPlatform.a'
    archive.unlink(missing_ok=True)
    subprocess.run(['xcrun', 'ar', 'rcs', str(archive), str(destination)], check=True)
    print(f'{archive.relative_to(ROOT)}: platform stub archive built')
    return 0


if __name__ == '__main__':
    sys.exit(main())
