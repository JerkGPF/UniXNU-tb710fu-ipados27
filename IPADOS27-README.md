# TB710FU · iPadOS 27 (24A446) 移植工程入口

目标：给联想小新 Pad Pro GT（TB710FU / SM8650Q-AB 六核 / 8 GB RAM + 128 GB UFS）**免解锁刷入 iPadOS 27**。

> **出处与版权**：本工程硬件层源自 `github.com/limingerf/UniXNU-tb710fu`（作者 limingerf），该仓在导出时**无 LICENSE 文件**；UniXNU core 为 BSD-2-Clause-Patent。本工程为非商业个人研究，完整逐项出处见 **[ATTRIBUTION.md](ATTRIBUTION.md)**，许可证见 [LICENSE](LICENSE)。若你是权利人并要求移除，请开 issue，我会立即处理。

> 原 `README.md` / `STATUS.md` 是上游 macOS 27.3 基线的完整硬件验证记录，**保留不动**——它们是本工程硬件层的证据来源。

## 工程来源（为什么是干净的）
- 基线：`UniXNU-tb710fu@main fa3f7b0` 的 `git archive` 导出——同型号同平台、真机跑通 macOS 27.3 完整桌面的**已验证硬件层**。
- **不含**旧半成品 `UniXNU-tb710fu-iPadOS` 的 32 项未提交诊断改动（自建 NativeUfs/BootLog/Data 链、3 GiB 窗口、initproc-hold、dyld thunk 等偏航产物）。
- 只叠加 iPadOS 27 delta：os_profile、defconfig、config fragment、kernel_args、payload.adt 身份。

## 当前状态
**静态骨架已完成并通过设备无关验证**。未构建内核、未预链接、未签名、未刷机、未碰设备。

- `00-基线盘点与delta清单.md`：**必读**。完整 delta 清单 + 根因 + 证据 + 待解决阻塞 + 红线 + 静态验证结果。
- `board.toml`：iPadOS 27 配置（硬件层保留 main 已验证值）。
- `configs/tb710fu_ipados27_defconfig`：iPadOS 27 source-storage 根链 + TB710FU 硬件 archive。
- `configs/tb710fu_macos_defconfig`：原基线保留，仅作对照，不再使用。

## 静态验证（2026-12-11，构建机 x86_64）
- `unixnu status --json` PASS：OS profile / arch / kernelcache_sha256 / prelink policy 均正确切到 24A446。
- `unixnu defconfig` PASS：识别新 defconfig。
- 补丁序列 109 项，缺失 0。

## 下一步（顺序，均未执行）
1. 受控构建：macOS runner 上 `kernel build` + `strict prelink` 到 24A446 kernelcache，验证内核/补丁/ABI 自洽。
2. Data seed：`--init-data` 首次生成 iPadOS 27 Data 卷，**锁定 UUID**（不要照抄 sheng/macOS 的 UUID——上一个半成品的 16.4 s 早挂正是 UUID 不对）。
3. G4：UEFI FD + boot/vendor_boot + testkey AVB 重签 + `flash --dry-run`。
4. 设备侧（需用户在场）：9008 check 实读 128 GB GPT 覆盖几何 → 完整备份 → 授权后写入。
5. bring-up：UEFI → DarwinBoot → XNU → UFS/root → launchd 顺序取证；优先在"与已验证基线的差异"里找问题，不重走自建链。

## 红线
- 写设备前：完整备份 + `flash --dry-run` + 用户明确授权，三者缺一不可。
- 唯一数据分区永不写（persist/modemst1/2/fsg/fsc/devinfo/frp/keystore/ssd/secdata/uefivarstore/cdt/ddr/proinfo/lenovolock）。
- 不碰参考仓库；不造空实现/跳过断言；命令超时 ≤300 s。
