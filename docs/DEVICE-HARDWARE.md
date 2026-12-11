# TB710FU 硬件事实（adb 只读实测）

采集时间：2026-12-11 22:40–23:10
采集方式：`adb shell`，全程只读；未写任何分区、未改任何属性。
原始全量属性：`TB710FU/work/device/getprop-20261211.txt`（1053 条）

这台机器是 **联想小新平板 Pro GT**，高通 **SM8650（骁龙 8 Gen3，代号 pineapple）**。

## 1. 身份

| 项 | 值 | 来源 |
|---|---|---|
| 型号 | `TB710FU`（`TB710FU_PRC`） | `ro.product.model` / `ro.product.device` |
| adb 序列号 | `HA29TPET` | `ro.boot.serialno` |
| **SoC serial** | `644894396` = **`0x26704ebc`** | `/sys/devices/soc0/serial_number` |
| SoC | **`SM8650`** | `ro.boot.cpuinfo` |
| 平台代号 | `pineapple` | `ro.boot.product.vendor.sku` |
| 内存+存储 | **`8+128`** | `ro.boot.hwboardid=SM8650_8+128_60`、`ro.boot.storage` |
| 硬件 SKU | `CMIT_ID-LSSIV-2024`、hwcode `60` | `ro.boot.hardware.sku` / `ro.boot.hwcode` |
| 生产阶段 | `PVT` | `ro.boot.factorystage` |
| **页大小** | **4096** | `ro.boot.hardware.cpu.pagesize` |
| **secureboot** | **`1`（开启）** | `ro.boot.secureboot` |

> **`0x26704ebc` 的交叉验证**：9008 备份的 `chip_serial = 0x44826704ebc`，其低 32 位正是 `0x26704ebc`（高位 `0x448`）。两个独立来源一致。
> 这个值就是 `UNIXNU_UNIQUE_CHIP_ID` / ADT 的 `/chosen/unique-chip-id`（u64）。
> 注意：基线 `docs/ADT_STATUS.md` 记的 `0x30c18713`（= 817989395）**属于另一台设备**，不可沿用。

## 2. 启动与锁定状态

| 项 | 值 | 含义 |
|---|---|---|
| `ro.boot.slot_suffix` | `_a` | 当前运行 A 槽 |
| `ro.boot.verifiedbootstate` | `green` | AVB 验证通过 |
| `ro.boot.vbmeta.device_state` | `locked` | **bootloader 未解锁** |
| `ro.boot.flash.locked` | `1` | 同上 |
| `ro.boot.veritymode` | `enforcing` | dm-verity 强制 |
| `ro.boot.avb_version` | `1.2` | AVB 版本 |
| `ro.boot.dtb_idx` / `dtbo_idx` | `5` / `18` | 设备树 / overlay 索引 |
| 系统 | `TB710FU_CN_OPEN_USER_Q00019.0_A16_ZUXOS_1.5.04.495_ST_260728` | Android 16，495 原厂 |
| 内核 | `6.1.157-android14-11-g82d681c9b06b` | 原厂 |
| `MemTotal` | `7,762,528 kB` ≈ **7.40 GiB** | 8 GB 标称 |

**锁定不等于不能刷**：这台机器的 ABL 信任 AOSP testkey（见 `docs/boot-chain.md`），前提是把官方 495 的 ABL 换成只认 testkey 的那份（CN ZUI 17.0.04.279，已实测）。

## 3. CPU

| 项 | 值 |
|---|---|
| 在线核数 | **6**（`0-5`） |
| implementer | `0x41`（ARM） |
| 频率上限 | cpu0 `2,265,600` / cpu1-4 `2,956,800` / cpu5 `3,302,400` kHz |

即 1×3.30 GHz + 4×2.96 GHz + 1×2.27 GHz（1+4+1）。

## 4. 显示

| 项 | 值 |
|---|---|
| 物理分辨率 | **2000 × 3200** |
| 密度 | **400 dpi** |
| 对角尺寸推算 | √(2000²+3200²)/400 ≈ **9.43 英寸**（面板对角线） |

## 5. 存储

| 项 | 值 |
|---|---|
| boot device | `soc/1d84000.ufshc`（控制器基址 **0x1d84000**） |
| `ro.boot.boot_devices` | `soc/1d84000.ufshc` |

分区节点（`/dev/block/by-name/`，全部只读枚举）：

| 分区 | 节点 | 分区 | 节点 |
|---|---|---|---|
| `boot_a` | `sde11` | `boot_b` | `sde41` |
| `vendor_boot_a` | `sde22` | `vendor_boot_b` | `sde52` |
| `vbmeta_a` | `sde14` | `vbmeta_b` | `sde44` |
| `init_boot_a` | `sde27` | `init_boot_b` | `sde56` |
| `userdata` | `sdb14` | `metadata` | `sdb11` |
| `super` | `sdb8` | `vbmeta_system_a/b` | `sdb9` / `sdb10` |

`sde` = LUN4，与 `rawprogram4.xml` 的 `physical_partition_number=4` 一致。

## 6. USB

| 项 | 值 |
|---|---|
| 控制器 | **`a600000.dwc3`**（基址 **0xa600000**） |
| UDC 名 | `a600000.dwc3` |

这就是 CDC 控制台的载体：boot-arg 里 `tb710fu-cdc=1` 对应的驱动应绑定这个控制器。

## 7. 内存布局线索

`/proc/device-tree/memory/reg` 不可读（SELinux），但 `reserved-memory` 节点名把地址暴露了：

```
0x80000000  0x80e00000  0x81a00000  0x81c60000  0x81c80000  0x81cf4000
0x81d00000  0x81f00000  0x82600000  0x82700000  0x82800000  0x84800000
0x86b00000  0x8b400000  0x8bc00000  0x9b000000  0x9b080000  0x9b090000
0x9b09a000  0x9b0a0000  0x9b280000  0x9b2e0000  0x9b300000  0x9bb00000
0x9c300000  0x9ca00000  0x9de00000  0x9de80000  0x9df00000  0xd8000000
0xf3800000  0xf7c00000  0xff800000
```

**读法**：DRAM 基址 `0x80000000`；前 4 GiB（到 `0xFFFFFFFF`）被大量固件/协处理器保留区切碎；**4 GiB 以上没有 reserved 节点**，是连续干净的。

这正好解释了 `owned_memory_size = 0x180000000`（6 GiB）为何可行：窗口从 `0x80000000` 起跨越被切碎的低段，靠 `owned_memory_excluded_ranges`（64 槽，由 DarwinBoot 填写）把这些区间排除掉。所以 6 GiB 不是拍脑袋，机制本身支持跨 bank。

留待 bring-up 验证的只是：DarwinBoot 实际填出的 excluded 数是否 ≤ 64 槽。

## 8. 总线上的设备（i2c）

`/sys/bus/i2c/devices/` 可见：`1-0034`、`1-0035`、`1-0036`、`1-0037`、`2-0041`、`3-0028`、`4-002e`、`5-000e`、`6-002e`、`6-003e`、`6-0064`、`8-003b`

（触摸、音频 codec、PMIC 等多挂在这些地址上；具体角色需读设备树节点，`memory/reg` 之外的大部分节点可读。）

## 9. adb 读不到的东西

| 项 | 原因 |
|---|---|
| 分区原始内容 | 无 root；`/proc/partitions`、`/sys/class/block/*/size` 均 Permission denied |
| `/proc/cmdline` | Android 16 限制 |
| `memory/reg`、`chosen/bootargs` | SELinux 拒读 |
| 面板时序 / 触摸控制器寄存器 | 需要内核态，userspace 拿不到 |

**结论**：设备侧能拿到的"配置级事实"已经拿全了；剩下的都是必须跑起来才能知道的（面板时序、实际可用内存窗口、触摸 IC 型号等）。
