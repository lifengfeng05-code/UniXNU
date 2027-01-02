#!/usr/bin/env python3
"""Update /hakios/lib/HakiosMetal.bundle/HakiosMetal inside pandora-uck12377-desktop.payload."""
import hashlib
import os
import shutil
import stat
import struct
import subprocess
import sys
from pathlib import Path

APFS_DIR = Path("/opt/work/ios27_mi17/pandora-build/pandora-desktop-kernel-01/source/tools/apfs")
sys.path.insert(0, str(APFS_DIR))
import apfs  # type: ignore

PAYLOAD = Path("/opt/work/ios27_mi17/exp-uck12377-pandora/stage2-boot/pandora-uck12377-desktop.payload")
WIN_PAYLOAD = Path("/mnt/f/xiaomi17pro/pandora-staging/pandora-uck12377-desktop.payload")
NM_BIN = Path("/opt/work/ios27_mi17/exp-nativemetal-a840/bundle-out/NativeAdrenoMetalV2.bundle/NativeAdrenoMetalV2")
WORK = Path("/opt/work/ios27_mi17/exp-uck12377-pandora/nativemetal-ec57ce5/ramdisk-work")


def ensure_adhoc_code_signature(path: Path, ident: str) -> bool:
    data = bytearray(path.read_bytes())
    magic, _, _, _, ncmds, sizeofcmds, _, _ = struct.unpack_from("<IIIIIIII", data, 0)
    assert magic == 0xFEEDFACF, f"Expected 64-bit Mach-O: {path}"
    off = 32
    linkedit_off = None
    linkedit_fileoff = 0
    text_filesize = 0
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", data, off)
        if cmd == 0x1D:
            return False
        if cmd == 0x19:
            segname = data[off + 8 : off + 24].split(b"\0", 1)[0].decode()
            _, _, fileoff, filesize = struct.unpack_from("<QQQQ", data, off + 24)
            if segname == "__TEXT":
                text_filesize = filesize
            elif segname == "__LINKEDIT":
                linkedit_off = off
                linkedit_fileoff = fileoff
        off += cmdsize
    assert linkedit_off is not None, f"Missing __LINKEDIT in {path}"
    filetype = struct.unpack_from("<I", data, 12)[0]
    exec_seg_flags = 1 if filetype == 2 else 0
    while len(data) % 16:
        data.append(0)
    sig_off = len(data)
    page_size = 4096
    n_code_slots = (sig_off + page_size - 1) // page_size
    ident_bytes = ident.encode() + b"\0"
    ident_off = 88
    hash_off = ident_off + len(ident_bytes)
    cd_len = hash_off + n_code_slots * 32
    sb_len = 20 + cd_len
    sb_padded = (sb_len + 15) & ~15
    lc_pos = 32 + sizeofcmds
    assert data[lc_pos : lc_pos + 16] == b"\0" * 16, f"No header padding in {path}"
    struct.pack_into("<IIII", data, lc_pos, 0x1D, 16, sig_off, sb_padded)
    struct.pack_into("<II", data, 16, ncmds + 1, sizeofcmds + 16)
    new_le_filesize = (sig_off + sb_padded) - linkedit_fileoff
    new_le_vmsize = (new_le_filesize + 0x3FFF) & ~0x3FFF
    struct.pack_into("<Q", data, linkedit_off + 32, new_le_vmsize)
    struct.pack_into("<Q", data, linkedit_off + 48, new_le_filesize)
    hashes = bytearray()
    for p in range(n_code_slots):
        hashes += hashlib.sha256(data[p * page_size : min((p + 1) * page_size, sig_off)]).digest()
    cd_hdr = struct.pack(
        ">IIIIIIIIIBBBBIIIIQQQQ",
        0xFADE0C02, cd_len, 0x00020400, 0x00000002,
        hash_off, ident_off, 0, n_code_slots, sig_off,
        32, 2, 0, 12, 0, 0, 0, 0, 0, 0, text_filesize, exec_seg_flags,
    )
    sb = struct.pack(">IIIII", 0xFADE0CC0, sb_len, 1, 0, 20) + cd_hdr + ident_bytes + hashes
    sb += b"\0" * (sb_padded - sb_len)
    data += sb
    path.write_bytes(data)
    return True


def main() -> None:
    raw = PAYLOAD.read_bytes()
    assert raw[:4] == b"XNUP"
    pos = 8
    chunks = []
    rd_in = None
    while pos + 24 <= len(raw):
        rname, sz, pad = struct.unpack("<16sII", raw[pos:pos+24])
        if sz == 0 and rname == b"\x00" * 16:
            eof_hdr = raw[pos:]
            break
        pl = raw[pos+24:pos+24+sz]
        chunks.append((rname, pad, pl))
        if rname.startswith(b"ramdisk\x00"):
            rd_in = pl
        pos += 24 + ((sz + 15) & ~15)
    assert rd_in is not None, "No ramdisk chunk found"

    if WORK.exists():
        shutil.rmtree(WORK)
    tree = WORK / "tree"
    tree.mkdir(parents=True)
    orig_rd = WORK / "orig.apfs"
    orig_rd.write_bytes(rd_in)

    c = apfs.Container(str(orig_rd))
    v = apfs.pick_volume(c, "hakios")

    def walk(oid: int, cur_dir: Path) -> None:
        for name, child_oid, _ in v.dir_entries(oid):
            ino = v.inode(child_oid)
            mode = ino.mode
            ftype = stat.S_IFMT(mode)
            target = cur_dir / name
            if ftype == stat.S_IFDIR:
                target.mkdir(exist_ok=True)
                target.chmod(stat.S_IMODE(mode))
                walk(child_oid, target)
            elif ftype == stat.S_IFLNK:
                os.symlink(ino.contents().rstrip(b"\x00").decode("utf-8"), target)
            elif ftype == stat.S_IFREG:
                target.write_bytes(ino.contents())
                target.chmod(stat.S_IMODE(mode))

    walk(2, tree)
    c.close()

    dst_bin = tree / "lib/HakiosMetal.bundle/HakiosMetal"
    shutil.copy2(NM_BIN, dst_bin)
    dst_bin.chmod(0o755)
    b = bytearray(dst_bin.read_bytes())
    struct.pack_into("<I", b, 8, 0x80000002)  # arm64e PAC00
    dst_bin.write_bytes(b)
    signed = ensure_adhoc_code_signature(dst_bin, "com.hakios.metal")
    print(f"Updated {dst_bin} (signed={signed}, size={dst_bin.stat().st_size})")

    new_rd = WORK / "new.apfs"
    subprocess.run(
        [sys.executable, "-B", str(APFS_DIR / "mkapfs.py"), "-z", "--plain", "fw",
         "-o", str(new_rd), f"hakios={tree}"],
        check=True,
    )
    rd_bytes = new_rd.read_bytes()
    print(f"New ramdisk: {len(rd_bytes)} bytes ({len(rd_bytes)/1048576:.2f} MiB)")

    out = bytearray()
    out += struct.pack("<4sI", b"XNUP", 0)
    for rname, pad, pl in chunks:
        if rname.startswith(b"ramdisk\x00"):
            pl = rd_bytes
        out += struct.pack("<16sII", rname, len(pl), pad)
        out += pl
        rem = len(pl) % 16
        if rem:
            out += b"\x00" * (16 - rem)
    out += eof_hdr
    struct.pack_into("<I", out, 4, len(out) - 8)
    assert len(out) < 32 * 1024 * 1024, f"Payload too large: {len(out)}"
    PAYLOAD.write_bytes(out)
    shutil.copy2(PAYLOAD, WIN_PAYLOAD)
    print(f"Packed {PAYLOAD}: {len(out)} bytes ({len(out)/1048576:.2f} MiB) sha256={hashlib.sha256(out).hexdigest()}")


if __name__ == "__main__":
    main()
