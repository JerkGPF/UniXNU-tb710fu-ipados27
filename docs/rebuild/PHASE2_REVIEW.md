# Phase 2.5 自动化验证与独立代码复审报告（Auto-Approval Gate 2）

- **STATUS: AUTO-APPROVED**（第 2 轮全绿通过）
- **审查对象**：`dev` 分支（基于 `main@c1031d5` 净室重建，归档参考 `archive/codex-dirty-cb03cb2` / `cb03cb2`）

## 1. 自动化门禁结果（`gate2_checks.json`）

| 门禁项 | 结果 | 实测摘要 |
|---|---|---|
| `patches/xnu/core/series` 全量应用 | **PASS** | **15 / 15** 在纯净 `UniXNU@0c1bac3` + `xnu@ac9718f`（`arm64e` + `pre-os` + `macos-27.3-26C5035r`）上 0 误差 clean apply |
| `patches/ufs/` 全量应用 | **PASS** | **7 / 7** 在纯净 `UniXNU/ShengUfs@99d8bcd` 上 0 误差 clean apply |
| 静态洁癖扫描 | **PASS** | `patches/xnu/core/` 零探针/旧 GPU 词元；`tools/verify/` 零硬编码本地路径；零 `scratch/` 跟踪文件；`STATUS.md` 26 行（<= 80） |
| `.githooks/pre-commit` 正反实测 | **PASS** | 5 / 5（合法放行；`scratch/`、核心探针、`STATUS.md` > 100 行、`tools/verify/` 硬编码路径均成功拦截） |
| `tools/verify/` 离线断言与回执 | **PASS** | 6 / 6（基线 11 项 sha256 校验通过；`/arm-io/intc` + `0x17000000` 通过；原始高通 DTS、缺 `--base-dir`、错误 `--adt-vendor` 均 fail-fast；`build-receipt.json` 正常生成） |

## 2. 独立对抗代码复审轮次与拦错记录

### 第 1 轮（`REJECT` — 成功拦截 3 项真实构建与符号隐患）
1. `scripts/build-tb710fu-macos27-services.py:215` 仍编译 `package/Tb710fuEthernet.cpp`（该文件用于 `clocksyncd`/WindowServer `en0` 时钟源，误删会导致 CI 编译失败及 WindowServer 挂起）。
2. `package/SourceStorage.cpp:53-60` 仍声明并弱引用 `tb710fu_live_log_checkpoint_text`，在 `-Wl,-force_load` 链接下会向内核引入 `_tb710fu_live_log_*` 符号并触发 `verify_kernel_l1.py` 报错。
3. `package/Macos27Services.cpp` 仍残留已删除 `Tb710fuGpu` 与非 L1 外设的 dead `weak_import` 声明与调用。

### 第 2 轮（`AUTO-APPROVED` — 定点修复 `2ab7580` 复核全绿）
- 恢复 `package/Tb710fuEthernet.cpp`，彻底移除 `SourceStorage.cpp` 与 `Macos27Services.cpp` 中的残留 `live_log` / `gpu` 弱引用；全仓代码零探针与旧 GPU 残留；`main=c1031d5` 与 `cb03cb2` 原封不动；全部提交均带 `Origin-Commit:` 与 `Upstream-Ref:`。

## 3. 阶段诚实声明

本报告仅证明 **L0 离线基线校验、L1 补丁 clean apply 与静态/源码复审** 通过；**原生编译、严格 prelink 与 TB710FU 实机启动/显示/触控/冷重启验收** 需在有界 CI 构建与实机刷写通过后，方可打 `dev-gate1-clean-boot` 标签并解锁 L2/L3（`UniXNU/NativeMetal`）。
