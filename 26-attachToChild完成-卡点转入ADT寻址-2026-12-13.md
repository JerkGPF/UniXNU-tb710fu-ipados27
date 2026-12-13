# attachToChild 确认完成，卡点转入 ADT 寻址（2026-12-13 16:05）

## 一、决定性结果

探针 `8f7540b3`（hook `tb710fu_ac1..ac7`），内核 `776bd2f5`（0026..0036）。

**屏幕最后：`XNU enter: _Z11tb710fu_ac6v`**

```c
tb710fu_ac6();                      // ← 最后打印
if (needChild) {
    tb710fu_ac7();                  // ← 未执行
    ret &= child->attachToParent( this, plane );
}
return ret;                         // ← attachToChild 从这里正常返回
```

**`ac7` 未执行的原因不是卡住，而是 `needChild == false`，这是正确行为**：
`attachToParent` 刚刚已经用 `parent->makeLink(this, kChildSetIndex)` 建好子链接，
这里的 re-check 必然判为"已存在"。

**⇒ `attachToChild` 完成，`attachToParent` 返回，`IODeviceTreeAlloc` 首个节点挂接成功。**

## 二、卡点位置

改用 `SecureDT*` 探针（`a789f503`，6 个 hook 全生效），屏幕最后：

**`XNU enter: SecureDTGetProperty`**，此后 `SecureDTIterateProperties` 不再返回。

`SecureDTGetProperty` 是 `MakeReferenceTable` 用来**按名字取属性值**的函数：

```c
while (kSuccess == SecureDTIterateProperties(&dtIter, &name)) {
    if (kSuccess != SecureDTGetProperty(dtEntry, name, &prop, &propSize)) {
        continue;                       // ← 卡在这个调用里
    }
    ...
}
```

## 三、离线验证：ADT 本身完全正确（排除数据问题）

| 检查项 | 191 节点版 | 3 节点版 |
|---|---|---|
| 总字节 | 72,976 | 15,464 |
| 解析节点数 | **207** | 19 |
| 解析尾差 | **0**（完全对齐） | **0** |
| 属性总数 | 1,129 | 105 |
| 单节点最多属性 | 27 | 27 |
| 单节点最多子节点 | 191 | 7 |
| 无 NUL 终止的属性名 | **0** | 0 |
| 最长属性名 | 30 字节（< 32） | 30 |
| 含控制/非 ASCII 名 | **0** | 0 |

**对齐规则也一致**：

```c
// XNU pexpert/gen/device_tree.c: next_prop_region
os_add3_overflow((uintptr_t)prop, prop->length, sizeof(DeviceTreeNodeProperty) + 3, &next_addr);
next_addr &= ~(3ULL);                       // = (36 + length + 3) & ~3

// 我们的 devicetree.py 编码
cursor += size + (-size % 4)                // 数学上等价
```

⇒ **ADT 结构、对齐、命名全部合法。问题在"如何寻址"，不在数据本身。**

## 四、因此 0037 加三个边界检查

`SecureDTGetPropertyInternal` 的搜索是 `for (k = 0; k < entry->nProperties; k++)`，
**有界循环不可能挂住**，除非：

```c
if (region_size == 0)
    panic("tb710fu: device tree region is empty (root %p size 0)");     // DTEnd == DTRootNode

if (entry outside [region_start, region_start + region_size))
    panic("tb710fu: dt entry %p outside region [%p,+%zu)");             // entry 走出树外

if (entry->nProperties > 64)
    panic("tb710fu: dt entry %p has nProperties=%u, lookup '%s'");       // entry 指向数据而非节点头
```

三个 panic 分别对应：**区域为空**、**entry 越界**、**entry 错位**。
panic 文本会带上 entry 指针、nProperties 和属性名。

```
commit 6977592 → CI run 49081519959 → 后台 v5TW1g
链式验证 10/10
```

## 五、到这里为止的完整排除链

| 假设 | 结论 | 依据 |
|---|---|---|
| 锁未初始化 / 释放不归还 | **排除** | 0033 自检 acquire→release→acquire 全过 |
| 内存不可靠（Device 属性） | **排除** | 0035 堆写读回通过，无 panic |
| makeLink 内部卡 | **排除** | 0034 step1/2/3 全出 |
| attachToChild 卡住 | **排除** | 0036 ac1..ac6 全出，ac7 因 needChild=false 正常跳过 |
| ADT 格式/对齐/命名错误 | **排除** | 离线解析 207 节点、尾差 0、对齐等价 |
| **ADT 寻址（entry/region）** | **待定** | 0037 三个边界检查 |

---

# 【追加·X章】2026-12-13 16:31 ★ mt4 打印：属性表写入成功

## X1. 硬件结果

探针 `a6fb0c02`（hook `tb710fu_mt1..mt4`），内核 `11be07bf`（0026..0038）。

**屏幕最后：`XNU enter: _Z11tb710fu_mt4v`**

## X2. 这个结果的价值

```c
propTable->setObject( nameKey, data);     // ← 已成功
tb710fu_mt4();                            // ← 最后打印
```

**`OSDictionary::setObject` 成功**，意味着：

- 字典扩容（容量 4 → 27，多次 realloc）**正常**
- 对象的 retain/release 计数**正常**
- 堆分配在这一步**正常**

⇒ **这是今天第一次证明 IOKit 的对象系统在当前环境下是可用的。**

## X3. 剩余 5 个候选（mt4 之后到循环底）

```c
data->release();                       // ①
nameKey->release();                    // ②
if (nameKey == gIODTNameKey) {         // ③ 属性名为 "name" 时新分配 OSSymbol
    sym = OSSymbol::withCStringNoCopy((const char *) prop);
    regEntry->setName( sym );
    sym->release();
} else if (nameKey == gIODTUnitKey) {  // ④ strncpy(location, prop, propSize) + removeObject
    ...
} else if (noLocation && !strncmp(name, "reg", sizeof("reg"))) {   // ⑤
    snprintf(location, sizeof(location), "%X", *((uint32_t *) prop));
}
```

## X4. 已派发 0039（mt5/6/7）

```c
mt5   两个 release() 之后
mt6   分支链结束后（循环体末尾）
mt7   return regEntry 之前（整个逐节点循环完成）
```

| 最后出现 | 卡在 |
|---|---|
| mt4 | `data->release()` / `nameKey->release()` |
| mt5 | gIODTNameKey 分支（新建 OSSymbol / setName）或 gIODTUnitKey 分支 |
| mt6 | 下一轮迭代（回来会看到 mt1） |
| **mt7** | 🎯 **`MakeReferenceTable` 整层通过** |

```
commit 596386d → CI run 49087564966 → 后台 2tAbRc
链式 12/12
```

## X5. 今天的完整路径（可按层回溯）

```
IODeviceTreeAlloc
  └─ MakeReferenceTable(每节点)
       ├─ new IOService / init()                    ✅
       ├─ SecureDTInitPropertyIterator              ✅
       ├─ SecureDTGetProperty("kernel-only")        ✅
       └─ while (SecureDTIterateProperties)         ← 卡点在这一层内
            ├─ mt1 IterateProperties                ✅
            ├─ SecureDTGetProperty(name)            ✅
            ├─ mt2                                  ✅
            ├─ OSSymbol/OSData 创建                  ✅
            ├─ mt3                                  ✅
            ├─ propTable->setObject                  ✅
            ├─ mt4                                  ✅ 本次
            └─ release / 分支 / 循环尾                ← 0039
```
