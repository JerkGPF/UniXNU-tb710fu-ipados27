// SPDX-License-Identifier: BSD-2-Clause-Patent
// Stage-1 tables for the inherited display domain on TB710FU (SM8650Q-AB).
//
// Spliced into the ShengUfs driver's dpuEnable() by build-tb710fu-source-storage-archive.py,
// replacing the body between "  (void) smmu;" and "  dpuClean (l1, bytes);". That method is the
// one breezeczz/UniXNU-caihong uses on the same SoC (OPD2404), and its three splice anchors were
// verified present in the ShengUfs revision this board pins.
//
// Why the stock body is not good enough here. It identity-maps the whole 0x80000000..0xffffffff
// range with two 1 GiB block descriptors (l1[2] and l1[3]) using attribute word
// (1<<10)|(1<<6). The display's own framebuffer at 0xd5100000 does fall inside that range, so the
// mapping is not exactly wrong, but it is 2 MiB-granular at best and carries no per-page
// attributes: the DPU fetch of the scanout or of a compositor slot has no page-table entry it can
// use with the memory type the hardware expects. The tables below instead describe the firmware
// splash reservation with an L3 page table and leave the compositor's four 32 MiB slots as a
// window the driver fills through native_ufs_dpu_map.
//
// Board facts this file depends on, all measured rather than assumed:
//   - the GOP framebuffer is at 0xd5100000 with 3200x2000x4 = 25,600,000 bytes  (COM5 boot log)
//   - the firmware reserves exactly [0xd5100000, 0xd7c00000), 0x2b00000 bytes  (ADT /reserved-memory/splash_region)
//   - kDpuWindow=0x10000000, kDpuSlots=4, kDpuSlotBytes=32 MiB, kDpuSlotTables=16  (ShengUfs constants)
//
// The constants are NOT copied from caihong: its panel is 3000x2120 with pitch 9024, this one is
// 3200x2000 with stride 12800. Only the table layout and the entry attribute word are shared,
// because both describe the same SMMU and the same reservation layout.

// The firmware's splash reservation, from the board ADT rather than from the surface geometry.
constexpr uint32_t splash = 0xd5100000, splashEnd = 0xd5100000 + 0x2b00000;

// Splash is mapped with 2 MiB L2 entries over the 1 GiB-aligned window that contains it, then
// with 4 KiB L3 pages inside that window. splashAligned is the 2 MiB-aligned start, so
// splashBlocks is the number of L3 tables the reservation needs.
constexpr uint32_t large = 1u << 21, splashAligned = splash & ~(large - 1);
constexpr unsigned splashBlocks = (splashEnd - splashAligned + large - 1) / large;

// Page 0 holds L1 and shares the first 512 entries with L2 (the stock comment in the driver
// explains the self-reference); pages 2.. hold the window's L3 tables; after those comes the
// splash L2 table, then one L3 table per splash block.
constexpr unsigned splashL2 = 2 + kDpuSlots * kDpuSlotTables;
constexpr size_t bytes = (splashL2 + 1 + splashBlocks) * 4096;

// Pre-flight. Every condition here was chosen because a wrong value on this board would fault
// the display's fetches instead of failing cleanly, and a fault on the display bank takes the
// panel down with the kernel's console still printing. bank != 4 in caihong's copy is deliberately
// not reproduced: that board's display context bank is known to be 4, while this driver receives
// its bank from the SMR/S2CR survey, so pinning a number here would be a guess.
const uint32_t groups = read32(smmu, 0x20) & 255, id1 = read32(smmu, 0x24);
const uint32_t id2 = read32(smmu, 0x28), outputSize = (id2 >> 4) & 15;
if (!groups || groups > 128 || (id1 & (1u << 31)) || outputSize > 5 ||
    !(id2 & (1u << 12)) || !(read32(smmu, 0x1800 + bank * 4) & 1) ||
    oldSctlr != 0xe0 || (read32(cb, 0x58) & kDpuFaults)) {
    native_ufs_dpu_state = 0xdead0010; return;
}

// No other live stream may already target the display's context bank, and no other stream may
// match the display's stream IDs, or enabling translation here would move someone else's DMA.
for (unsigned i = 0; i < groups; ++i) {
    if (i == bank) continue;
    const uint32_t smr = read32(smmu, 0x800 + i * 4), route = read32(smmu, 0xc00 + i * 4);
    if (!(smr & (1u << 31))) continue;
    const uint32_t compare = ~(smr >> 16) & 0x7fff;
    if (((route & 0x300ff) == bank) || !((smr ^ 0x1c00) & compare) || !((smr ^ 0x1c02) & compare)) {
        native_ufs_dpu_state = 0xdead0011; return;
    }
}

IOBufferMemoryDescriptor *tables = IOBufferMemoryDescriptor::inTaskWithOptions(kernel_task,
    static_cast<IOOptionBits>(kIODirectionInOut) | static_cast<IOOptionBits>(kIOMemoryMapperNone),
    bytes, 16384);
if (!tables) { native_ufs_dpu_state = 0xdead0002; return; }

uint64_t *l1 = static_cast<uint64_t *>(tables->getBytesNoCopy());

// this board's descriptor is not physically contiguous (the stock body asked for
// kIOMemoryPhysicallyContiguous and used getPhysicalSegment(0) alone), so each table page is
// resolved individually and checked to be page-aligned and inside the 36-bit IPA range.
auto page = [&](unsigned index) -> uint64_t {
    IOByteCount length = 0;
    const uint64_t pa = tables->getPhysicalSegment(index * 4096, &length, kIOMemoryMapperNone);
    return length >= 4096 && !(pa & 4095) && pa < (1ull << 36) ? pa : 0;
};

bool valid = l1 != nullptr;
for (unsigned i = 0; valid && i < bytes / 4096; ++i) valid = page(i) != 0;
gDpuLock = valid ? IOLockAlloc() : nullptr;
if (!gDpuLock) { tables->release(); native_ufs_dpu_state = 0xdead0012; return; }

bzero(l1, bytes);
const uint64_t pa = page(0);

// L1 entry for the compositor window's 1 GiB group, then its L3 tables.
l1[kDpuWindow >> 30] = page(1) | 3;
for (unsigned i = 0; i < kDpuSlots * kDpuSlotTables; ++i)
    l1[512 + ((kDpuWindow >> 21) & 511) + i] = page(2 + i) | 3;

// L1 entry for the splash group, then the splash L2 table and one L3 table per block. Each L3
// entry is a 4 KiB page descriptor: AttrIndx/AP/AF as below, and the (3ull << 53) bits that the
// same SoC's working driver sets. Pages outside the reservation are left invalid on purpose, so a
// fetch that runs off the splash bounds faults instead of reading whatever is behind it.
l1[splash >> 30] = page(splashL2) | 3;
uint64_t *identity = l1 + 512 * splashL2;
for (unsigned i = 0; i < splashBlocks; ++i) {
    const unsigned index = splashL2 + 1 + i;
    identity[((splashAligned >> 21) & 511) + i] = page(index) | 3;
    for (unsigned j = 0; j < 512; ++j) {
        const uint64_t phys = splashAligned + uint64_t(i) * large + j * 4096;
        if (phys >= splash && phys < splashEnd)
            l1[index * 512 + j] = phys | (3ull << 53) | (1u << 10) | (3u << 6) | 3;
    }
}

