#!/usr/bin/env python3
"""
Build a completely isolated RAM-only experimental payload for Pandora (Adreno 840v2)
that injects NativeAdrenoMetalV2.bundle at /hakios/lib/HakiosMetal.bundle and
a840_native_abi_smoke at /hakios/bin/a840_native_abi_smoke INSIDE md0 RAM disk,
keeping v9 DSU 100% read-only (ufs_write=0) and untouched!
"""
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

ORIG_RAMDISK = Path("/opt/work/ios27_mi17/backups/pandora-24C69-m2v-v9-20270101/pandora-24C69-metal-ramdisk-21.apfs")
ORIG_PAYLOAD = Path("/opt/work/ios27_mi17/backups/pandora-24C69-m2v-v9-20270101/payloads/pandora-24C69-desktop-metal-32a-bt-fw.payload")
NEW_KERNEL = Path("/opt/work/ios27_mi17/exp-nativemetal-a840/kernel/xnu/BUILD/obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837")
NM_BUNDLE_SRC = Path("/opt/work/ios27_mi17/exp-nativemetal-a840/bundle-out/NativeAdrenoMetalV2.bundle")
SMOKE_SRC = Path("/opt/work/ios27_mi17/exp-nativemetal-a840/smoke-ios/a840_native_abi_smoke")

OUT_DIR = Path("/opt/work/ios27_mi17/exp-nativemetal-a840/payload-out")
TREE_DIR = OUT_DIR / "ramdisk-exp-tree"
OUT_RAMDISK = OUT_DIR / "ramdisk-exp-nativemetal.apfs"
OUT_PAYLOAD = OUT_DIR / "pandora-24C69-exp-nativemetal-a840-desktop.payload"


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


def extract_apfs_tree(img_path: Path, dst_root: Path) -> None:
    if dst_root.exists():
        shutil.rmtree(dst_root)
    dst_root.mkdir(parents=True)
    c = apfs.Container(str(img_path))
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
                link_bytes = ino.contents()
                os.symlink(link_bytes.rstrip(b"\x00").decode("utf-8"), target)
            elif ftype == stat.S_IFREG:
                target.write_bytes(ino.contents())
                target.chmod(stat.S_IMODE(mode))

    walk(2, dst_root)
    c.close()


def main() -> None:
    print("1. Extracting read-only backup ramdisk-21.apfs ->", TREE_DIR)
    extract_apfs_tree(ORIG_RAMDISK, TREE_DIR)

    # 2. Replace lib/HakiosMetal.bundle symlink with real NativeAdrenoMetalV2.bundle (arm64e PAC00)!
    dst_bundle = TREE_DIR / "lib/HakiosMetal.bundle"
    if dst_bundle.is_symlink() or dst_bundle.exists():
        if dst_bundle.is_symlink() or dst_bundle.is_file():
            dst_bundle.unlink()
        else:
            shutil.rmtree(dst_bundle)
    dst_bundle.mkdir(parents=True)
    nm_bin = dst_bundle / "HakiosMetal"
    shutil.copy2(NM_BUNDLE_SRC / "NativeAdrenoMetalV2", nm_bin)
    nm_bin.chmod(0o755)
    # Match iOS 27 (24C69) arm64e PAC00 (E USR00, cpusubtype=0x80000002) required by arm64e backboardd/dyld
    raw_bin = bytearray(nm_bin.read_bytes())
    struct.pack_into("<I", raw_bin, 8, 0x80000002)
    nm_bin.write_bytes(raw_bin)
    signed_nm = ensure_adhoc_code_signature(nm_bin, "com.hakios.metal")
    (dst_bundle / "Info.plist").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n'
        '<dict>\n'
        '\t<key>CFBundleIdentifier</key>\n'
        '\t<string>com.hakios.metal</string>\n'
        '\t<key>CFBundleName</key>\n'
        '\t<string>HakiosMetal</string>\n'
        '\t<key>CFBundleExecutable</key>\n'
        '\t<string>HakiosMetal</string>\n'
        '\t<key>CFBundlePackageType</key>\n'
        '\t<string>BNDL</string>\n'
        '\t<key>CFBundleInfoDictionaryVersion</key>\n'
        '\t<string>6.0</string>\n'
        '\t<key>CFBundleVersion</key>\n'
        '\t<string>200</string>\n'
        '\t<key>CFBundleSupportedPlatforms</key>\n'
        '\t<array>\n'
        '\t\t<string>iPhoneOS</string>\n'
        '\t</array>\n'
        '\t<key>NSPrincipalClass</key>\n'
        '\t<string>NativeAdrenoMetalDevice</string>\n'
        '</dict>\n'
        '</plist>\n'
    )
    (TREE_DIR / "lib/NativeAdrenoMetal.publish").write_text("1\n")
    print(f"2. Installed arm64e PAC00 NativeAdrenoMetalV2 at /hakios/lib/HakiosMetal.bundle/HakiosMetal (signed={signed_nm}, publish marker created)")

    # 3. Install a840_native_abi_smoke + add to etc/rc.jobs
    dst_smoke = TREE_DIR / "bin/a840_native_abi_smoke"
    shutil.copy2(SMOKE_SRC, dst_smoke)
    dst_smoke.chmod(0o755)
    signed_sm = ensure_adhoc_code_signature(dst_smoke, "com.unixnu.a840_native_abi_smoke")
    rc_jobs = TREE_DIR / "etc/rc.jobs"
    rc_txt = rc_jobs.read_text()
    if "a840_native_abi_smoke" not in rc_txt:
        rc_jobs.write_text("/hakios/bin/a840_native_abi_smoke\n" + rc_txt)
    print(f"3. Installed a840_native_abi_smoke (signed={signed_sm}) and hooked into etc/rc.jobs")

    # 4. Build compressed APFS RAM disk (keeping fw plain)
    if OUT_RAMDISK.exists():
        OUT_RAMDISK.unlink()
    subprocess.run(
        [sys.executable, "-B", str(APFS_DIR / "mkapfs.py"), "-z", "--plain", "fw",
         "-o", str(OUT_RAMDISK), f"hakios={TREE_DIR}"],
        check=True,
    )
    rd_bytes = OUT_RAMDISK.read_bytes()
    print(f"4. Built RAM disk {OUT_RAMDISK}: {len(rd_bytes)} bytes ({len(rd_bytes)/1048576:.2f} MiB)")

    # 5. Pack XNUP payload with new kernel, new ramdisk, original identity, cmdline + metal_nm=1
    data = ORIG_PAYLOAD.read_bytes()
    pos = 8
    chunks = []
    for _ in range(4):
        rname, sz, pad = struct.unpack("<16sII", data[pos:pos+24])
        pl = data[pos+24:pos+24+sz]
        chunks.append((rname, pad, pl))
        pos += 24 + ((sz + 15) & ~15)
    eof_hdr = data[pos:]
    assert len(eof_hdr) == 24 and all(b == 0 for b in eof_hdr)

    kbytes = NEW_KERNEL.read_bytes()
    out = bytearray()
    out += struct.pack("<4sI", b"XNUP", 0)
    for rname, pad, pl in chunks:
        if rname.startswith(b"kernel\x00"):
            pl = kbytes
        elif rname.startswith(b"ramdisk\x00"):
            pl = rd_bytes
        elif rname.startswith(b"cmdline\x00"):
            s = pl.decode("utf-8").strip()
            # Keep ufs_write=0, replace metal_m2v=1 with metal_nm=1
            s = s.replace("metal_m2v=1", "metal_nm=1")
            if "metal_nm=1" not in s:
                s += " metal_nm=1"
            pl = (s + "\n").encode("utf-8")
            print("5. cmdline:", s)
        out += struct.pack("<16sII", rname, len(pl), pad)
        out += pl
        rem = len(pl) % 16
        if rem:
            out += b"\x00" * (16 - rem)
    out += eof_hdr
    struct.pack_into("<I", out, 4, len(out) - 8)
    OUT_PAYLOAD.write_bytes(out)
    sha = hashlib.sha256(out).hexdigest()
    print(f"6. Packed {OUT_PAYLOAD}: {len(out)} bytes ({len(out)/1048576:.2f} MiB) SHA256={sha}")


if __name__ == "__main__":
    main()
