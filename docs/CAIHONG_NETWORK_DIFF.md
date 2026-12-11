# CAIHONG ↔ TB710FU 蓝牙/网络实现对照

只读对照，**本轮未改任何驱动代码、未派 CI、未刷机**。

参照仓库：`breezeczz/UniXNU-caihong`（`board.toml`: `soc = "SM8650"`，与 TB710FU 同芯片；
`soc_source = "sm8550"` 只是 DTS 描述文件来源，不代表芯片不同 —— 我上一轮把这点搞错了，已纠正）。

本机对照基线：`dev` @ `d5fc069`。

---

## 0. 先纠正我自己上一轮的一个错误

我上一轮说「RX 侧从来没有 `S_CMD` 启动」。**这是错的。**

`package/Tb710fuBluetooth/Tb710fuBluetoothGeni.c:202` `tb_bt_geni_start_rx()`：

```c
wr(geni, TB_GENI_S_CMD0, TB_UART_START_READ << TB_M_OPCODE_SHIFT);
if (wait_mask(geni, TB_GENI_STATUS, TB_S_GENI_CMD_ACTIVE, TB_S_GENI_CMD_ACTIVE, ...))
```

RX 命令是活的 —— 日志里 `geni_status=0x00041000` 的 BIT12 就是 `S_GENI_CMD_ACTIVE`，
正好证明它在等数据。我当时只看了 `Power.c`/`Board.h` 就下结论，没查 `Geni.c`。

---

## 1. 寄存器与地址：**两边完全一致，这部分不需要改**

| 项 | caihong (`PadBluetooth.cpp`) | 我们 | 结论 |
|---|---|---|---|
| SE 基址 | `map(0x898000, 0x4000)` (L323) | `0x898000` (SE6/uart14) | ✅ 同 |
| GCC 基址 | `map(0x100000, 0x80000)` (L322) | `0x100000` | ✅ 同 |
| TLMM 基址 | `map(0xf100000, 0x20000)` (L324) | `0xf100000` | ✅ 同 |
| RCG 偏移 | `constexpr rcg = 0x1e760` (L69) | `TB_BT_GCC_RCG_OFF 0x1e760` | ✅ 同 |
| branch 寄存器 | `gcc + 0x52010/4` (L328) | `0x52010` | ✅ 同 |
| GENI 偏移 | `0x64`(IF_DISABLE), `0xe18`(GSI), `0xe24/0xe28`(HW_PARAM), `0x240`(IO_MACRO) | 同值 | ✅ 同 |
| TLMM 步长 | `pin*4096` / `+4` | `pin*0x1000` / `+4` | ✅ 同 |

**`G_*` 宏来自外部子模块 `qbt.h`，我没拉到原文**（不在仓库树里，`patches/bluetooth/qbt_tty.patch`
只有 patch 不带动量定义）。上表是以「同一颗芯片的 GENI 布局 + 我们的权威头文件」交叉推断的，
**不是从 `qbt.h` 原文读到的** —— 这一条按「推测」处理。

---

## 2. SE/GENI 初始化序列逐行对照

### 2.1 caihong `prepare()` 的操作顺序

| # | 行 | caihong 动作 |
|---|---|---|
| 1 | L327-328 | 投票 `0x40f` 到 `gcc+0x52010` |
| 2 | L331-337 | **轮询 5 个 halt 寄存器**，最多 50×10µs，超时 `-ETIMEDOUT` |
| 3 | L338-339 | 读 FW_REV / IF_DISABLE / STATUS，校验 proto==2、IF_DISABLE bit0==0、STATUS & 0x1001==0 |
| 4 | L340-342 | 读 FIFO 深度，`<4` 则 `-ENXIO` |
| 5 | L343 | `setBaud(115200)` |
| 6 | L345-348 | 记录 4 个 UART pin 旧值，检查 mux ≤1 |
| 7 | L349-350 | 记录 pin17 旧值，检查未被占用 |
| 8 | L351 | **写 pin17：先 `+4`(CTL)=0，再 `+0`(IO)=`0x3c0`** |
| 9 | **L352** | **`IOSleep(100)`** ← 关键 |
| 10 | L353 | `G_IRQ_EN=0`、`0xe18=0`、`G_DMA_MODE=0` |
| 11 | L354 | `CGC\|=0x7f`、`G_OUTPUT=0x7f`、`FORCE_DEFAULT=1` |
| 12 | L355-359 | loopback/TX_CFG/RX_CFG/word/parity/stale/pack0/pack1/byte_gran |
| 13 | L360 | `G_RX_WM=1`、`G_RX_RFR_WM=rxDepth-2` |
| 14 | **L361** | **写 pin17 `+4`=2，然后 `IOSleep(60)`** ← 关键 |
| 15 | L362-363 | 4 个 UART pin 写入 `{4,5,7,4}` |
| 16 | L365-370 | 置 `flowEnabled/rxPaused/clientRts`，`writeRfrLocked()` |
| 17 | L371 | attach 中断 |
| 18 | L372-373 | `M_CLEAR/S_CLEAR`=全 1；`M_IRQ_EN`、`S_IRQ_EN` |
| 19 | L374 | **`G_S_CMD = (1<<27)\|(1<<7)`** ← 同时置 opcode 和 bit7 |
| 20 | L375 | `G_IRQ_EN=12`，unmask 中断 |

### 2.2 我们的顺序（`tb_bt_power_on` + `tb_bt_geni_config`）

| # | 位置 | 我们的动作 |
|---|---|---|
| 1 | Power.c:70 | rails ON（7 轨 PMIC） |
| 2 | Power.c:72 | `tb_bt_power_configure_pins()`：WLAN_EN/BT_EN/SW_CTRL + 4 UART pin **一次性全写** |
| 3 | Power.c:82-83 | BT_EN=0，**50ms** |
| 4 | Power.c:84-85 | BT_EN=1，**50ms** |
| 5 | Power.c:87 | 采样 SW_CTRL |
| 6 | Geni.c | 读 FW_REV/HW_PARAM（相当于 caihong 第 3-4 步） |
| 7 | Geni.c | `SE_IRQ_EN &= ~0xf`（轮询模式） |
| 8 | Geni.c | cancel_m / cancel_s |
| 9 | Geni.c | DMA_MODE_EN 清位、GSI_EVENT_EN=0 |
| 10 | Geni.c | setBaud(115200) → RCG 编程 |
| 11 | Geni.c | `start_rx()`：`S_CMD0 = START_READ << 27` |

---

## 3. 差异表（按「最可能解释 `rxfifo=0`」排序）

### D1 —— **pin17(CTL) 置 2 之后没有延时** 【caihong 有依据】

- **caihong L361**：`write(pins,17*4096+4,2); IOSleep(60);` —— 把 pad 从「输出驱动」切到
  「输出使能」后**等了 60ms**，之后才写 UART pin、才发 S_CMD。
- **我们**：`configure_pins()` 里 BT_EN 的 CTL 是**紧随 IO 之后立即写**，中间无延时；
  之后只有 BT_EN 的 50/50ms 脉冲。
- **判读**：caihong 的 60ms 是**在 BT_EN 已经稳定之后**、配置 UART pin 之前。
  我们把这 60ms 放在了 BT_EN 脉冲里（50+50），语义不同 —— 我们的延时在**拉高之前**，
  它在**拉高之后**。
- **优先级：高。** 模块上电后需要时间让内部 ROM 就绪，我们把时间花在了错误的时刻。
- **依据强度**：caihong 实机跑通（配对成功、跨重启保持 bond），且这是它 `prepare()` 里
  唯一两处 `IOSleep` 之一。

### D2 —— **L352 `IOSleep(100)` 我们完全没有** 【caihong 有依据】

- **caihong L351-352**：写 pin17（power 线）之后**固定等 100ms**，然后才碰任何 GENI 寄存器。
- **我们**：`set_power(true)`（rails）之后立刻 `configure_pins()`，再 50/50ms 脉冲，
  然后马上开始读 GENI 寄存器。**没有等模块内部就绪的窗口**。
- **判读**：这条与 D1 叠加，意味着 caihong 在「上电 → 碰 SE」之间累计等了 **100+60=160ms**；
  我们只有 100ms 且分布在错误的相位。
- **优先级：高。** 与 D1 同源，建议一起改。

### D3 —— **caihong 只碰 pin17 + pin24-27，完全不碰 pin16/pin18** 【caihong 有依据（反证）】

实测枚举 caihong `PadBluetooth.cpp` 全文触碰的 pin：**只有 `17*4096`（电源）和
`(24+i)*4096`（UART TX/RX/CTS/RTS）**。搜 `16*4096`/`gpio16`/`18*4096`/`sw_ctrl`：**零命中**。

- **caihong**：不碰 gpio16（WLAN_EN），**也不碰 gpio18（SW_CTRL）**。
- **我们**：写 gpio16（`06ad938` 我加的）+ 配 gpio18 为输入下拉 + 采样它。
- **判读**：
  - gpio16：caihong 在同芯片上 BT 跑通却完全不碰它 → **我上一轮加 WLAN_EN 是过度推断**。
    它没让情况变坏（实测行为不变），但也不该指望它。
  - gpio18：caihong 连 mux 都不配，而我们把 SW_CTRL 配成输入并当证据读。
    我们的 `sw_ctrl=1` 可能是**未配置的浮空值**，不是模块真的在报「就绪」。
    **这条比 gpio16 更值得注意**：我们可能一直在读一个无意义的值。
- **优先级：中。** 不直接解释 `rxfifo=0`，但解释了为什么 `sw_ctrl=1` 不能作为「模块已上电」的证据。
- **注意**：caihong 是 OnePlus Pad、我们是 Lenovo TB710FU，两块板的 enable 线接法可能确实不同。
  这条标注为「caihong 反证，但硬件可能不同」，不作为强结论。

### D4 —— **`G_S_CMD` 少了 `RFR_OPEN`（bit7）** 【caihong 有依据 + 我方常量佐证】

- **caihong L374**（原文）：`write(uart,G_S_CMD,(1u<<27)|(1u<<7)); receiver=true;`
  —— opcode 之外**还置了 bit7**。
- **我们**（`Tb710fuBluetoothGeni.c:202`）：`wr(geni, TB_GENI_S_CMD0, TB_UART_START_READ << 27);`
  —— **只有 opcode，bit7 未置**。
- **决定性佐证**：我们**自己的头文件**已经定义了这个位，却没用：
  ```c
  #define TB_S_PARAM_RFR_OPEN (1u << 7)     // Geni.h:100
  ```
  全树搜索：**`TB_S_PARAM_RFR_OPEN` 只被定义，从未被使用**。
- **判读**：bit7 是 `RFR_OPEN`（Ready For Receive）。我方注释写着「FIFO 路径不传 RFR_OPEN，
  硬件从 RFR watermark 驱动 RTS」—— 这是照 Linux `geni_se_setup_s_cmd(se, UART_START_READ, 0)`
  抄的（param=0）。但 **caihong 在实机上置了这一位并且跑通了**，差异明确。
  不置它等于没收告诉对端「我可以收」，与 `rxfifo=0` + `S_GENI_CMD_ACTIVE` 挂着等数据的现象
  **完全吻合**。
- **优先级：最高。** 这是本轮唯一「我方有现成未用常量 + 参考实现正好用了 + 现象吻合」的交叉点。
- **依据强度**：caihong 实机验证；且我们自己的常量命名独立佐证了 bit7 的语义（不是我从 `qbt.h` 猜的）。
- **风险**：Linux 上游确实传 param=0。可能 SM8650 的 FIFO 模式不要求 RFR_OPEN 而 caihong
  多置了一位无害 —— 但**多置一位无害**这个可能性反而说明它值得试：最坏是没效果，不会是负作用。

### D5 —— **halt 等待的细节差异** 【caihong 有依据】

- **caihong L334**：`if(v==UINT32_MAX || ((v>>31)&&!((j==2||j==3)&&(v&2)))) clocks=false;`
  即：bit31 置位时，**只有 j==2(0x2328c) 和 j==3(0x23290) 这两个允许 `(v&2)` 例外**。
- **我们**：对 5 个 halt 一律用 `(v & bit31) || !(v & 1)`。
- **判读**：我们比 caihong 宽松（任何 halt 只要 bit31 就放过），**不太可能导致失败**，
  但严格度不同。
- **优先级：低。**

### D6 —— **中断 vs 轮询** 【caihong 有依据，但可能不是病因】

- caihong **完整走中断**：`armcpu_spi_attach` + `M_IRQ_EN`/`S_IRQ_EN` + `G_IRQ_EN=12`。
- 我们**纯轮询**：`SE_IRQ_EN &= ~0xf`，靠读状态字。
- **判读**：轮询理论上可行（我们自己期望这样），但 caihong 没验证过轮询路径。
  如果 D1-D4 都修了仍失败，这是下一个怀疑点。
- **优先级：中低。**

### D7 —— **UART pin 写入时机** 【caihong 有依据】

- caihong 先把 4 个 UART pin 的 mux 检查一遍（L345-348，`((oldPins[i]>>2)&15)>1` → `-EBUSY`），
  **在 BT_EN 拉高之后**（L363）才写。
- 我们：在 `configure_pins()` 里**和 BT_EN 一起**写，即在 BT_EN 拉高之前。
- **优先级：中。**

### D8 —— **我们完全没有 pin 占用检查** 【caihong 有依据】

- **caihong L345-350**：动手前先读 4 个 UART pin 和 pin17 的**旧 mux/CTL**，
  若已被别人占用（`((v>>2)&15)>1` 或 `(v&0x3c)`）就返回 `-EBUSY`，并且**保存旧值以便 stop 时恢复**。
- **我们**：全树搜索 `EBUSY|oldPins|ownership|occupied` → **零命中**。直接覆盖写。
- **判读**：这不解释 `rxfifo=0`（我们写成功了），但如果**别的驱动（比如 Pogo 键盘/UART）**
  在这之前已经把 pin17 或 UART pin 配成别的 mux，我们会静默覆盖或静默失败。
  我们没有这个检查，**失去了一个「环境被占用」的告警**。
- **优先级：低（诊断价值 > 修复价值）。** 但值得加，因为它能把「我们配错了」
  和「别人先占了」区分开。

---

## 4. 建议的修改顺序（一次只改一个）

按证据强度与解释力排序：

1. **D4 先试** —— `S_CMD0 = (1u<<27)|(1u<<7)`。理由：唯一「我方有现成未用常量
   `TB_S_PARAM_RFR_OPEN` + 参考实现正好用了 + 现象吻合」的交叉点；且最坏情况是无副作用。
   **改动是一行**，验证成本最低。
2. **D1+D2 合并改** —— rails 之后 `IOSleep(100)`；BT_EN 拉高后、写 UART pin 前 `IOSleep(60)`。
   这两条是 caihong 原文的两个 `IOSleep`，语义明确，但涉及时序，建议 D4 无效后再动。
3. 若仍失败，**D7**（UART pin 改到 BT_EN 之后写）。
4. 若仍失败，**D6**（改中断驱动）。

**D3（回退 WLAN_EN）建议同时做但不作为实验变量** —— 它有 caihong 反证，留着增加噪声。
不过若要严格「一次一个变量」，D3 可以留到 D4 之后再单独回退。

---

## 5. 明确标注为「只能靠猜」的部分

- `G_*` 宏的**确切数值**：`qbt.h` 不在仓库树内，我按 GENI 通用布局 + 我方权威头文件推断。
  **若 D4 的 bit7 语义判断错了，整条结论失效。**
- caihong 的 `uart[0x64/4]` 我按 `IF_DISABLE` 处理，与我们 `TB_GENI_IF_DISABLE_RO=0x064` 对齐 ——
  数值一致，但 caihong 没用宏名，属于**推断**。
- **SM8650 与 SM8550 的 GENI/WCN 细节是否完全一致**：caihong `board.toml` 写 `soc="SM8650"`，
  但 `soc_source="sm8550"`；它的 WCN 实现是否复用 SM8550 的模组时序，我**无法从仓库确认**。

---

## 6. 本轮已排除（累计 6 项，均有实机数据）

| 假设 | 否证依据 |
|---|---|
| cmd-db 资源名 | `7/7 rails resolved`，7 个地址均非零 |
| 电压不足 | 916/1316 已下发，行为不变 |
| GCC 时钟被踩 | `branch 00f2001f->00f2041f`，RMW 正确 |
| UART 配置 | 115200/7372800/flow/cts=1 全对 |
| WLAN_EN 未拉 | `wlan_en=1` 已确认，行为不变 |
| wrap2 branch 投少了 | **bits 0/1/2/3 投票前已是 1**，只有 bit10 新增 |

最后一条特别值得记：我们加的 3 个 branch bit 是**空操作**，bootloader 早已投好。
改动本身更稳健（不依赖 bootloader 残留），但不是病因。

---

## 7. 当前实机证据原文（`bt2-branches-46932809200.log`）

```
TB710FU BT: power bt_en=1 wlan_en=1 sw_ctrl=1 rails=1
TB710FU BT: se proto=2 tx=48 words width=32 rx=48 words
TB710FU BT: uart 115200 baud, serial clock 7372800 div 4, flow control on, cts=1
TB710FU BT: hci reset (rom) rc=-60 status=ff
TB710FU BT: hci reset diag: rxfifo=0 s_irq=00000c00 m_irq=c0000000 geni_status=00041000
```

逐位解码：

| 值 | 含义 | 推论 |
|---|---|---|
| `rxfifo=0` | RX FIFO 字计数 = 0 | **模块一个字节都没发** |
| `m_irq=0xc0000000` bit30 | `M_TX_FIFO_WATERMARK` | 控制器把数据搬进移位器（**不等于线路上有信号**） |
| `m_irq` bit31 | `TB_RX_LAST` | 无实际数据到达 |
| `s_irq=0x00000c00` bit10/11 | `S_GP_IRQ_1`/`S_GP_IRQ_2` 锁存 | 接收侧异常/事件标志 |
| `geni_status` bit12 | `S_GENI_CMD_ACTIVE` | 接收命令挂着等数据 |

结论：**TX 侧正常，RX 侧空等，模块未响应。** 与 D1/D2/D4「模块未被正确唤醒/未被告知可以发」
的假设方向一致。
