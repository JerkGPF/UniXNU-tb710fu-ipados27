# TB710FU · iPadOS 27 (24A446) 移植工程入口

目标：给联想小新 Pad Pro GT（TB710FU / SM8650Q-AB 六核 / 8 GB RAM + 128 GB UFS）**免解锁刷入 iPadOS 27**。

> **出处与版权**：本工程硬件层源自 `github.com/limingerf/UniXNU-tb710fu`（作者 limingerf），该仓在导出时**无 LICENSE 文件**；UniXNU core 为 BSD-2-Clause-Patent。本工程为非商业个人研究，完整逐项出处见 **[ATTRIBUTION.md](ATTRIBUTION.md)**，许可证见 [LICENSE](LICENSE)。若你是权利人并要求移除，请开 issue，我会立即处理。

> 原 `README.md` / `STATUS.md` 是上游 macOS 27.3 基线的完整硬件验证记录，**保留不动**——它们是本工程硬件层的证据来源。

## 工程来源（为什么是干净的）
- 基线：`UniXNU-tb710fu@main fa3f7b0` 的 `git archive` 导出——同型号同平台、真机跑通 macOS 27.3 完整桌面的**已验证硬件层**。
- **不含**旧半成品 `UniXNU-tb710fu-iPadOS` 的 32 项未提交诊断改动（自建 NativeUfs/BootLog/Data 链、3 GiB 窗口、initproc-hold、dyld thunk 等偏航产物）。
- 只叠加 iPadOS 27 delta：os_profile、defconfig、config fragment、kernel_args、payload.adt 身份。

## 当前状态（2026-12-11 晚）
**构建链已打通到 prelink**：内核编译 + 最终链接成功，RELEASE/LTO 参考内核成功，prelink 已进入符号配对（`emit_images`）。
最后一个已知错误 `Missing prelink dependency: com.apple.driver.AppleCredentialManager` 已修配置、**尚未复验**（按指示暂停构建）。
**设备侧零写入**，G0 备份未动。

> **必读**：`10-完整复盘-2026-12-11.md` —— 完整 review：技术硬结论（macOS ABI 不兼容）、现状、失败-根因-修复全表、风险登记、**A 槽决定**、自动化闭环与下一步。

- `00-基线盘点与delta清单.md`：最初的 delta 清单与证据（部分已被后续结论更新，以复盘文档为准）。
- `board.toml`：iPadOS 27 配置（含 prelink roots 与 A 槽相关说明）。
- `configs/tb710fu_ipados27_defconfig`：sheng iOS storage 根链。
- `scripts/`（设备覆盖）：`build-sheng-source-storage.py` / `build-fileset-release-reference.py`。
- `tools/`：`auto-loop.sh`（9008↔CDC 闭环）、`serial-capture.sh`、`edl-flash-ipados.py`（按 plan 刷写、读回校验）。

## 下一步（单变量；任一步失败即停）
1. 复验 prelink 能产出 `kernel.macho`，并取回内核真实体积。
2. 打包：`tools/pack-payload-lzma.py`（已实现并自测）把内核压成 LZMA_ALONE 并重建 86 MiB FAT；固件需按 `ci_firmware.py build --lzma` 重出，DarwinBoot 才认。
3. Data seed 两段式：`--init-data` → 回填 UUID → 重编 → 带 `--data-ramdisk` 终版 prelink。
4. `vendor_boot --stock .local/stock/vendor_boot_a.bin` + testkey AVB 签名，产物填入 `tools/flash-plan.example.json` 同格式的计划。
5. `edl-flash-ipados.py --plan … --dry-run` 全绿 →（可选）`--verify-only --compare .local/stock` 只读核对 A 槽 → 首次真机只写 `vendor_boot_a` + `vbmeta_a`。
4. 设备侧（需用户在场）：9008 check 实读 128 GB GPT 覆盖几何 → 完整备份 → 授权后写入。
5. bring-up：UEFI → DarwinBoot → XNU → UFS/root → launchd 顺序取证；优先在"与已验证基线的差异"里找问题，不重走自建链。

## 红线
- 写设备前：完整备份 + `flash --dry-run` + 用户明确授权，三者缺一不可。
- 唯一数据分区永不写（persist/modemst1/2/fsg/fsc/devinfo/frp/keystore/ssd/secdata/uefivarstore/cdt/ddr/proinfo/lenovolock）。
- 不碰参考仓库；不造空实现/跳过断言；命令超时 ≤300 s。
