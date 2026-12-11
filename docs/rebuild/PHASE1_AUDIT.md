# Phase 1 净室白名单审计报告（UniXNU-tb710fu）

> 归档基线：`archive/codex-tb710fu-dirty` (`cb03cb2`) / Tag `archive/codex-dirty-cb03cb2`  
> 重建起点：`main` (`c1031d5`) -> 新分支 `dev`  
> 统计收敛：XNU 补丁 **56 -> 15**（`[KEEP-CLEAN]` 11 + `[REWRITE-CLEAN]` 4；丢弃 `[DROP-PROBE]` 39 + `[DROP-REDUNDANT]` 2）；零探针、零旧 GPU 栈残留。

---

## 1. 四方权威参考源与上游锚点（只读）

| 优先级 | 参考源 | 锁定版本 / 本地只读路径 | 裁决用途 |
|---|---|---|---|
| 1（最高） | `UniXNU/UniXNU` | `0c1bac3d51a3009dca1708b15a5198f4b43d057a` (`D:\unixnu-tb710fu-clean\.work\UniXNU`) | 非 Apple ARM64 移植基座、GICv3、ADT、GOP、`macos-27.3-26C5035r` 构建契约 |
| 1（最高） | `UniXNU/XnuPrelink` / `DarwinBoot` / `uefi-sheng` / `ShengUfs` | `440589b` / `5243c68` / `66421cb7` / `99d8bcd` | 官方预链接器、加载器、UEFI 与 UFS 基座 |
| 2 | `kerrinz/UniXNU-zorn` & `UniXNU/UniXNU-sheng` | `e1eb447` (`D:\unixnu-tb710fu-clean\.work\UniXNU-zorn`) / `6880068` (`...\.work\UniXNU-sheng`) | SM8650 芯片级参考（bootstrap 池、4K 用户 VA、栈对齐） |
| 3 | `archive/codex-tb710fu-dirty` | `cb03cb2`（Tag `archive/codex-dirty-cb03cb2`） | TB710FU 板级零件库（GOP 布局修正、Goodix/HID 触控、CDC、L0 校验）与 `Origin-Commit` 追溯 |
| 4（可选） | `apple-oss-distributions/xnu` | `ac9718fb1af618d5ce8678d0dc6e8a58f252216f` (`D:\unixnu-tb710fu-clean\.work\xnu-patch-lf-clean`) | 仅核验通用内核不变量（pmap/锁/IOKit 生命周期） |

---

## 2. XNU 补丁全量分类表（56 / 56，100% 覆盖）

> 归档分支 `patches/xnu/` 共 56 个补丁文件（`series` 启用 55 个 + 未引用 `0054-sleh-only.patch` 1 个）。保留与重写总计 **15 个**，迁入 `patches/xnu/core/`。

| # | 归档补丁名 | Origin-Commit | 分类 | 差异归因 | 触及文件 | 审计依据与处理说明 |
|---|---|---|---|---|---|---|
| 1 | `0001-tb710fu-gate-owner-authenticated-open.patch` | `e49125a` | `[KEEP-CLEAN]` | 模块化门控 | `bsd/vfs/vfs_syscalls.c` | 门控 UniXNU `macos-owner-root-authenticated-open.patch`，无存储最小核可链接 |
| 2 | `0002-tb710fu-gate-optional-exit-trace.patch` | `e49125a` | `[KEEP-CLEAN]` | 模块化门控 | `bsd/kern/kern_exit.c` | 2 行 `#if XNU_TB710FU_EXIT_TRACE` 禁用上游 `weak_import native_exit_trace`，无桩代码 |
| 3 | `0003-tb710fu-kernel-stack-alignment.patch` | `fcf2212` | `[KEEP-CLEAN]` | macOS 27 OS 兼容 | `osfmk/kern/stack.c` | 取自 `UniXNU-sheng@6880068`，对齐 4K+prelink `kernel_stack_size` 并导出 `unixnu_kernel_stack_shift` |
| 4 | `0004-tb710fu-ramoops-console.patch` | `df1aadd` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm/arm_init.c`, `osfmk/conf/files` (+4) | ramoops 环形日志与 PSCI 复位探针；panic 安全由 `0049` 重写版接管 |
| 5 | `0005-native-4k-bootstrap-pool-9g.patch` | `f95c349` | `[KEEP-CLEAN]` | SM8650 芯片/内存 | `osfmk/arm/pmap/pmap.h` | 扩展 UniXNU `native-4k-bootstrap-capacity.patch` 16->22 页以覆盖 9GiB（zorn 用 32 页） |
| 6 | `0006-tb710fu-diag-segment-rx.patch` | `69d4857` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm64/arm_vm_init.c` | 早期诊断段 `__KDIAG`/`__KDATRW` 映射探针 |
| 7 | `0007-tb710fu-switch-markers.patch` | `d1247d5` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm64/arm_vm_init.c` | TTBR1 物理切换标记探针 |
| 8 | `0008-tb710fu-ramoops-in-window.patch` | `ea2747d` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/tb710fu_ramoops.c` | ramoops 物理窗口地址调整（依赖 `0004`） |
| 9 | `0009-tb710fu-switch-helper-noinline.patch` | `e83bd00` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm64/arm_vm_init.c` | `0007` 切换标记辅助函数 `noinline` |
| 10 | `0010-tb710fu-cdc-kernel-log-tap.patch` | `fa7b62f` | `[REWRITE-CLEAN]` | TB710FU 板级串口 | `osfmk/console/serial_console.c`, `pexpert/arm/pe_kprintf.c` | 剥离 `0004` ramoops 上下文，加 `XNU_TB710FU_CDC` 门控并吸收 `0014` 中 `disableConsoleOutput` 旁路 |
| 11 | `0011-tb710fu-source-storage-start.patch` | `e2d6234` | `[KEEP-CLEAN]` | TB710FU 存储接入 | `bsd/kern/bsd_init.c` | 对应 `UniXNU-sheng` `source-storage-runtime.patch`，以 `XNU_TB710FU_SOURCE_STORAGE` 强调用启动 UFS |
| 12 | `0012-tb710fu-cdc-start.patch` | `6f4f1dd` | `[KEEP-CLEAN]` | TB710FU 板级串口 | `bsd/kern/bsd_init.c` | `vfsinit()` 前以 `XNU_TB710FU_CDC` 启动 DWC3 CDC；替代互相打架的 `0034`/`0038` |
| 13 | `0013-tb710fu-ramoops-snapshot.patch` | `eb1f2bc` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/tb710fu_ramoops.c`, `osfmk/kern/tb710fu_ramoops.h` | ramoops 快照转储探针 |
| 14 | `0014-tb710fu-native-live-log.patch` | `f7edfa5` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm/arm_init.c`, `osfmk/console/serial_console.c` (+5) | `Tb710fuLiveLog` 屏幕/QR 日志框架（其 `disableConsoleOutput` CDC 旁路已迁入 `0010` 重写版） |
| 15 | `0015-tb710fu-ramoops-volatile-buffer.patch` | `d181905` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/tb710fu_ramoops.c` | ramoops 改用内核 BSS volatile 缓冲 |
| 16 | `0016-tb710fu-startup-callback-return-marker.patch` | `1446070` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/startup.c` | startup 回调返回点探针 |
| 17 | `0017-tb710fu-startup-callback-return-all-marker.patch` | `94be46e` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/startup.c` | startup 全回调返回点探针 |
| 18 | `0018-tb710fu-kalloc-init-substage-markers.patch` | `02eed84` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/kalloc.c` | kalloc 初始化子阶段探针 |
| 19 | `0019-tb710fu-kalloc-full-diagnostic-trace.patch` | `5016bd2` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/kalloc.c` | kalloc 全量诊断 trace |
| 20 | `0020-tb710fu-bootstrap-phase-checkpoints.patch` | `0e3190a` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/startup.c` | bootstrap 阶段 checkpoint |
| 21 | `0021-tb710fu-kalloc-zone-loop-checkpoints.patch` | `8968159` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/kalloc.c` | kalloc zone 循环 checkpoint |
| 22 | `0022-tb710fu-synchronous-live-checkpoints.patch` | `bf0d580` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/kalloc.c`, `osfmk/kern/startup.c` | 同步 live-log checkpoint |
| 23 | `0023-tb710fu-bootstrap-suboperation-checkpoints.patch` | `5b68937` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/startup.c` | bootstrap 子操作 checkpoint |
| 24 | `0024-tb710fu-pace-hot-startup-checkpoints.patch` | `9ac805c` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/kalloc.c`, `osfmk/kern/startup.c` (+1) | 热启动 checkpoint 限速探针 |
| 25 | `0025-tb710fu-lockdown-checkpoints.patch` | `8252efb` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm64/arm_vm_init.c`, `osfmk/arm64/machine_routines.c` (+1) | lockdown 阶段 checkpoint |
| 26 | `0026-tb710fu-prelink-rnx-progress.patch` | `4abefb3` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm64/arm_vm_init.c` | PRELINK_TEXT RNX 进度探针 |
| 27 | `0027-tb710fu-prelink-rnx-edge-checkpoints.patch` | `4cf79a8` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm64/arm_vm_init.c` | PRELINK_TEXT RNX 边界 checkpoint |
| 28 | `0028-tb710fu-prelink-rnx-pte-substeps.patch` | `832ed7e` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm64/arm_vm_init.c` | PRELINK_TEXT PTE 子步探针 |
| 29 | `0029-tb710fu-bound-fixed-kalloc-progress.patch` | `2bd0cc0` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/kalloc.c` | kalloc 进度探针限幅 |
| 30 | `0030-tb710fu-prelink-overlap-no-hint.patch` | `c093ece` | `[KEEP-CLEAN]` | 4K fileset 预链接几何 | `osfmk/arm64/arm_vm_init.c` | 原生 `__TEXT` 嵌于 `__PRELINK_TEXT` 时禁用初始 `ARM64_GRANULE_ALLOW_HINT` 避免 PTE 断言 |
| 31 | `0031-tb710fu-priority-boot-checkpoints.patch` | `7f772a8` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/kern/startup.c`, `osfmk/kern/tb710fu_live_log.h` (+1) | kperf/GIC 优先级启动 checkpoint |
| 32 | `0032-tb710fu-bsd-text-checkpoints.patch` | `da21aa2` | `[DROP-PROBE]` | 探针/诊断 | `bsd/kern/bsd_init.c`, `osfmk/kern/tb710fu_live_log.h` | `TB710FU_BSD_TEXT` 文本 checkpoint |
| 33 | `0033-tb710fu-bsd-init-chain-checkpoints.patch` | `252e9af` | `[DROP-PROBE]` | 探针/诊断 | `bsd/kern/bsd_init.c` | bsd_init 链式 checkpoint |
| 34 | `0034-tb710fu-cdc-start-after-storage.patch` | `ca5c7f8` | `[DROP-REDUNDANT]` | 历史反复/打架 | `bsd/kern/bsd_init.c` | 将 `0012` 后移并混入 `0032` 探针，已被 `0038` 撤回 |
| 35 | `0035-tb710fu-root-userland-checkpoints.patch` | `bb22cff` | `[DROP-PROBE]` | 探针/诊断 | `bsd/kern/bsd_init.c` | root/userland 挂载 checkpoint |
| 36 | `0036-tb710fu-bsd-network-checkpoints.patch` | `9a15a79` | `[DROP-PROBE]` | 探针/诊断 | `bsd/kern/bsd_init.c`, `bsd/net/dlil.c` (+2) | DLIL 网络层 checkpoint |
| 37 | `0037-tb710fu-dlil-scheduler-checkpoints.patch` | `a2d2231` | `[DROP-PROBE]` | 探针/诊断 | `bsd/net/dlil.c`, `bsd/net/dlil_input.c` (+2) | DLIL 调度器 checkpoint |
| 38 | `0038-tb710fu-queue-cdc-before-storage.patch` | `45fc8ba` | `[DROP-REDUNDANT]` | 历史反复/打架 | `bsd/kern/bsd_init.c` | 将 `0034` 移回 `0012` 原位并夹带 `live_log` 探针，与 `0012` 冗余 |
| 39 | `0039-tb710fu-raw-bsd-checkpoints.patch` | `6603a86` | `[DROP-PROBE]` | 探针/诊断 | `bsd/kern/bsd_init.c`, `bsd/net/dlil.c` (+1) | raw BSD checkpoint |
| 40 | `0040-tb710fu-autoconf-internals.patch` | `af3dde4` | `[DROP-PROBE]` | 探针/诊断 | `bsd/kern/bsd_init.c` | autoconf 内部计数与 lane 探针 |
| 41 | `0041-tb710fu-smp-secondary-reset-vector.patch` | `479982c` | `[KEEP-CLEAN]` | SM8650 芯片特性 | `osfmk/arm64/start.s` | 取自 UniXNU `native-smp-secondary.patch`，保留 `MPIDR_EL1` Aff1(`0xFFFF`) 匹配 SM8650 核号 |
| 42 | `0042-tb710fu-macos27-services.patch` | `99f7546` | `[REWRITE-CLEAN]` | macOS 27 OS 服务 | `bsd/kern/bsd_init.c`, `bsd/kern/kern_exec.c` | 挂接 `native_tb710fu_services_start` 与看门狗策略；重写以剥离 `0032`/`0038` 探针上下文 |
| 43 | `0043-tb710fu-pid1-syscall-ring.patch` | `eb5dd55` | `[DROP-PROBE]` | 探针/诊断 | `bsd/dev/arm/systemcalls.c` | PID1 系统调用环形缓冲区探针 |
| 44 | `0044-tb710fu-macos-user-va-pmap.patch` | `1dd55d0` | `[REWRITE-CLEAN]` | macOS 27 4K+47bit VA | `osfmk/arm/pmap/pmap.c`, `osfmk/arm/pmap/pmap_pt_geometry.h` (+3) | 补齐 UniXNU `macos-user-address-space.patch` 4K 下 `T0SZ=17` 缺口；重写以剥离 `0007` 探针上下文 |
| 45 | `0045-tb710fu-pid1-fault-log.patch` | `a8366cf` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm64/machine_routines.c`, `osfmk/arm64/sleh.c` | PID1 fault 日志与不可达 `halt_all_cpus` 钩子（panic CDC 由 `0049` 替代） |
| 46 | `0046-tb710fu-initproc-exit-diag-and-cdc.patch` | `eb5dd55` | `[DROP-PROBE]` | 探针/诊断 | `bsd/kern/kern_exit.c` | initproc 退出诊断与 120s COM5 阻滞 |
| 47 | `0047-tb710fu-lockdown-mode-state-public.patch` | `d159ea3` | `[KEEP-CLEAN]` | macOS 27 OS 兼容 | `bsd/kern/lockdown_mode.c` | 1 行 `SYSCTL_INT(..., CTLFLAG_ANYBODY)` 修复 `launchd` `os_lockdown_mode_enabled()` `ENOENT` |
| 48 | `0048-tb710fu-macos-desiredvnodes.patch` | `eb5b3fa` | `[KEEP-CLEAN]` | macOS 27 资源下限 | `bsd/dev/unix_startup.c` | 覆盖 `CONFIG_VNODES=1024`，`>=2GiB` 提升下限至 `65536` 消除 `vnode: table is full` |
| 49 | `0049-tb710fu-panic-cdc-persist.patch` | `7ccfae7` | `[REWRITE-CLEAN]` | TB710FU 板级 panic 安全 | `osfmk/arm/model_dep.c`, `osfmk/kdp/output_stages/out_shmem.c` (+4) | 从探针批提级：修复无 iBoot panic VRAM 时的 `NULL` 解引用嵌套 abort + CDC panic drain；重写剥离 `0004` ramoops |
| 50 | `0050-tb710fu-watchdogd-critical-exit.patch` | `652f95c` | `[KEEP-CLEAN]` | TB710FU 板级看门狗 | `bsd/kern/kern_exit.c` | 无 AppleARMWatchdogTimer 时仅在 `disable-watchdogd=1` 下抑制 `watchdogd` `SIGTRAP` panic |
| 51 | `0051-tb710fu-windowserver-abort-diag.patch` | `104ca89` | `[DROP-PROBE]` | 探针/诊断 | `bsd/kern/kern_exit.c` | WindowServer abort 诊断抓包 |
| 52 | `0052-tb710fu-shared-region-map-trace.patch` | `e3d5018` | `[DROP-PROBE]` | 探针/诊断 | `bsd/vm/vm_unix.c` | shared_region 映射 trace |
| 53 | `0053-tb710fu-dyld-cache-probe.patch` | `0e7e90b` | `[DROP-PROBE]` | 探针/诊断 | `bsd/dev/arm/systemcalls.c` | dyld cache 头探针 |
| 54 | `0054-sleh-only.patch` | `0cc882b` | `[DROP-PROBE]` | 探针/诊断 | `osfmk/arm64/sleh.c` | 未入 `series` 的临时 SLEH 调试补丁 |
| 55 | `0054-tb710fu-startup-fault-evidence.patch` | `c1e287d` | `[DROP-PROBE]` | 探针/诊断 | `bsd/dev/arm/systemcalls.c`, `osfmk/arm64/sleh.c` | 启动期 fault 证据采集探针 |
| 56 | `0055-tb710fu-windowserver-abort-owner.patch` | `7edd005` | `[DROP-PROBE]` | 探针/诊断 | `bsd/kern/kern_exit.c` | WindowServer abort owner 诊断探针 |

---

## 3. 非 XNU 补丁分类表（16 / 16）

| 归档补丁路径 | Origin-Commit | 分类 | 审计依据与处理说明 |
|---|---|---|---|
| `patches/adreno-metal/0001-tb710fu-open-and-pipelines-on-large-stack.patch` | `6a43196` | `[DROP-LEGACY-GPU]` | 旧 AdrenoMetal 用户态驱动栈 workaround，L1 无 GPU 阶段删除 |
| `patches/adreno-metal/0002-tb710fu-memoryless-attachments-become-private.patch` | `bd630e4` | `[DROP-LEGACY-GPU]` | 旧 AdrenoMetal memoryless attachment 降级，L1 无 GPU 阶段删除 |
| `patches/llvm/llvm-ptrauth-null-values.patch` | `ca4957f` | `[KEEP-CLEAN]` | Linux Clang 支持 macOS 27 `__ptrauth` 第 4 参数 `authenticates-null-values` |
| `patches/pre-os/sheng-platform-power-context.patch` | `e49125a` | `[KEEP-CLEAN]` | 官方 `UniXNU-sm8550-common` 上下文依赖，供 `zzz-boot-progress.patch` 应用 |
| `patches/tb710fu-libpthread/0001-tb710fu-workq-4mib-stack.patch` | `ff5b343` | `[DROP-LEGACY-GPU]` | 专为旧 AdrenoMetal Rust 352KiB 栈帧将 workq 栈扩至 4MiB，L1 不需要 |
| `patches/ufs/0001-sm8650-compatible.patch` | `1831da9` | `[KEEP-CLEAN]` | SM8650 UFS 控制器 `compatible` 匹配 |
| `patches/ufs/0002-transactional-handoff.patch` | `bf0be75` | `[KEEP-CLEAN]` | SM8650 UFS/SMMU 事务式接管 |
| `patches/ufs/0003-minimal-source-runtime.patch` | `958a893` | `[KEEP-CLEAN]` | `TB710FU_UFS_NO_BOOT_OBSERVER` 最小存储运行时 |
| `patches/ufs/0004-bringup-stage-trace.patch` | `ae2a212` | `[DROP-PROBE]` | 无条件 UFS bringup 阶段 `IOLog` 探针 |
| `patches/ufs/0005-synchronous-bringup-checkpoints.patch` | `0c89f66` | `[DROP-PROBE]` | 20 个 `Tb710fuLiveLog` 同步检查点探针 |
| `patches/ufs/0006-quiescent-sleep-replacement.patch` | `a25fd1c` | `[DROP-REDUNDANT]` | 已被 `0007` 替代 |
| `patches/ufs/0007-quiescent-counter-spin.patch` | `64c8dfb` | `[REWRITE-CLEAN]` | 保留 `mach_absolute_time` 自旋，剥离 `ufsCheckpoint`/`0004` 探针 |
| `patches/ufs/0008-runtime-root-partition.patch` | `af038ef` | `[KEEP-CLEAN]` | `tb710fu-root-partition` 运行时根分区选择 |
| `patches/ufs/0009-quiet-command-probes.patch` | `738269c` | `[DROP-PROBE]` | 仅门控已丢弃的 `0004` 命令探针 |
| `patches/ufs/0010-event-driven-root-publication.patch` | `bb22cff` | `[REWRITE-CLEAN]` | 保留 `waitForMatchingService`，剥离 `ufsCheckpoint` 探针 |
| `patches/ufs/0011-root-settle-and-stage.patch` | `b922068` | `[REWRITE-CLEAN]` | 保留 1000ms settle 延迟，精简阶段打印 |

---

## 4. 启动、显示与输入闭环完备性核对（防误删）

1. **`/arm-io/intc` 与 ADT 修正**：由 L0 `manifests/baseline.lock.json` 显式锁定含 GIC 的 `vendor_boot.img.orig-9cf7c32`（`9cf7c321...`）与 `.local/adt/kernel.macho.adt`，并由 `tools/verify/verify_adt.py` 强制校验 `/arm-io/intc`（`compatible` 含 `arm,gic-v3`、`reg`、`redistributor-stride`、`#interrupt-cells`、`interrupt-controller`）及 `/arm-io/ranges` 包含 `0x17_00000000`。
2. **基础启动 / SMP / 内存 / 存储 / Panic 安全**：`0001`（无存储门控）、`0002`（禁用上游 exit trace）、`0003`（4K+prelink 栈对齐）、`0005`（9GiB 4K bootstrap 池）、`0011`（UFS 存储启动）、`0030`（fileset `__PRELINK_TEXT` 重叠无 hint）、`0041`（SM8650 `MPIDR_EL1` Aff1 SMP）、`0044`（4K arm64e 47-bit 用户 VA pmap）、`0047`（`lockdown_mode_state_public`）、`0048`（`desiredvnodes>=65536`）、`0049`（无 iBoot panic VRAM 空指针保护 + CDC panic drain）、`0050`（`watchdogd` 关键退出策略）+ `patches/pre-os/sheng-platform-power-context.patch` + 干净的 `patches/ufs/`（7 个无探针补丁）。
3. **UEFI GOP 显示**：保留 `cb03cb2` 中经过验证的 `board/tb710fu/`（及 `package/` 兼容路径）`GopDisplayLayout.h`（`9f17524` IOSurface plane `+0x10` 修正与 IOVA 溢出检查）、`GopDisplayStart.cpp`、`GopDisplaySupport.cpp`（移除或保持无 `Tb710fuGpu` 硬依赖的静态回退）、`scripts/build-tb710fu-gop-display.py`（`d836285` sRGB gamma）与 `scripts/check-gop-display-layout.py`。
4. **TB710FU 触控 / 输入与串口控制**：保留 `cb03cb2` 中 `Tb710fuInput/`（`9f17524`/`cc6688d` `install_hid_override`、`ptrauth_auth_and_resign`、`ensure_hid_metaclass`、report 闩锁修正）、`Tb710fuUsbCdc/CdcXnu.c`（`cb03cb2` `settle_ms=60000`；移除 `gpu` shell 子命令）、`BootWatchdogPolicy.c`、`Macos27Services.cpp`（与 `0042` 配合）。
5. **旧 GPU 栈与探针彻底剔除**：从 `dev` 删除 `patches/adreno-metal/`、`patches/tb710fu-libpthread/`、`package/Tb710fuGpu/`、`package/Tb710fuLiveLog/`、`package/Tb710fuAudio/`、`package/Tb710fuBluetooth/`、`package/Tb710fuWifi/`、`package/Tb710fuAdsp/`、`package/Tb710fuPower/`、`package/Tb710fuPlatformServices/`、`package/Tb710fuUfsProbe/`、`scripts/prepare-mesa-work.py`、`scripts/build-tb710fu-gpu*.py`、`scripts/check-tb710fu-gpu-host.py`、`scripts/data/tb710fu-gpu-firmware.json` 以及跟踪在 git 中的全部 `scratch/` 历史脚本与日志。

---

## 5. L0 校验工具升格与基线锁定清单

### 5.1 工具升格至 `tools/verify/`（零硬编码绝对路径、零隐式 `out/` 回退）

| 目标路径 | 吸收来源（`archive/codex-tb710fu-dirty`） | 核心重构与防线要求 |
|---|---|---|
| `tools/verify/verify_adt.py` | `tools/check_adt_identity.py` + `scratch/assert-adt-delta.py` + `scratch/compare-adt.sh` | 强制校验 `/arm-io/intc`（绝不放行根级 `/intc`）、`compatible=arm,gic-v3`、`reg`、`redistributor-stride`、`#interrupt-cells`、`interrupt-controller`、`/arm-io/ranges` 含 `0x17_00000000`、`chosen`、`K114cAP`、窗口大小非 `0x80000000` 2GiB 回退；支持可选 `--baseline-adt` 差分与 `--json-out` |
| `tools/verify/verify_baseline.py` | `scratch/package_pl16_data.py` + `scratch/package-pl123.sh` 断言逻辑 | 读取 `manifests/baseline.lock.json`，通过显式 `--base-dir` 或环境变量校验所有锁定输入 sha256 与 `--adt-vendor` 显式解耦（禁止隐式回退 `out/`），校验通过后输出 `build-receipt.json` |
| `tools/verify/verify_kernel_l1.py` | `tools/verify_kernel.py` (`cb03cb2` 严格 prelink 增强版) | 保留严格 prelink 与输入/显示对象校验，移除旧 GPU 与 `LiveLog` 检查项 |

### 5.2 `manifests/baseline.lock.json` 锁定外部只读基线清单（均已核实存在于 `D:\unixnu-tb710fu-clean`）

| 逻辑键名 | 相对参考路径（相对于 `--base-dir`） | 用途与防 pl113–pl122 理由 |
|---|---|---|
| `adt_vendor_boot` | `out/live-checkpoints-44883138301-cdc-async-signed/vendor_boot.img.orig-9cf7c32` | 含 `/arm-io/intc` 的唯一合法 `--adt-vendor` ADT/vroot 源（防止回退到无 GIC 的 `a07f2549`） |
| `avb_base_vendor_boot` | `out/live-checkpoints-44883138301-cdc-async-signed/vendor_boot.img` | AVB 签名基准 `vendor_boot`（与 `adt_vendor_boot` 显式解耦） |
| `avb_base_vbmeta` | `out/live-checkpoints-44883138301-cdc-async-signed/vbmeta.img` | AVB 签名基准 `vbmeta` |
| `avb_base_boot` | `out/live-checkpoints-44883138301-cdc-async-signed/boot.img` | AVB 签名基准 `boot` |
| `uefi_5g_fd` | `out/uefi-5g-45995333298/SILICIUM_UEFI.fd` | 5 GiB UEFI/DarwinBoot 固件镜像 |
| `uefi_5g_boot` | `out/uefi-5g-45995333298/boot.img` | 5 GiB UEFI 打包 `boot.img` |
| `live_fdt` | `.local/live-fdt/live-fdt.dtb` | TB710FU 实机 FDT 基线 |
| `adt_blob` | `.local/adt/kernel.macho.adt` | 含 `/arm-io/intc` 的已验证 ADT 二进制基线 |
| `data_seed_dbr` | `out/artifacts/tb710fu-data-seed-45265714238/tb710fu-data-seed-45265714238/data.dbr` | `data.dbr` 种子基线 |
| `trustcache` | `out/macos-27.3-26C5035r.trustcache` | macOS 27.3-26C5035r TrustCache 基线 |
| `boot_shims` | `.local/boot-shims-45649974291/boot-shims.bin` | `boot-shims.bin` 基线 |
| `reference_kernel` | `out/pl-prelink-46180577254/kernel/kernel.macho` | 历史对照预链接内核（仅只读参考对照） |

---

## 6. Phase 1.5 独立对抗审查结论（Auto-Approval Gate 1）

- **STATUS: AUTO-APPROVED**（第 1 轮即全部 6 项通过）
- 核验摘要：
  1. **全量覆盖 PASS**：56/56 XNU 补丁与 16/16 非 XNU 补丁 100% 覆盖，`Origin-Commit` 精确匹配，无遗漏无模糊合并。
  2. **收敛度达标 PASS**：XNU 保留+重写总计 **15 个 <= 15**（11 `[KEEP-CLEAN]` + 4 `[REWRITE-CLEAN]`）。
  3. **零污染 PASS**：15 个白名单补丁零探针/checkpoint/旧 GPU 残留；3 个旧 GPU 补丁全标 `[DROP-LEGACY-GPU]`。
  4. **启动闭环完备 PASS**：完整覆盖 `/arm-io/intc` 与 ADT、SMP/4K 47-bit pmap/存储/Panic 安全、UEFI GOP 显示、TB710FU 触控/输入与 CDC。
  5. **源码证据真实 PASS**：`UniXNU@0c1bac3`、`UniXNU-zorn@e1eb447`、`UniXNU-sheng@6880068`、`xnu@ac9718f`、8 个抽查 `Origin-Commit` 与 12 个基线文件全部实测存在。
  6. **L0 防线闭环 PASS**：关闭根级 `/intc` 漏洞、强制校验 `/arm-io/intc` 全属性与 `0x17_00000000` ranges、显式解耦 `adt_vendor_boot` 与 `avb_base_vendor_boot`、零硬编码绝对路径与零隐式 `out/` 回退。

