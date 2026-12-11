# 出处与版权声明 · Attribution & provenance

> 本项目是把 iPadOS 27 (24A446) 移植到联想小新 Pad Pro GT（TB710FU）的**非商业个人研究**产物。
> 为尊重原作者，此处逐项如实列出代码来源与许可证状态。**如你是任一来源的权利人并希望某个文件被移除，请开 issue，我会立即处理。**

## 1. UniXNU core — `https://github.com/UniXNU/UniXNU`
- 角色：上游框架、OS profiles（含 `ipados-27.0.1-24A446`）、XNU 补丁、构建脚本、drivers/kits。
- 许可证：**BSD-2-Clause-Patent**（`Copyright (c) 2026, UniXNU contributors`）。许可证全文见本仓 `LICENSE`。
- 本工程中来自 core 的典型路径：`profiles/`（引用）、`patches/xnu-12377/`（引用）、大部分 `scripts/build-*.py`、`drivers/DarwinBoot/`、`kits/XnuPrelink/` 等。

## 2. TB710FU macOS 基线 — `https://github.com/limingerf/UniXNU-tb710fu`（作者 limingerf）
- 角色：同型号同平台的 macOS 27.3 硬件层（UEFI 板级包、TB710FU 驱动、`board.toml`、`configs/`、`soc/`、`package/`、`patches/`、`tools/`、验证文档）。本工程的硬件层基线来自该仓 `main@fa3f7b0` 的 `git archive` 导出。
- 贡献者（按该仓 `git shortlog`）：limingerf（主要作者）、TB710FU clean board、TB710FU Clean、lead、tb710fu-agent、codex、Doubao Agent、TB710FU Agent、fakerUZI。
- **许可证状态：该仓在导出时没有 LICENSE 文件，README 也没有授权声明。** 按惯例这属于"保留所有权利"，即本工程中源自该仓的文件**并未获得明确的再分发授权**。
- 处理立场：本仓为个人非商业研究用途，公开仅为交流复现；出处在此完整标注，**不主张对这些文件的著作权**。若权利人要求，可随时删除相关文件或整个仓库。

## 3. tb710fu-hyperos — `https://github.com/lich-wang/tb710fu-hyperos`
- 角色：免解锁刷入的原理参考（ABL 信任 testkey + EDL 9008 + 回滚索引对齐）。
- 本工程**只借鉴机制与思路，未复制其代码**（刷机命令由本机参考仓只读使用，不含在本工程的构建产物中）。

## 4. UniXNU-sheng — `https://github.com/UniXNU/UniXNU-sheng`
- 角色：官方维护的 iPadOS 27 设备（SM8550）。本工程采用其 **iOS-ABI 存储栈**作为 iPadOS 27 的根存储方案（TB710FU 的 macOS 存储脚本硬性要求 macosx ABI，无法用于 iPadOS）。
- **本工程实际包含的 sheng 源文件**（`package/` 下，用于 `build-sheng-source-storage.py` 的 `device_source()`）：
  `BootLog.c`、`BootReset.c`、`SourceStorage.cpp`、`SourceRootPolicies.cpp`、`SourceRootBinding.cpp`、`BootProcessProbe.c`、`BootUiTraceProbe.c`、`BootProcessWorker.c`、`BootWatchdogPolicy.c`、`BootDiagExport.c`、`WifiFirmware.c`、`BluetoothFirmware.c`
- 另含 `scripts/policies/ipados-27.0.1-24A446/**`（24A446 签名 policy 头，OS/SystemOS 的 volume UUID `2F8E6EED…`/`F914C62A…` 与 OS profile 一致，属设备无关的系统镜像元数据）。
- 许可证：以该仓自身声明为准。若权利人要求，可删除相关文件。

## 4b. UniXNU/ShengUfs — `https://github.com/UniXNU/ShengUfs`
- 角色：iOS-ABI 原生 UFS 驱动，本工程 **vendoring** 全部源码于 `drivers/ShengUfs/`（35 文件，官方 commit `8f7ea0f`）。
- 许可证：**BSD 2-Clause**（`Copyright (c) 2026, blu-sharky`），许可证原文见 `drivers/ShengUfs/LICENSE`。
- 本工程对其做了两处 `TB710FU` 安全修复（`gScratch` 32 KiB、`readPolicyTable` 读 `sizeof(gScratch)`），修复原因写在文件注释里。

## 5. blacktop/ipsw — `https://github.com/blacktop/ipsw`
- 角色：Linux 版 AEA 解密工具（`tools/ipsw`，v3.1.758，从官方 release 下载）。
- 该文件**未提交到 git**（已加入 `.gitignore`），仅为本地构建工具，不随源码分发。

## 本工程自身新增的内容
- `IPADOS27-README.md`、`00-基线盘点与delta清单.md`、`.github/workflows/ipados27-userdata.yml`、`configs/tb710fu_ipados27_defconfig`，以及对 `board.toml` / `.gitignore` 的修改：为本工程作者为本移植目的新写，可在本项目语境下自由使用。

## 免责声明
本工程按"现状"提供，不提供任何明示或默示担保。移植第三方系统到自有设备可能违反设备保修条款或当地法律；使用者需自行判断并承担风险。本工程与 Apple、Lenovo、Qualcomm 及上述各上游项目官方无任何隶属或背书关系。
