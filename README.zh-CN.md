# UniXNU pandora

[English](README.md)

属于 [UniXNU](https://github.com/UniXNU/UniXNU)。小米 17 Pro（`pandora`，SM8850 / qcom,canoe），与将来的 `UniXNU-sm8850-common` 共享 SM8850 资源。

目标：**iOS 27.3（`24C69`）**，基于 iPhone 18,1 的内核集（arm64e，16K CPU 页）。
OS 配置放在本仓库的 `os-profiles/ios-27.3-24C69/profile.toml`，因为 UniXNU 自身没有 iOS 27 配置。

## 状态

| 部分 | 状态 | 说明 |
| --- | --- | --- |
| 内核构建 | ⏳ 进行中 | 配置、defconfig、设备树已就位；`build kernel` 尚未跑通 |
| 固件（UEFI） | ⬜ 未移植 | `pandoraPkg` 尚不存在，暂以 sheng 分支占位 |
| CPU / 定时器 | ⬜ 未移植 | `dts/pandora.dts` 描述 6 性能核 + 2 超级核 |
| 存储（UFS） | ⬜ 未移植 | `ShengUfs` 绑定 SM8550，需要 pandora 的 UFS 驱动 |
| 显示 | ⬜ 未移植 | 已链接旧式显示通路，DPU 地址未核实 |
| GPU（Adreno 840） | ✅ 真机跑通 | 独立原生 `NativeMetal V2`（`0x44050a31`，Gen8 `ir3` + PM4，零 Vulkan/Turnip）已在小米 17 Pro iOS 27.3 真机点亮完整桌面（详见 `reports/pandora-nativemetal-a840.md`） |
| 输入 | ⬜ 未移植 | 按键走 `ShengHidInput`，缺少 pandora 触摸驱动 |
| 网络 | ⬜ 未移植 | Wi-Fi / 蓝牙组件未选择 |

标 ⬜ 的项目都需要板级代码或共享的 SM8850 仓库。第一阶段目标是内核：用固定的 XNU 源码
配合 24C69 内核集产出 `kernel.macho`。

## 仓库结构

| 路径 | 内容 |
| --- | --- |
| `board.toml` | 板级身份、组件、内核归档、payload 与启动镜像输入 |
| `feeds.toml`、`unixnu.lock` | 固定源码提交（`xnu`、`sm8850`、Apple 参考源） |
| `configs/` | `pandora_ipados27`、`pandora_ipados27_4k`、`pandora_bringup` |
| `os-profiles/ios-27.3-24C69/` | 24C69 的 OS 配置 |
| `dts/pandora.dts` | 板级硬件描述 |
| `patches/xnu/series` | 设备补丁序列（pandora 补丁写出前为空） |
| `patches/nativemetal-a840/` | Adreno 840v2（Gen8）NativeMetal V2 补丁序列、A8XX 描述符头文件与 iOS 16.5 SDK 兼容头 |
| `scripts/pandora-nativemetal-a840/` | 纯内存实验载荷打包脚本与真机 AGX ABI / Metal 像素与计算探针 |
| `reports/pandora-nativemetal-a840.md` | 小米 17 Pro Adreno 840v2 NativeMetal V2 真机点亮报告 |
| `.github/workflows/kernel.yml` | 仅构建内核的 CI |

## 构建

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

内核输出：`out/pandora/ios-27.3-24C69/pandora_ipados27/kernel/kernel.macho`，
各步骤日志在 `out/pandora/ios-27.3-24C69/pandora_ipados27/logs/`。

GitHub 上：**Actions → kernel → Run workflow**，`os = ios-27.3-24C69`。任务会打印解码后的
kernelcache 及其 sha256，并上传 `kernel.macho` 与全部日志。

## 待填的固定值

以下值来自 24C69 镜像，首次跑通后填入：

* `[kernel.prelink] kernelcache_sha256` — 解码后内核集的 sha256。
* `[kernel.prelink] early_security_init` — `com.apple.driver.AppleMobileFileIntegrity=<地址>`。
* `[root]` — `OS` 与 `Cryptex1,SystemOS` 的 APFS 卷 UUID 和镜像 sha256。
* `[payload.adt] chip_id`、`[userdata]` 几何、`[firmware]` 的 `pandoraPkg` DSC/FD。

## 许可

BSD-2-Clause-Patent，见 [LICENSE](LICENSE)。
