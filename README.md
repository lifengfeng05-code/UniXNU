# UniXNU pandora (Xiaomi 17 Pro, SM8850 / Adreno 840v2)

[中文](README.zh-CN.md)

Part of [UniXNU](https://github.com/UniXNU/UniXNU). Complete device support for **Xiaomi 17 Pro (`pandora`, `25098PN5AC`, Qualcomm SM8850 `qcom,canoe`, Adreno 840v2 `0x44050a31`)** running **iOS 27.3 (`24C69`)** on top of [`lifengfeng05-code/kernel_common`](https://github.com/lifengfeng05-code/kernel_common/tree/pandora/uck-12377) (`pandora/uck-12377`, Apple `xnu-12377.121.6`) and standalone **`NativeMetal V2`**.

## Status (Real-Hardware Verified on Xiaomi 17 Pro)

| Area | Status | Details |
| --- | --- | --- |
| Kernel (`uck-12377`) | ✅ Verified | `pandora/uck-12377` @ `79e870f` (`xnu-12377.121.6`); **~10–20 s** cold RAM boot to `SpringBoard`, 380 processes, 0 panics (`reports/pandora-uck12377-bringup.md`) |
| CPU / SMP / DVFS | ✅ Verified | All **7 Oryon cores (`CPU 0..6`)** online + **PSCI deep idle** (`0` refusals) + **SCMI-Perf DVFS** (up to 3.65 GHz) |
| GPU (Adreno 840v2) | ✅ Verified | Standalone `NativeMetal V2` (`0x44050a31`, `9cbef28`, Gen8 `ir3` + PM4, zero Vulkan/Turnip): **61–89 FPS**, 222–902 MHz DVFS, 0 GPU faults (`reports/pandora-nativemetal-a840.md`) |
| Display & Backlight | ✅ Verified | Main OLED (`1220×2656`, 120 Hz TE `fb_direct`), DCS backlight, Rear Display (`/dev/hakios-rear`) |
| Input | ✅ Verified | Synaptics S3910 multi-touch + PMIC power/volume buttons |
| Audio | ✅ Verified | ADSP + CS35L43 speaker amps (`18 dB`) + CoreAudio RT thread policy clamp |
| Wi-Fi 7 & Bluetooth | ✅ Verified | Qualcomm Peach Wi-Fi 7 (DHCP + TCP + `MobileSafari`), Bluetooth (`gngbtfw20.tlv`) |
| 5G Modem & IPA | ✅ Verified | `mpss` + `ipa55` (`0/0 faults`) |
| Battery & Thermal | ✅ Verified | `vbat` + thermal sensors live |
| Boot Safety | ✅ RAM-only | `xnuloader` RAM-only boot (`ufs_write=0`, never touches UFS/Android partitions) |

## Repository layout

| Path | Contents |
| --- | --- |
| `board.toml` | board identity, components, kernel archives, payload and boot image inputs |
| `feeds.toml`, `unixnu.lock` | pinned source commits (`lifengfeng05-code/kernel_common` `pandora/uck-12377`, `sm8850`, Apple references) |
| `configs/` | defconfigs: `pandora_ipados27`, `pandora_ipados27_4k`, `pandora_bringup` |
| `os-profiles/ios-27.3-24C69/` | OS profile for iOS 27.3 (`24C69`) |
| `dts/pandora.dts` | board hardware description |
| `patches/uck-12377/` | complete 30-commit `pandora/uck-12377` kernel patch series (all 254 SM8850 drivers + iOS 27.3 bringup fixes) |
| `patches/nativemetal-a840/` | Adreno 840v2 (Gen8) `NativeMetal V2` (`9cbef28`) patch series, A8XX XML headers, and iOS SDK compat header |
| `patches/xnu/`, `patches/unixnu/` | device-level XNU & UniXNU build script patches |
| `scripts/pandora-uck12377/` | RAM-only `uck-12377` payload packer and ramdisk `NativeMetal` updater |
| `scripts/pandora-nativemetal-a840/` | experimental payload packer and on-device AGX ABI / Metal pixel & compute probes |
| `reports/pandora-uck12377-bringup.md` | Full `uck-12377` + `NativeMetal V2` real-hardware verification report |
| `reports/pandora-nativemetal-a840.md` | Real-hardware Adreno 840v2 `NativeMetal V2` bringup report |

## Build

```sh
git clone --recurse-submodules https://github.com/UniXNU/UniXNU
git clone --recurse-submodules https://github.com/lifengfeng05-code/UniXNU UniXNU-pandora
cd UniXNU
git apply ../UniXNU-pandora/patches/unixnu/0001-allow-local-xnu-revision.patch
./unixnu defconfig pandora_ipados27_defconfig --device ../UniXNU-pandora
./unixnu fetch
./unixnu build kernel --device ../UniXNU-pandora --os ios-27.3-24C69
```

Kernel output: `out/pandora/ios-27.3-24C69/pandora_ipados27/kernel/kernel.macho`.

## License

BSD-2-Clause-Patent, see [LICENSE](LICENSE).
