# UniXNU pandora（小米 17 Pro，SM8850 / Adreno 840v2）

[English](README.md)

属于 [UniXNU](https://github.com/UniXNU/UniXNU)。**小米 17 Pro（`pandora`，`25098PN5AC`，高通 SM8850 `qcom,canoe`，Adreno 840v2 `0x44050a31`）** 的完整 **iOS 27.3（`24C69`）** 设备支持，基于 [`lifengfeng05-code/kernel_common`](https://github.com/lifengfeng05-code/kernel_common/tree/pandora/uck-12377)（`pandora/uck-12377`，Apple `xnu-12377.121.6`）与独立原生 **`NativeMetal V2`**。

## 状态（小米 17 Pro 真机实测验证）

| 模块 | 状态 | 说明 |
| --- | --- | --- |
| 内核（`uck-12377`） | ✅ 真机跑通 | `pandora/uck-12377` @ `79e870f`（`xnu-12377.121.6`）；**~10–20 秒**冷启进入 `SpringBoard` 桌面，380 进程稳定运行，0 Panic（详见 `reports/pandora-uck12377-bringup.md`） |
| CPU / 多核 / 调频 | ✅ 真机跑通 | **全部 7 颗 Oryon 核心（`CPU 0..6`）**在线 + **PSCI 深度休眠**（`0` 拒绝）+ **SCMI-Perf DVFS**（最高 3.65 GHz） |
| GPU（Adreno 840v2） | ✅ 真机跑通 | 独立原生 `NativeMetal V2`（`0x44050a31`，`9cbef28`，Gen8 `ir3` + PM4，零 Vulkan/Turnip）：**61–89 FPS**，222–902 MHz 调频，0 GPU Fault（详见 `reports/pandora-nativemetal-a840.md`） |
| 显示与背光 | ✅ 真机跑通 | 主屏 OLED（`1220×2656`，120 Hz TE `fb_direct`）、DCS 背光控制、副屏（`/dev/hakios-rear`） |
| 触控与按键 | ✅ 真机跑通 | Synaptics S3910 多点触控 + PMIC 电源/音量键 |
| 音频 | ✅ 真机跑通 | ADSP + CS35L43 扬声器功放（`18 dB`）+ CoreAudio 实时线程策略适配 |
| Wi-Fi 7 与蓝牙 | ✅ 真机跑通 | 高通 Peach Wi-Fi 7（DHCP + TCP 联网 + `MobileSafari` 正常）、蓝牙（`gngbtfw20.tlv`） |
| 5G 基带与 IPA | ✅ 真机跑通 | `mpss` + `ipa55` 在线（`0/0 faults`） |
| 电池与温控 | ✅ 真机跑通 | `vbat` 电量与温度传感器实时上报 |
| 启动安全 | ✅ 纯内存启动 | 通过 `xnuloader` 纯 RAM 启动（`ufs_write=0`，不写入 UFS / Android 分区） |

## 仓库结构

| 路径 | 内容 |
| --- | --- |
| `board.toml` | 板级身份、组件、内核归档、payload 与启动镜像输入 |
| `feeds.toml`、`unixnu.lock` | 固定源码提交（`lifengfeng05-code/kernel_common` `pandora/uck-12377`、`sm8850`、Apple 参考源） |
| `configs/` | `pandora_ipados27`、`pandora_ipados27_4k`、`pandora_bringup` |
| `os-profiles/ios-27.3-24C69/` | iOS 27.3（`24C69`）OS 配置 |
| `dts/pandora.dts` | 板级硬件描述 |
| `patches/uck-12377/` | 完整 30 个 `pandora/uck-12377` 内核补丁序列（含全部 254 个 SM8850 驱动与 iOS 27.3 启动修复） |
| `patches/nativemetal-a840/` | Adreno 840v2（Gen8）`NativeMetal V2`（`9cbef28`）补丁序列、A8XX 描述符头文件与 iOS SDK 兼容头 |
| `patches/xnu/`、`patches/unixnu/` | 设备级 XNU 与 UniXNU 构建脚本补丁 |
| `scripts/pandora-uck12377/` | `uck-12377` 纯内存载荷打包脚本与 ramdisk `NativeMetal` 更新脚本 |
| `scripts/pandora-nativemetal-a840/` | 实验载荷打包脚本与真机 AGX ABI / Metal 像素与计算探针 |
| `reports/pandora-uck12377-bringup.md` | 小米 17 Pro `uck-12377` + `NativeMetal V2` 完整真机点亮报告 |
| `reports/pandora-nativemetal-a840.md` | 小米 17 Pro Adreno 840v2 `NativeMetal V2` 真机点亮报告 |

## 构建

```sh
git clone --recurse-submodules https://github.com/UniXNU/UniXNU
git clone --recurse-submodules https://github.com/lifengfeng05-code/UniXNU UniXNU-pandora
cd UniXNU
git apply ../UniXNU-pandora/patches/unixnu/0001-allow-local-xnu-revision.patch
./unixnu defconfig pandora_ipados27_defconfig --device ../UniXNU-pandora
./unixnu fetch
./unixnu build kernel --device ../UniXNU-pandora --os ios-27.3-24C69
```

内核输出：`out/pandora/ios-27.3-24C69/pandora_ipados27/kernel/kernel.macho`。

## 许可

BSD-2-Clause-Patent，见 [LICENSE](LICENSE)。
