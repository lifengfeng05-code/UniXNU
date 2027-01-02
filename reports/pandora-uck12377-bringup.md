# Xiaomi 17 Pro (`pandora`, SM8850) — `uck-12377` + `NativeMetal V2` Full Bringup Report

**Date**: 2027-01-03  
**Device**: Xiaomi 17 Pro (`pandora`, `25098PN5AC`, Qualcomm SM8850 `qcom,canoe`, Adreno 840v2 `0x44050a31`, 12 GiB RAM)  
**Target OS**: iOS 27.3 (`24C69`, arm64e / 16 KiB software page over 4 KiB granule)  
**Kernel Base**: [`lifengfeng05-code/kernel_common`](https://github.com/lifengfeng05-code/kernel_common) branch `pandora/uck-12377` @ `79e870f5f863b25915362212b13b50e7dd25a413` (based on `uck-12377` / Apple `xnu-12377.121.6`, base `7e8e5f32ac5f`)  
**GPU Stack**: Standalone `NativeMetal V2` (`exp/a840-gen8` @ `9cbef28d742459107a931d92ac85d91677be0b6f`, Gen8 `ir3` + PM4, zero Vulkan/Turnip)  
**Boot Mode**: RAM-only via `xnuloader` (`ufs_write=0`, zero writes to UFS / Android partitions)

---

## 1. Verified Hardware & System Status

| Subsystem | Status | Live Verification Notes |
| --- | --- | --- |
| **Boot Time** | ✅ Verified | **~10–20 s** cold RAM boot to `SpringBoard` desktop (`VM_WIMG_WCOMB` boot framebuffer console) |
| **Kernel Stability** | ✅ Verified | **380 processes** running, **0 kernel panics**, **0 `backboardd`/`SpringBoard` crashes** |
| **CPU SMP + Idle + DVFS** | ✅ Verified | All **7 Oryon cores (`CPU 0..6`)** online (`0` secondary boot timeouts), **PSCI deep idle** (`firmware refusal 0`), **SCMI-Perf DVFS** scaling up to **3.65 GHz** |
| **GPU (Adreno 840v2)** | ✅ Verified | `NativeMetal V2` (`0x44050a31`), **61–89 FPS** desktop/UI, **222–902 MHz** GPU DVFS, **0 GPU faults** |
| **Display & Backlight** | ✅ Verified | Main OLED (`1220×2656`, 120 Hz TE `fb_direct`), DCS Backlight control, Rear Display (`/dev/hakios-rear`) |
| **Touch & Buttons** | ✅ Verified | Synaptics S3910 multi-touch + PMIC power/volume buttons |
| **Audio** | ✅ Verified | ADSP + CS35L43 speaker amps (`18 dB`) + CoreAudio RT thread policy clamp |
| **Wi-Fi 7** | ✅ Verified | Qualcomm Peach Wi-Fi 7 associated, DHCP (`192.168.31.86`), TCP `ESTABLISHED` (2 ms RTT), `MobileSafari` + `WebKit.Networking` active |
| **Bluetooth** | ✅ Verified | Firmware `gngbtfw20.tlv` loaded & initialized |
| **5G Modem & IPA** | ✅ Verified | `mpss` + `ipa55` active (`0/0 faults`) |
| **Power & Thermal** | ✅ Verified | Battery (`vbat`) + thermal sensors reporting live |

---

## 2. Key `uck-12377` Kernel Port Milestones (30 Commits in `patches/uck-12377/`)

1. **All 254 SM8850 Pandora Drivers + APFS/RAMFS + Mini/Board IOKit** (`a1f78a8`..`83808e8`):
   - Ported the complete board driver suite, APFS/RAMFS vnode ops, GICv3 IRQ, PSCI SMP, `GenericARMPE`, `MiniAppleKeyStore`, `minimac_policy_init()` (AMFI/Sandbox MACF), and 16 KiB software `PAGE_SIZE` over 4 KiB granule with ARMv8.1 PAN.
2. **FIPS POST Integrity with `xnuloader`** (`d7bb9d3`):
   - Placed `loader_stub_slot` in `__DATA,__data` so `xnuloader` runtime patching does not alter `__TEXT_EXEC` FIPS POST HMAC.
3. **7-Core Oryon SMP Secondary Bringup** (`343c799`, `2d7b058`):
   - Initialized `ResetHandlerData` / `start_cpu_paddr` before secondary `cpu_start()` and inserted `isb sy` after `msr CPACR_EL1, x0` in `osfmk/arm64/start.s` so clang-vectorized `_phystokv` (`dup.2d`) never traps on secondary CPUs.
4. **iOS 27.3 Userspace & Darwin 27 `posix_spawnattr` Compatibility** (`11249e6`, `c3a1b85`):
   - Fixed Darwin 27 `posix_spawnattr` `0x100` tail offset (`PSA_DARWIN27_SIZE` / `PSA_DARWIN27_TAIL = 0xb4`), eliminating `task_fatal_port_no_senders` self-`SIGKILL` on spawned daemons.
   - Ported `mach_msg_filter` (`KERN_SUCCESS` + `*filter_policy_id = 0`), `/dev/console` `0666`, `ATTR_CMN_FULLPATH` in `VFS_DFLT_ATTR_CMN`, `bindfs` PID 1 init, mounted Cryptexes in `vm_unix.c`, CoreAudio RT clamp, and `vm_remap` NULL-object submap.
5. **Runtime Stability & Memory Safety** (`fc5dc3e`, `33b60a6`, `3ab6067`):
   - Disabled DEVELOPMENT `sched_hygiene` 625 µs interrupt-masked panic on `BCM2837`/SM8850.
   - Guarded non-kernel `csb_entitlements` in `cs_blob_cleanup()`, added `hakios_normal_nc_lo/hi` WCOMB Normal NC mapping, and capped VM compressor pool at 8 GiB.
   - Guarded `if (!gLoadedKextSummaries)` in `OSKext::foreachKextInBacktrace()`, eliminating kernel data aborts during Wi-Fi/telemetry backtraces.
6. **GPU–Display Sync & 10s Fast Boot** (`30edf17`, `3ab6067`, `79e870f`):
   - Synchronized `MiniIOSurfaceDrawn()` against `hakios_gpu_last()` when `NativeMetal V2` leaves `surface->drawn == 0`, skipped redundant 4.8 ms CPU `dc cvac` when `hakios_gpu_ready()`, and bounded direct-display swap latch wait to 16 ms (`THREAD_ABORTSAFE`).
   - Mapped the boot framebuffer console as `VM_WIMG_WCOMB` on `BCM2837` in `osfmk/console/video_console.c`, cutting verbose boot time from ~160–180 s down to **~10–20 s**.

---

## 3. Artifacts & Scripts in This Repository

- `patches/uck-12377/` — Full 30-commit `git format-patch` series from `uck-12377` (`7e8e5f32ac5f`) to `pandora/uck-12377` (`79e870f5f863`).
- `patches/nativemetal-a840/` — Stable Adreno 840v2 `NativeMetal V2` (`9cbef28d7424`) patch series, A8XX XML headers, and iOS SDK compat header.
- `patches/unixnu/0001-allow-local-xnu-revision.patch` — Minor `build-xnu-4k-baseline.sh` patch allowing custom `uck-12377` revisions.
- `scripts/pandora-uck12377/pack_uck12377_payload.py` — RAM-only `uck-12377` payload packer.
- `scripts/pandora-uck12377/update_ramdisk_nativemetal.py` — Ramdisk `NativeAdrenoMetalV2.bundle` updater.
