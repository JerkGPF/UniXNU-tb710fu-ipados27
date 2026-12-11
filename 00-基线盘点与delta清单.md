# TB710FU → iPadOS 27 干净工程 · 基线盘点与 delta 清单

> 本工程为**从零重建的干净基线**，来源 `UniXNU-tb710fu@main fa3f7b0`（同机已真机跑通 macOS 27.3 完整桌面）的 `git archive` 导出，**不含**旧半成品 `UniXNU-tb710fu-iPadOS` 的 32 项未提交诊断改动。
> 目标：免解锁刷入 iPadOS 27（24A446 / arm64e / 4 KiB）。
> 状态：**静态骨架阶段**。未构建、未签名、未刷机、未碰设备。所有"待验证"项不得当作已完成。

## 0. 为什么从零重建（根因）

`reports/2026-12-07-内核阶段偏航复核与基线回归.md`（在旧仓）已定性：上一轮不是方向错，是**偏航**——把同机已验证的 macOS 基线换成自建链（NativeUfs 窗口 + BootLog + 自建 Data 链、3 GiB 窗口、短启动参数），再用 v29–v46 共 18 版逐点试错，最终卡在 launchd 的 `__AUTH` PAC 指针 SIGSEGV。

正确做法：把 iPadOS 27 当成**已验证基线上的一个 delta**，而不是一条新链。本工程据此建立。

## 1. 权威依据顺序

1. `UniXNU` core（本构建机 `HEAD 7b12379`，已含 f383c9f 的 lazy-COW / 4KiB PAGE_SHIFT guard / window-outside-memory 修复）
2. `UniXNU-tb710fu@main fa3f7b0`（同型号同平台、真机验证 macOS 完整桌面；**硬件层最终参考**）
3. `UniXNU-sheng@board.toml`（官方维护 iPadOS 27 设备、SM8550；**iPadOS 27 OS 侧配置模板**）
4. `UniXNU/profiles/os/ipados-27.0.1-24A446/profile.toml`（OS profile 权威值）
5. `tb710fu-hyperos`（仅借鉴 BL 免解锁机制：testkey 信任 + EDL 9008 + 回滚索引不抬高）

## 2. 关键事实（带证据）

### 2.1 免解锁前提（来自 tb710fu-hyperos + 旧仓 G4 实读）
- ABL 信任 AOSP testkey：vbmeta/boot 用 testkey_rsa4096、vbmeta_system 用 testkey_rsa2048 可通过，锁 BL 下 `verifiedbootstate=green`。证据 `xiaoxinPadProGT/01-免解锁刷机原理与方案.md:14-19`。
- 陷阱：联想原厂 495 的 abl 用联想密钥校验，必须先换 CN 279 的 abl（只认 testkey）。证据同上 `:55-59`。
- 回滚索引样本：boot(location 3)=1736035200、vbmeta_system=1783209600；**一律以 check 实读覆盖且不得抬高**。证据同上 `:36-44`。
- 唯一数据分区永不写：persist/modemst1/2/fsg/fsc/devinfo/frp/keystore/ssd/secdata/uefivarstore/cdt/ddr/proinfo/lenovolock。证据 `repo/tb710fu-hyperos/AGENT.md` 第二节。

### 2.2 已验证硬件基线（UniXNU-tb710fu main）
- 结果：macOS 27.3 完整桌面，COM5 @19.5s。证据 `repo/UniXNU-tb710fu/STATUS.md`、`docs/LAUNCHD_STALL_ROOTCAUSE.md`。
- 内存窗口：5 GiB `0x140000000` + excluded/outside ranges。证据 `board.toml:202-207`（本工程导出副本）。
- **注意**：12-07 报告称基线窗口 5 GiB、旧 iPadOS 工程曾错误改成 3 GiB。本工程恢复 5 GiB。

### 2.3 切换 os_profile 的自动/手动边界（来自 core `scripts/unixnu/`）
自动随 os_profile 切换：`os:`/`arch:` 前缀的 config fragment 与补丁 series 目录、`[os]` 全字段、`[kernel.prelink]` roots/regression_policy/early_security_init/`/kernelcache_sha256`、`[adt]`、`[userdata]` windows、`[root]` 的 UUID/SHA、`[payload.adt] root_match_volume_uuid`、`[ipsw]`。（证据 `profiles.py:49-59,76-91`；`kernel.py:45-75,336-390`）

必须手动改 board.toml：
- `config_fragments` 的**文件名字面量**：`os:configs/macos.config` → `os:configs/ipados.config`（`cli.py:131-132` 会检查文件是否存在）
- `[package.defconfig]` 加 `"ipados-27.0.1-24A446" = "tb710fu_ipados27_defconfig"`
- `kernel_args`：移除 macOS 专属项，加入 iPadOS 必需项
- `[adt.product]` 的 Mac17,11 专属 gamut/notch override 需按 iPadOS 语义重审
- `[payload.adt] chip_id`：iPadOS27 身份 = `0x8142`（不是 macOS 的 `0x6050`）
- `--os 27` 单次覆盖存在（`profiles.py:19-35,42-43`），但永久切换要改 `[board] os_profile`

## 3. Delta 清单（macOS 基线 → iPadOS 27）

| # | 项 | macOS 基线值 | iPadOS 27 目标值 | 状态 |
|---|---|---|---|---|
| 1 | os_profile | macos-27.3-26C5035r | ipados-27.0.1-24A446 | 已改 |
| 2 | defconfig | tb710fu_macos_defconfig | tb710fu_ipados27_defconfig | 已建 |
| 3 | config_fragments | os:configs/macos.config | os:configs/ipados.config | 已改 |
| 4 | patch series(os:) | macOS 60+ 补丁 | 4 个通用补丁（boot-progress+darwin26×3） | 自动（profile） |
| 5 | kernel_args | 全套 macOS 桌面参数 | 保留硬件层、去 macOS 专属、加 appsync | 已改（待验证） |
| 6 | payload.adt chip_id | 0x6050 (T6050) | 0x8142 (iPad17,3/J820) | 已改 |
| 7 | kernelcache_sha256 | macOS 26C5035r | 24A446 值 38e6d9fa… | 自动（profile） |
| 8 | root UUID/SHA | macOS Data UUID | 24A446 OS/SystemOS UUID | 自动（profile） |
| 9 | regression_policy | macOS | scripts/policies/ipados-27.0.1-24A446/ | 自动（profile） |
| 10 | userdata 几何 | 5105064..61390842 (256G 样本) | **真机 8G+128G，须实测** | 保守窗口（待实测） |
| 11 | size_mib | 86 | iPadOS kernel ~91.8MiB，需 ≥112 | 已改（待验证） |
| 12 | payload.runtime | macOS 无独立 runtime 段 | ios27/24A446/appsync/wallpapers | 已建段（待验证） |

## 4. 待用户/设备解决的阻塞（不得跳过）

1. **macOS Data UUID vs iPadOS root UUID**：sheng `sheng_ipados27_defconfig` 里 `OWNER_DATA_VOLUME_UUID=2A5E9027…` 是 sheng 的 Data seed，与 24A446 profile 的 OS UUID 不同。TB710FU 的 iPadOS 27 Data seed 必须由 `--init-data` 首次生成后锁定 UUID，不能照抄 sheng 或 macOS。**这是上一个半成品 v34-v36 早挂（16.4s）的根因**（CI 内核缺正确 Data seed UUID）。
2. **iPadOS 27 runtime 用户态工具**：wifi/bt/audio/hal 的脚本在 sheng 仓（`build-sheng-audio-hal.py` 等），不在 tb710fu 基线；首次 bring-up 可只做 kernel/root/launchd，用户态后置。
3. **UFS 128G 几何**：参考值来自 256G 样本，真机 8+128 必须以 9008 check 实读覆盖，用固定起点 5,105,064 + 保守窗口（64 GiB），且 `data_gib×2^30 + 镜像 + 1GiB ≤ 实际 userdata`。
4. **launchd SIGSEGV（__AUTH 指针）**：core 7b12379 已含 lazy-COW 修复，是否足够需真机验证；不够再按 `LAUNCHD_STALL_ROOTCAUSE.md` 深入。
5. **PAC EL1 五组 key 可写 / PACIA/AUTIA 不 trap**：无法只读验证，留 G5 bring-up。

## 4.5 静态验证结果（2026-12-11，构建机 x86_64）

- `unixnu status --json -D <本工程>`：**PASS**。`profiles.os=ipados-27.0.1-24A446`、arch.page_size=4096、kernelcache_sha256=38e6d9fa…（24A446）、regression_policy=scripts/policies/ipados-27.0.1-24A446/、early_security_init=24A446 AMFI 地址，均由 profile 自动切换生效；输出路径 `out/tb710fu/ipados-27.0.1-24A446/tb710fu_ipados27`。
- `unixnu defconfig -D <本工程>`：**PASS**，枚举到新 defconfig `tb710fu_ipados27_defconfig`。
- 补丁序列文件存在性：**109 项，缺失 0**（arch/device-pre-os/os/device-core/device-gpu-abi 五层全部解析成功）。
- 说明：`.config` 最终内容由 `tree`/`build` 阶段生成，本轮未做（设备无关但依赖 XNU feed 拉取）；`OWNER_DATA_VOLUME_UUID` 刻意留空，待 `--init-data` 锁定。

### 一处必须诚实记录的矛盾（owned_memory_size）
- 当前已验证 main `fa3f7b0` 的 `board.toml:204` = `0x180000000`（6 GiB）；12-07 偏航报告引用更早的 `1ec0f48` = `0x140000000`（5 GiB），`docs/MEMORY_MAP_8GB.md` 也记 5 GiB 为已证窗口。
- 本工程**沿用 main 当前值 0x180000000**，未擅自降级到 5 GiB（那是旧提交的值），也绝不用失败的 3 GiB。5 vs 6 GiB 的最终裁定留到 G5 bring-up 用 DarwinBoot 日志确认。
- 这是"不凭记忆改数值、以当前已验证基线为准"的体现；两种值的证据都保留在此。

## 5. 红线（任何阶段不可违反）
- 写设备前必须：完整备份 + `flash --dry-run` 通过 + 用户对该次写入计划明确授权，三者缺一。
- 唯一数据分区永不写/擦。
- 不用 fastboot（`adb reboot bootloader` 会进 900E）；进 9008 由用户按键。
- 命令超时 ≤300s；长任务拆段或后台。
- 不修改任何参考仓库；所有产物只写本工程目录。
- 不造 weak 存根 / 空实现 / 跳过断言来让构建通过。
