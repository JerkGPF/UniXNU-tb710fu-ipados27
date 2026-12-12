# ADT 变体存档 · 2026-12-12

全部由本设备 `base5.dtb`（591,183 B / 3,662 节点 / msm-id 0x2b8）派生，
用 `tools/adt_inject_hardware.py` 的 round-trip helpers 注入，未经
`devicetree.generate()` 的 arm-io base 校验。

| 文件 | 大小 | arm-io | 用途 | 屏幕结果 |
|---|---|---|---|---|
| `adt-iter.adt` | 15,464 | 3 | 14:58 基线原版 | 停在属性循环 |
| `adt-inject2.adt` | 21,076 | 16 | 核心白名单（timer/ufs/gpu/dpu/usb…） | 遍历完成、不 panic |
| **`adt-iter-all.adt`** | **72,976** | **191** | **★ 全量真实树（今晚最优）** | **遍历完成、不 panic** |
| `adt-all-nonvram.adt` | 64,792 | 191 | 全量 + 删 nvram + freeDT | 遍历后 panic |
| `adt-zero-fix.adt` | 21,140 | 16 | 零长度属性改 4 字节 + freeDT | 遍历后 panic |
| `adt-freedt0.adt` | 15,508 | 3 | 加 DeviceTree=`<0,0>`（copy=true） | 遍历后 panic |
| `adt-nonvram.adt` | 7,280 | 3 | 删 nvram + freeDT | 未单独验证 |
| `base5-device.dtb` | 591,183 | — | 本设备真实树原件（注入源） | — |

## 关键结论

- `/arm-io` 从 3 → 191 节点后，**属性遍历从"卡住"变成"完整走完"**（这是唯一实质推进）
- `copy=false`（不加 `/chosen/memory-map/DeviceTree`）**不 panic**；`copy=true` 遍历后 panic
- 明天的下一步：在 191 节点上做减法二分，先删 `qcom,kgsl-3d0@3d00000`（176 属性）
