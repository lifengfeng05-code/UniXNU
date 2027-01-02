# UniXNU pandora

[中文](README.zh-CN.md)

Part of [UniXNU](https://github.com/UniXNU/UniXNU). Xiaomi 17 Pro (`pandora`, SM8850 / qcom,canoe), sharing SM8850 resources with a future `UniXNU-sm8850-common`.

Target: **iOS 27.3 (`24C69`)** on the iPhone 18,1 kernel collection (arm64e, 16K CPU pages).
The OS profile is `os-profiles/ios-27.3-24C69/profile.toml` in this repository, because
UniXNU has no iOS 27 profile of its own.

## Status

| Area | Status | Details |
| --- | --- | --- |
| Kernel build | ⏳ In progress | profile, defconfig and device tree in place; `build kernel` not yet green |
| Firmware (UEFI) | ⬜ Not ported | `pandoraPkg` does not exist; the sheng fork is pinned as a placeholder |
| CPU / timer | ⬜ Not ported | 6 performance + 2 prime Oryon cores described in `dts/pandora.dts` |
| Storage (UFS) | ⬜ Not ported | `ShengUfs` binds SM8550; a pandora UFS driver is required |
| Display | ⬜ Not ported | legacy display path linked; DPU addresses unverified |
| GPU (Adreno 840) | ✅ Bringup verified | Standalone `NativeMetal V2` (`0x44050a31`, Gen8 `ir3` + PM4, zero Vulkan/Turnip) verified on Xiaomi 17 Pro iOS 27.3 desktop (`reports/pandora-nativemetal-a840.md`) |
| Input | ⬜ Not ported | keyboard/buttons through `ShengHidInput`, pandora touch driver missing |
| Network | ⬜ Not ported | Wi-Fi/BT companion components not selected |

Everything marked ⬜ needs board code or a shared SM8850 repository. The kernel step is the
first goal: a `kernel.macho` built from the pinned XNU source with the 24C69 collection.

## Repository layout

| Path | Contents |
| --- | --- |
| `board.toml` | board identity, components, kernel archives, payload and boot image inputs |
| `feeds.toml`, `unixnu.lock` | pinned source commits (`xnu`, `sm8850`, Apple references) |
| `configs/` | defconfigs: `pandora_ipados27`, `pandora_ipados27_4k`, `pandora_bringup` |
| `os-profiles/ios-27.3-24C69/` | OS profile for build 24C69 |
| `dts/pandora.dts` | board hardware description |
| `patches/xnu/series` | device patch series (empty until pandora patches exist) |
| `patches/nativemetal-a840/` | Adreno 840v2 (Gen8) NativeMetal V2 patch series, A8XX XML headers, and iOS 16.5 SDK compat header |
| `scripts/pandora-nativemetal-a840/` | RAM-only experimental payload packer and on-device AGX ABI / Metal pixel & compute probes |
| `reports/pandora-nativemetal-a840.md` | Real-hardware Adreno 840v2 NativeMetal V2 bringup report |
| `.github/workflows/kernel.yml` | kernel-only CI |

## Build

```sh
git clone --recurse-submodules https://github.com/UniXNU/UniXNU
git clone --recurse-submodules https://github.com/lifengfeng05-code/UniXNU UniXNU-pandora
cd UniXNU
./unixnu defconfig pandora_ipados27_defconfig --device ../UniXNU-pandora
./unixnu fetch
./unixnu status --os ios-27.3-24C69 --json
./unixnu ipsw info --os ios-27.3-24C69
./unixnu tree --os ios-27.3-24C69
./unixnu build kernel --device ../UniXNU-pandora --os ios-27.3-24C69
```

Kernel output: `out/pandora/ios-27.3-24C69/pandora_ipados27/kernel/kernel.macho`.
Logs of every step: `out/pandora/ios-27.3-24C69/pandora_ipados27/logs/`.

In GitHub: **Actions → kernel → Run workflow**, `os = ios-27.3-24C69`. The job prints the
decoded kernelcache and its sha256, and uploads `kernel.macho` with all logs.

## Pins still open

These values come from the 24C69 images and are filled after the first successful run:

* `[kernel.prelink] kernelcache_sha256` — sha256 of the decoded kernel collection.
* `[kernel.prelink] early_security_init` — `com.apple.driver.AppleMobileFileIntegrity=<address>`.
* `[root]` — APFS volume UUIDs and image sha256 of `OS` and `Cryptex1,SystemOS`.
* `[payload.adt] chip_id`, `[userdata]` geometry, `[firmware]` DSC/FD of `pandoraPkg`.

## License

BSD-2-Clause-Patent, see [LICENSE](LICENSE).
