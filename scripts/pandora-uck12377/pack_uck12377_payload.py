#!/usr/bin/env python3
import os, sys, json, shutil, struct, hashlib

sys.path.insert(0, "/opt/work/ios27_mi17/exp-uck12377-pandora/device-pandora/tools/loader")
sys.path.insert(0, "/opt/work/ios27_mi17/exp-uck12377-pandora/stage1-boot")
import mkpayload_nofix as unixnu_mkp

objdir = "/opt/work/ios27_mi17/exp-uck12377-pandora/UniXNU/out/pandora/ios-27.3-24C69/pandora_ipados27/tree/build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837"
unstripped = os.path.join(objdir, "mach.development.bcm2837.unstripped")
hmac_json = unstripped + ".crypto-hmac.json"
stripped = os.path.join(objdir, "mach.development.bcm2837")
stage2 = "/opt/work/ios27_mi17/exp-uck12377-pandora/stage2-boot"
out_macho = os.path.join(stage2, "mach.uck12377.stripped.resolved.sealed")
out_payload = os.path.join(stage2, "pandora-uck12377-desktop.payload")
win_payload = "/mnt/f/xiaomi17pro/pandora-staging/pandora-uck12377-desktop.payload"

old = open(out_payload, "rb").read()
magic, total = struct.unpack_from("<II", old, 0)
assert magic == 0x50554E58, f"bad magic {magic:#x}"
sections = []
off = 8
while off < len(old):
    raw_name, sz, _res = struct.unpack_from("<16sII", old, off)
    name = raw_name.split(b"\x00", 1)[0].decode()
    if not name:
        break
    data = old[off+24:off+24+sz]
    sections.append((name, data))
    off += 24 + sz + (-sz % 16)

def find_section(buf, seg_name, sect_name):
    magic, cputype, cpusub, ftype, ncmds, szcmds, flags, res = struct.unpack_from("<IIIIIIII", buf, 0)
    pos = 32
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", buf, pos)
        if cmd == 0x19:
            nsects = struct.unpack_from("<I", buf, pos+64)[0]
            spos = pos + 72
            for _ in range(nsects):
                sect = buf[spos:spos+16].rstrip(b"\x00").decode()
                seg = buf[spos+16:spos+32].rstrip(b"\x00").decode()
                addr, size, offset = struct.unpack_from("<QQI", buf, spos+32)
                if seg == seg_name and sect == sect_name:
                    return (offset, size, addr)
                spos += 80
        pos += cmdsize
    raise RuntimeError(f"Section {seg_name},{sect_name} not found")

meta = json.load(open(hmac_json))
ubuf = open(unstripped, "rb").read()
sbuf = bytearray(open(stripped, "rb").read())

# 1. Copy prepatched __TEXT_EXEC,__text from .unstripped
uoff, usz, _ = find_section(ubuf, "__TEXT_EXEC", "__text")
soff, ssz, _ = find_section(sbuf, "__TEXT_EXEC", "__text")
assert usz == ssz == meta["code_bytes"], f"__text size mismatch: {usz} vs {ssz} vs {meta['code_bytes']}"
sbuf[soff:soff+ssz] = ubuf[uoff:uoff+usz]

# 2. Copy 32-byte sealed HMAC from .unstripped (__TEXT,__const)
hmac_off = int(meta["hmac_file_offset"], 16)
hmac_bytes = ubuf[hmac_off:hmac_off+32]
assert hmac_bytes.hex() == meta["hmac_sha256"], f"HMAC mismatch in unstripped: {hmac_bytes.hex()} != {meta['hmac_sha256']}"
sbuf[hmac_off:hmac_off+32] = hmac_bytes

# 3. Resolve LC_DYLD_CHAINED_FIXUPS in-place
m = unixnu_mkp.parse_macho(bytes(sbuf))
nfix = unixnu_mkp.apply_chained_fixups(sbuf, m)
print(f"Applied {nfix} chained fixups")

# 4. Verify __TEXT_EXEC,__text and 32-byte HMAC untouched
assert sbuf[soff:soff+ssz] == ubuf[uoff:uoff+usz], "__TEXT_EXEC,__text changed after fixups!"
assert sbuf[hmac_off:hmac_off+32] == hmac_bytes, "HMAC changed after fixups!"
print(f"hmac_match=True ({meta['hmac_sha256']})")

# 5. Verify XNULDRST is in __DATA,__data
doff, dsz, _ = find_section(sbuf, "__DATA", "__data")
idx = sbuf.find(b"XNULDRST")
assert doff <= idx < doff + dsz, f"XNULDRST at {idx:#x} not in __DATA,__data ({doff:#x}..{doff+dsz:#x})"
print(f"XNULDRST verified in __DATA,__data at file offset {idx:#x}")

with open(out_macho, "wb") as f:
    f.write(sbuf)

body = bytearray()
for name, data in sections:
    if name == "kernel":
        data = bytes(sbuf)
    body += struct.pack("<16sII", name.encode(), len(data), 0) + data + b"\x00" * (-len(data) % 16)
body += b"\x00" * 24

payload = struct.pack("<II", 0x50554E58, len(body)) + bytes(body)
assert len(payload) < 32 * 1024 * 1024, f"Payload too large: {len(payload)}"
with open(out_payload, "wb") as f:
    f.write(payload)
shutil.copy2(out_payload, win_payload)
sha = hashlib.sha256(payload).hexdigest()
print(f"Packed {out_payload}: {len(payload)} bytes ({len(payload)/1048576:.2f} MiB), sha256={sha}")
