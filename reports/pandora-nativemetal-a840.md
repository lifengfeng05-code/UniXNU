# Xiaomi 17 Pro (`pandora`, Adreno 840v2) — NativeMetal V2 Real-Hardware Bringup Report

- **Device**: Xiaomi 17 Pro (`pandora`, `25098PN5AC`, SM8850 `qcom,canoe`)
- **GPU**: Qualcomm Adreno 840v2 (`A8XX`, `a8xx_gen2`, `chip_id = 0x44050a31`, 18 MiB GMEM, 6 CCUs)
- **OS**: iOS 27.3 (`24C69`, arm64e, 16K pages)
- **Driver**: Standalone [`UniXNU/NativeMetal`](https://github.com/UniXNU/NativeMetal) (`AIR -> NIR -> Mesa 85fda3b Gen8 IR3`, native PM4, `NativeAdrenoMetalV2.bundle`, **zero Vulkan / zero Turnip / zero metal2vulkan**)
- **Upstream Base**: `90c350e` + Adreno 840v2 Gen8 patch series (`patches/nativemetal-a840/`)

## Verified Real-Hardware Milestones (`log18`–`log22`)

| Test / Workload | Result | Evidence |
| --- | --- | --- |
| `dlopen` + `MTLCreateSystemDefaultDevice()` | ✅ Pass | `Qualcomm Adreno 840 (NativeMetal V2)`, `chip=0x44050a31 gen8=1` |
| 2D / SYSMEM Clear (`NM_CLEAR_TEST`) | ✅ Bit-exact | `status=4 err=none px=0xffff4000` |
| IOSurface Writeback (`NM_IOSURF_TEST`) | ✅ Bit-exact | `status=4 err=none surf_px=0xff00ff00` |
| 3D Pipeline Triangle (`NM_DRAW_TEST`) | ✅ Bit-exact | `status=4 err=none px=0xff0000ff` (blue over red clear) |
| Gen8 IR3 Compute Shader (`NM_CS_TEST`) | ✅ Bit-exact | `status=4 err=none out=0xcafebabe 0xcafebabf 0xcafebac0 0xcafebac1` |
| iOS 27 Desktop (`backboardd` + `SpringBoard` + `iconservicesagent`) | ✅ Live on screen | Full-color Home Screen, app icons (`transparent_aborts=0`, `placeholder_count=0`), rounded widgets, smooth Gaussian blur (`narrow_blur_19_compute`, `backdrop_capture_compute_tile_lph`), Settings |
| GPU Stability | ✅ 0 recoveries | `dgpu: gpu: the core recovered 0 times` across boot + desktop probes |

## Key Engineering Fixes for Adreno 840v2 (`0x44050a31`) on iOS 27 `arm64e`

1. **iOS 27 `arm64e` Bundle Binary Contract** (`scripts/pandora-nativemetal-a840/build_exp_desktop_payload.py`):
   - Patch Mach-O `cpusubtype` to `0x80000002` (`ARM64 E USR00` / `PAC00`) for Pandora's pacstripped userland.
   - Link with `-Wl,-platform_version,ios,16.0,16.5 -Wl,-fixup_chains -Wl,-undefined,dynamic_lookup` (`LC_DYLD_CHAINED_FIXUPS`).
   - Ad-hoc `LC_CODE_SIGNATURE` must set `execSegFlags = 0` for `MH_BUNDLE` (`filetype != 2`) and 16-byte align the signature blob.
   - Install `/hakios/lib/NativeAdrenoMetal.publish` marker required by `nm_check_publish_marker()`.
2. **Gen8 PM4 Register Remap, Mirroring & `CP_CONTEXT_REG_BUNCH`** (`cpp/pm4-a740/include/pm4_a740/a740_to_a840_remap.hpp`, `ib_writer.hpp`, `ib_writer.cpp`):
   - Auto-generated 515-entry A7XX → A8XX register offset table from Mesa `85fda3b` `a6xx.xml`.
   - Applied A8XX remap + `SP_UPDATE_CNTL` split + mirrored registers across **all three** emission paths: `emit_pkt4`, `emit_reg32`/`emit_pkt7`, and **`emit_context_reg_bunch`** (fixing unremapped viewport/scissor/VPC linkage registers).
   - Split A8XX `SP_UPDATE_CNTL` (`0xab1f`, bits 0..5 only) into `SP_CS_BINDLESS_INVALIDATE` (`0xa9c0`) and `SP_GFX_BINDLESS_INVALIDATE` (`0xab08`).
   - Mirrored A8XX context registers: `RB_MRT[i].CONTROL` → `SP_MRT_BLEND_CNTL[i]` (`0xaa04+i`), `RB_ALPHA_TEST_CNTL` → `SP_ALPHA_TEST_CNTL` (`0xaa0c`), `VPC_RAST_CNTL` (`0x930e`) → `GRAS_RAST_CNTL` (`0x8211`), `SP_PS_CNTL_0` → `RB_PS_CNTL` (`0x881f`), `VFD_CNTL_0/1` → `PC_VS_INPUT_CNTL` (`0x9b0c`).
   - Emitted A840v2 18 MiB GMEM static 3D init (`VPC_POS`/`VPC_ATTR`/`VPC_BV_POS`, `RB_CCU_CACHE_CNTL` `0x0e70000`/`0x0ff0000`, `RB_LB_PARAM_LIMIT=7`, `PC_MODE_CNTL=0x3f00`).
   - Defaulted Gen8 to `NM_RENDER_MODE_SYSMEM` (overridable via `NATIVE_METAL_FORCE_GMEM=1`) and enabled scanout frame fence sync for full-screen Gen8 SYSMEM frames (`NATIVE_METAL_SYNC_SUBMIT=0` to disable) to prevent mid-clear scanout tearing.
3. **Complete Gen8 `A8XX_TEX_MEMOBJ` & `A8XX_TEX_SAMP` Descriptors** (`descriptors_a840.hpp`, `descriptors_a740.cpp`):
   - Full `a6xx_tex_swiz` → `a8xx_tex_swiz` channel swizzle mapping (fixing `A8Unorm`/`R8Unorm` rounded-rect widget masks and `iconservicesagent` CoreImage icon compositing).
   - Gen8 `null` texture descriptor, `u8` buffer descriptor, 4 KiB-aligned `ARRAY_SLICE_OFFSET`, `TILE_ALL`, `eff_swap` for tiled/UBWC, `FLAG_BUFFER_LOGW/LOGH`, `MIN_LINE_OFFSET`, `MIN_LOD_CLAMP`, 2-plane YCbCr, and sampler `COMPARE_FUNC` / aniso / `MIPMAPING_DIS`.
4. **Upstream Sync (`90c350e`)**:
   - Rebased cleanly onto `UniXNU/NativeMetal@90c350e`, pulling in CoreImage (`#185`), nil color attachment (`#92`), compute image writes (`#177`), SYSMEM overlapping framebuffer reads (`#175`), and SIMD32 compute (`#108`).

## Files Included in This Repository

- `patches/nativemetal-a840/0001-nativemetal-adreno-840v2-gen8-support.patch` — Consolidated patch against `UniXNU/NativeMetal@90c350e`
- `patches/nativemetal-a840/series/` — Individual `git format-patch` commits
- `patches/nativemetal-a840/a8xx-headers/` — Mesa `85fda3b` generated `a8xx_descriptors.xml.h`, `a8xx_enums.xml.h`, `a8xx-descriptors-pack.xml.h`
- `patches/nativemetal-a840/ios18_metal_compat.h` — Minimal iOS 16.5 SDK forward-compatibility header
- `scripts/pandora-nativemetal-a840/build_exp_desktop_payload.py` — Isolated RAM-only experimental payload packer (`ufs_write=0`, zero modification to existing DSU/v9 backups)
- `scripts/pandora-nativemetal-a840/smoke-ios/` — Real-hardware AGX ABI + Metal pixel/compute probe (`a840_native_abi_smoke.cpp`, `nm_pixel_probe.mm`)

## Host Unit Tests

Both Gen8 unit test suites pass on host:
- `a840_remap_test`: 515 A7XX→A8XX entries, `PKT4`, burst, and `CP_CONTEXT_REG_BUNCH` verified.
- `a840_descriptors_test`: `A8XX_TEX_MEMOBJ` buffer + 2D + `A8XX_TEX_SAMP` verified.
