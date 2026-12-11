# 自动化闭环：哪些环节真的不需要人

这份文档只写**已经在本机验证过的事实**，不写设想。每一项都标了验证方式。

## 1. 闭环长什么样

```
                 ┌──────────────────────────────────────────┐
                 │  9008 (05c6:9008)                        │
                 │  edl w <partition>  <- flash-plan.json    │
                 └───────────────┬──────────────────────────┘
                                 │ reset
                                 ▼
                 ┌──────────────────────────────────────────┐
                 │  内核启动                                 │
                 │  DWC3 CDC 枚举为 1209:0001                │
                 │  serial TB710FUCDC001                     │
                 └───────────────┬──────────────────────────┘
                                 │ bulk IN 0x81
                                 ▼
    ┌────────────────────────────────────────────────────────┐
    │  tools/cdc-console.py（libusb）                         │
    │  读日志 -> logs/auto/round-N/console.log                │
    │  提取 panic / stop point -> stop-points.txt             │
    └───────────────┬────────────────────────────────────────┘
                    │ 需要重刷时：bulk OUT 0x01 发 "edl"
                    ▼
            内核 cdc_edl_reset() -> PSCI SYSTEM_RESET2
                    │
                    └────────► 回到 9008，循环继续
```

驱动这个循环的是 `tools/auto-loop.sh`。

## 2. 为什么不能用 /dev/ttyACM

本机实测（2026-12-11 23:20）：

| 检查 | 结果 |
|---|---|
| `/dev/ttyACM*` | **不存在** |
| `cdc_acm` 模块 | 有 `.ko`，**未加载** |
| 用户组 | 只有 `jerk` / `nogroup`，**不在 dialout / plugdev** |
| `/dev/bus/usb` | 设备连接时出现 |
| `adb` | 能用（证明 usbfs 节点对本用户可访问） |

结论：任何基于 tty 的路径（`stty` + `cat` + `socat`）在这台机器上**不可能工作**。而 adb 能用说明 libusb 那条路是通的，所以控制台改走 libusb，绕开内核 tty 层和组权限。

这是 `tools/cdc-console.py` 存在的唯一理由。

## 3. 控制台协议（从源码读出，不是猜的）

`package/Tb710fuUsbCdc/CdcAcmProtocol.c` 的 67 字节配置描述符：

| 接口 | 用途 | 端点 |
|---|---|---|
| 0 | CDC control | `0x82` interrupt IN |
| 1 | CDC data | `0x01` bulk OUT（命令）<br>`0x81` bulk IN（内核日志/shell） |

身份来自 `CdcXnu.c:1592`：`0x1209:0x0001`，serial `TB710FUCDC001`。
`0x1209` 是 pid.codes 的开放测试 VID，所以 `--serial` 用来排除同 VID/PID 的其它设备。

**关键一点**：内核在传输层启动之前就把 console 输出攒在环形缓冲里（`CdcLogRing`），所以**晚连也能拿到从开头的启动日志**。不需要在复位瞬间抢连接。

## 4. 9008 刷写

| 组件 | 状态 |
|---|---|
| firehose loader | `tb710fu-hyperos/firmware/lenovo-zuxos-495/xbl_s_devprg_ns.melf` **在位** |
| `edl` 命令 | edlclient 3.62，从 **pip 缓存**安装（`~/.cache/pip/wheels/.../edlclient-3.62-py3-none-any.whl`）——PyPI 索引里没有这个包，直连 GitHub 下载被限速 |
| 依赖 | `docopt` / `pyserial` / `pyusb` 已装；`colorama` / `lxml` / `pylzma` / `pycryptodome` / `requests` / `passlib` / `paramiko` 安装中 |
| 刷写器 | `tools/edl-flash-ipados.py`（复用 `tb.flash.Writer` 的 GPT/重叠/容量校验 + sha256 读回 + 写前读存） |

刷写命令由 `tools/build-flashable.py` 生成的 `flash-plan.json` 驱动，顺序固定：

```
abl_a  <- 279 ABL（只信任 AOSP testkey）
vbmeta_a <- testkey 重签，rollback 0，不 chain
vendor_boot_a <- iPadOS payload
```

**必须在同一次 9008 会话里写完三个再复位**，否则会留下 ABL 与 vbmeta 不配套的状态。

## 5. 出错后怎么回来

按可靠性从高到低：

| 场景 | 能否自动恢复 | 依据 |
|---|---|---|
| 内核 panic（CDC 已起来） | **能** | `0014` 的 panic 交接让 CDC 在 panic 里继续服务，`edl` 动词仍可用；`cdc_edl_reset()` 走 PSCI `SYSTEM_RESET2(0x80000000,1)` |
| 内核起来了但挂根失败 | **能** | CDC 在 `vfsinit()` 之前启动（`0007`），所以根挂载失败时控制台已经在，可以发 `edl` |
| 内核启动失败、ABL 回退 | **可能** | B 槽是原厂（`vendor_boot_b` 与 495 原厂**逐字节一致**，实测 sha256 `54ccf3ca…`），ABL 的 A/B 回退有机会进 Android → adb 可用 → 但 adb 不能进 9008（无 root），需要 `0014` 或人工 |
| 内核在 CDC 初始化前就死 | **不能** | 没有任何软件通道能进 9008。需要**按住 Vol+ 插 USB** |

最后一行是唯一的硬边界，`auto-loop.sh` 会明确报这个状态而不是假装重试。

## 6. 依赖安装的坑（记录一下，避免重踩）

1. `edlclient` **不在可达的 PyPI 索引里**（`pip install edlclient` 报 "no matching distribution"），但缓存里有 wheel。
2. 直连 `codeload.github.com` 下载 zip 会超时/被截断（下到 176 KB 的坏包）。
3. 镜像站（ghproxy 等）返回的内容也不完整。
4. 可行路径只有：本地 wheel + 逐个补依赖。

## 7. 待验证（设备连上后第一件要做的事）

`cdc-console.py` 和 `edl` 都还没有真机跑过。设备接上后按这个顺序验：

```sh
# 1. 设备在不在
lsusb | grep -E '05c6|1209'

# 2. 在 9008 就试只读，在内核就试控制台
python3 tools/edl-flash-ipados.py --plan tools/flash-plan.example.json --verify-only --compare .local/stock
python3 tools/cdc-console.py --probe

# 3. 控制台通了就读日志
python3 tools/cdc-console.py --log logs/console.log --idle-after 20

# 4. 然后才是整轮循环
tools/auto-loop.sh --plan out/tb710fu-ipados27/flash-plan.json --rounds 1
```

第 2 步的两个命令**都不写任何东西**，可以随便跑。
