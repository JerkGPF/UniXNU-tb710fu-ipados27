/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Minimal clock/PLL/RCG helpers for SM8650 GPUCC/GCC, extracted cleanly from
 * UniXNU/UniXNU-sheng package/GpuPowerBoard.h (BSD-2-Clause-Patent). */
#ifndef TB710FU_GPU_POWER_BOARD_H
#define TB710FU_GPU_POWER_BOARD_H
#include <stdint.h>

#define GPB_GCC_GPU_CFG_AHB      0x004u
#define GPB_GCC_GPU_MEMNOC_GFX   0x010u
#define GPB_GCC_GPU_SNOC_DVM_GFX 0x018u
#define GPB_GCC_DDRSS_GPU_AXI    0x154u
#define GPB_CBCR_CLK_OFF         (1u << 31)
#define GPB_CBCR_ENABLE          (1u << 0)

#define GPB_CC_CX_GDSCR          0x9108u
#define GPB_CC_GX_GDSCR          0x905cu
#define GPB_CC_AHB_CLK           0x911cu
#define GPB_CC_CX_GMU_CLK        0x913cu
#define GPB_CC_CXO_CLK           0x9144u
#define GPB_CC_SMMU_VOTE_CLK     0x7000u

#define GPB_PLL_MODE             0x0u
#define GPB_PLL_OPMODE           0x4u
#define GPB_PLL_L_VAL            0x10u
#define GPB_PLL_USER_CTL         0x18u
#define GPB_PLL_OUTCTRL          (1u << 0)
#define GPB_PLL_RESET_N          (1u << 2)
#define GPB_PLL_OUT_MASK         0x7u
#define GPB_PLL_RUN              1u
#define GPB_PLL_LOCK_DET         (1u << 31)

#define GPB_RCG_UPDATE           (1u << 0)
#define GPB_RCG_ROOT_EN          (1u << 1)
#define GPB_RCG_ROOT_OFF         (1u << 31)
#define GPB_RCG_CFG_CLEAR        (0x1fu | (7u << 8) | (3u << 12) | (1u << 20))

enum { GPB_WIN_GCC_GPU = 0, GPB_WIN_GCC_VOTE = 1, GPB_WIN_GPUCC = 2, GPB_WIN_SMMU = 3, GPB_WIN_GPU = 4 };

struct gpb_io {
    void *cookie;
    int (*read32)(void *cookie, unsigned window, uint32_t offset, uint32_t *out);
    int (*write32)(void *cookie, unsigned window, uint32_t offset, uint32_t value);
    void (*delay_us)(void *cookie, unsigned us);
};

struct gpb_result {
    int io_error;
};

static inline int gpb_clock_on(uint32_t cbcr) { return (cbcr & GPB_CBCR_CLK_OFF) == 0; }
static inline int gpb_pll_running(uint32_t mode, uint32_t opmode) { return (opmode & GPB_PLL_RUN) && (mode & GPB_PLL_OUTCTRL); }

static inline int gpb_rd(const struct gpb_io *io, struct gpb_result *r, unsigned window, uint32_t offset, uint32_t *out)
{
    uint32_t v = 0;
    if (io->read32(io->cookie, window, offset, &v)) {
        r->io_error = 1;
        *out = 0;
        return -1;
    }
    *out = v;
    return 0;
}

static inline int gpb_pll_configure(const struct gpb_io *io, struct gpb_result *r, uint32_t base, uint32_t l, uint32_t alpha)
{
    static const uint32_t off[] = {0x10, 0x14, 0x20, 0x24, 0x28, 0x18, 0x1c, 0x2c, 0x30, 0x34, 0x38};
    const uint32_t val[] = {l | (0x44u << 16) | (0x44u << 24), alpha, 0x20485699u, 0x00182261u, 0x82aa299cu,
                            0, 5, 0, 3, 0x9000, 0x34};
    uint32_t mode = 0;
    for (unsigned i = 0; i < sizeof(off) / sizeof(off[0]); ++i) {
        if (val[i] && io->write32(io->cookie, GPB_WIN_GPUCC, base + off[i], val[i])) return -1;
    }
    if (gpb_rd(io, r, GPB_WIN_GPUCC, base + GPB_PLL_MODE, &mode)) return -1;
    if (io->write32(io->cookie, GPB_WIN_GPUCC, base + GPB_PLL_MODE, mode & ~GPB_PLL_OUTCTRL)) return -1;
    if (io->write32(io->cookie, GPB_WIN_GPUCC, base + GPB_PLL_OPMODE, 0)) return -1;
    if (gpb_rd(io, r, GPB_WIN_GPUCC, base + GPB_PLL_MODE, &mode)) return -1;
    return io->write32(io->cookie, GPB_WIN_GPUCC, base + GPB_PLL_MODE, mode | GPB_PLL_RESET_N);
}

static inline int gpb_rcg_set(const struct gpb_io *io, struct gpb_result *r, uint32_t rcgr, uint32_t sel, uint32_t div,
                              uint32_t *cfg_after, unsigned *polls)
{
    uint32_t cmd = 0, cfg = 0;
    int timeout = 1;
    if (gpb_rd(io, r, GPB_WIN_GPUCC, rcgr, &cmd) || io->write32(io->cookie, GPB_WIN_GPUCC, rcgr, cmd | GPB_RCG_ROOT_EN))
        return -1;
    for (unsigned i = 0; i < 500; ++i) {
        if (gpb_rd(io, r, GPB_WIN_GPUCC, rcgr, &cmd)) return -1;
        if (!(cmd & GPB_RCG_ROOT_OFF)) { timeout = 0; break; }
        if (io->delay_us) io->delay_us(io->cookie, 1);
    }
    if (timeout) return 1;
    if (gpb_rd(io, r, GPB_WIN_GPUCC, rcgr + 4, &cfg) ||
        io->write32(io->cookie, GPB_WIN_GPUCC, rcgr + 4, (cfg & ~GPB_RCG_CFG_CLEAR) | (sel << 8) | div))
        return -1;
    if (gpb_rd(io, r, GPB_WIN_GPUCC, rcgr, &cmd) || io->write32(io->cookie, GPB_WIN_GPUCC, rcgr, cmd | GPB_RCG_UPDATE))
        return -1;
    timeout = 1;
    for (unsigned i = 0; i < 500; ++i) {
        ++*polls;
        if (gpb_rd(io, r, GPB_WIN_GPUCC, rcgr, &cmd)) return -1;
        if (!(cmd & GPB_RCG_UPDATE)) { timeout = 0; break; }
        if (io->delay_us) io->delay_us(io->cookie, 1);
    }
    if (timeout) return 1;
    if (io->write32(io->cookie, GPB_WIN_GPUCC, rcgr, cmd & ~GPB_RCG_ROOT_EN)) return -1;
    return gpb_rd(io, r, GPB_WIN_GPUCC, rcgr + 4, cfg_after) ? -1 : 0;
}

static inline int gpb_set_bit0(const struct gpb_io *io, struct gpb_result *r, unsigned w, uint32_t off)
{
    uint32_t v = 0;
    if (gpb_rd(io, r, w, off, &v)) return -1;
    return (v & GPB_CBCR_ENABLE) ? 0 : io->write32(io->cookie, w, off, v | GPB_CBCR_ENABLE);
}

#endif
