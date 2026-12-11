/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* TB710FU SM8650Q-AB Adreno 750 (0x43051401) GMU/RSCC/PDC/firmware source facts.
 *
 * Provenance:
 *   - Register offsets: external/NativeMetal/.../mesa-registers/xml/adreno/{a6xx,a6xx_gmu}.xml
 *   - A750 chip & RSCC sequence: Linux drivers/gpu/drm/msm/adreno/{a7xx_catalog.c,a6xx_gmu.c}
 *   - CM3 fault mask: qualcomm-linux/kgsl adreno_hfi.h (HFI_IRQ_CM3_FAULT_MASK = BIT(15))
 *   - Hardware windows: TB710FU live adt-input.dts (qcom,kgsl-3d0@3d00000, qcom,gmu@3d69000)
 *   - Firmware SHA-256 digests: TB710FU local stock firmware (never committed to Git).
 */
#pragma once
#include <stddef.h>
#include <stdint.h>

#define REG_GMU_CM3_ITCM_START           UINT32_C(0x1b400)
#define REG_GMU_CM3_DTCM_START           UINT32_C(0x1c400)
#define REG_GMU_CM3_SYSRESET             UINT32_C(0x1f800)
#define REG_GMU_CM3_BOOT_CONFIG          UINT32_C(0x1f801)
#define REG_GMU_CM3_FW_INIT_RESULT       UINT32_C(0x1f81c)
#define REG_GMU_CM3_CFG                  UINT32_C(0x1f82d)
#define REG_GMU_HFI_QTBL_ADDR            UINT32_C(0x1f985)
#define REG_GMU_HFI_QTBL_INFO            UINT32_C(0x1f984)
#define REG_GMU_HFI_CTRL_INIT            UINT32_C(0x1f986)
#define REG_GMU_HFI_CTRL_STATUS          UINT32_C(0x1f980)
#define REG_GMU_HOST2GMU_INTR_SET        UINT32_C(0x1f994)
#define REG_GMU_GMU2HOST_INTR_CLR        UINT32_C(0x1f991)
#define REG_GMU_GMU2HOST_INTR_INFO       UINT32_C(0x1f992)
#define REG_GMU_AO_HOST_INTERRUPT_STATUS UINT32_C(0x23b05)
#define REG_GMU_AO_AHB_FENCE_CTRL        UINT32_C(0x23b10)
#define REG_GMU_AHB_FENCE_RANGE_0        UINT32_C(0x23b11)
#define REG_GMU_AHB_FENCE_STATUS         UINT32_C(0x23b13)
#define REG_GMU_SYS_BUS_CONFIG           UINT32_C(0x1f40f)
#define REG_GMU_ICACHE_CONFIG            UINT32_C(0x1f400)
#define REG_GMU_DCACHE_CONFIG            UINT32_C(0x1f401)
#define REG_GPU_GMU_AO_GMU_CGC_MODE_CNTL  UINT32_C(0x23b09)
#define REG_GPU_GMU_AO_GMU_CGC_DELAY_CNTL UINT32_C(0x23b0a)
#define REG_GPU_GMU_AO_GMU_CGC_HYST_CNTL  UINT32_C(0x23b0b)
#define REG_GPU_GMU_CX_GMU_CX_FAL_INTF     UINT32_C(0x1f8f0)
#define REG_GPU_GMU_CX_GMU_CX_FALNEXT_INTF UINT32_C(0x1f8f1)
#define REG_GMU_GENERAL_8                UINT32_C(0x1f9cd)
#define REG_GMU_GENERAL_9                UINT32_C(0x1f9ce)
#define REG_GMU_GENERAL_10               UINT32_C(0x1f9cf)
#define REG_GPU_RSCC_RSC_STATUS0_DRV0    UINT32_C(0x0004)
#define REG_RSCC_PDC_SEQ_START_ADDR      UINT32_C(0x0008)
#define REG_RSCC_PDC_MATCH_VALUE_LO      UINT32_C(0x0009)
#define REG_RSCC_PDC_MATCH_VALUE_HI      UINT32_C(0x000a)
#define REG_RSCC_PDC_SLAVE_ID_DRV0       UINT32_C(0x000b)
#define REG_RSCC_HIDDEN_TCS_CMD0_ADDR    UINT32_C(0x000d)
#define REG_RSCC_HIDDEN_TCS_CMD0_DATA    UINT32_C(0x000e)
#define REG_RSCC_OVERRIDE_START_ADDR     UINT32_C(0x0100)
#define REG_RSCC_SEQ_BUSY_DRV0           UINT32_C(0x0101)
#define REG_RSCC_SEQ_MEM_0_DRV0          UINT32_C(0x0180)
#define REG_CX_MISC_TCM_RET_CNTL         UINT32_C(0x0039)
#define REG_GBIF_QSB_SIDE0               UINT32_C(0x3c03)
#define REG_GBIF_HALT                    UINT32_C(0x3c45)
#define REG_GBIF_HALT_ACK                UINT32_C(0x3c46)
#define REG_RBBM_STATUS                  UINT32_C(0x0210)
#define REG_RBBM_STATUS3                 UINT32_C(0x0213)
#define REG_CP_SQE_CNTL                  UINT32_C(0x0808)
#define REG_PDC_GPU_ENABLE_PDC           UINT32_C(0x1140)
#define REG_PDC_GPU_SEQ_START_ADDR       UINT32_C(0x1148)

#define SHENG_GMU_CHIP_ID           0x43051401u
#define SHENG_GMU_FW_CHIP_ID        0x07090100u
#define SHENG_GMU_CORE_GPU_DELTA    0x00068000u
#define SHENG_GMU_FIRMWARE_BYTES    78588u
#define SHENG_GMU_AO_FATAL_MASK     0x00000029u  /* WDOG_BITE(0)|FENCE_ERR(3)|HOST_AHB_BUS_ERROR(5) */
#define SHENG_GMU_CM3_FATAL_MASK    0x00008000u  /* HFI_IRQ_CM3_FAULT_MASK = BIT(15) */
#define SHENG_GMU_RSC_SETUP_COUNT   19u
#define SHENG_GMU_STARTUP_TIMEOUT_US 100000u     /* 100 ms Gen7 readiness deadline */

/* gmu_gen70900.bin (78,588 B) SHA-256 */
static const uint8_t sheng_gmu_firmware_sha256[32] = {
    0x96, 0x85, 0xf6, 0x2c, 0x42, 0x54, 0x3b, 0xef,
    0xca, 0xee, 0x68, 0xd2, 0x53, 0x55, 0xe1, 0x6b,
    0xf5, 0x5c, 0xdb, 0x0d, 0x57, 0x3b, 0xdd, 0xcc,
    0x9f, 0x66, 0x33, 0xf5, 0x9e, 0xec, 0x3f, 0x72,
};

/* gen70900_sqe.fw (85,364 B) SHA-256 */
#define TB710FU_A750_SQE_BYTES 85364u
static const uint8_t tb710fu_a750_sqe_sha256[32] = {
    0xf7, 0x56, 0xba, 0xfe, 0x5f, 0x69, 0xa8, 0x71,
    0x61, 0xc7, 0xc5, 0x33, 0x85, 0x38, 0x63, 0x74,
    0xa7, 0x91, 0x86, 0x1a, 0x57, 0x4c, 0x24, 0x4e,
    0x84, 0x5b, 0xab, 0xa6, 0x77, 0x99, 0x38, 0x42,
};

/* Windows: Core (gmu), Rscc, Pdc (gmu_pdc), Gpu (kgsl_3d0_reg_memory), CxMisc */
static const uint64_t sheng_gmu_window_physical[5] = {
    0x03d68000ull, 0x03d50000ull, 0x0b280000ull, 0x03d00000ull, 0x03d9e000ull,
};
static const size_t sheng_gmu_window_bytes[5] = {
    0x37000u, 0x10000u, 0x10000u, 0x40000u, 0x2000u,
};

typedef struct {
    unsigned window;
    size_t byte_offset;
    uint32_t value;
} ShengGmuSetupWrite;

/* Linux a6xx_gmu_rpmh_init() for A750 (ADRENO_7XX_GEN3): 17 RSCC + 2 PDC writes. */
static const ShengGmuSetupWrite sheng_gmu_rsc_setup[SHENG_GMU_RSC_SETUP_COUNT] = {
    {1, 0x0010u, 0x01000000u},
    {1, 0x002cu, 0x00000001u},
    {1, 0x0038u, 0x00000000u},
    {1, 0x0034u, 0x00000000u},
    {1, 0x0040u, 0x00000000u},
    {1, 0x003cu, 0x00000000u},
    {1, 0x0048u, 0x80000000u},
    {1, 0x0044u, 0x00000000u},
    {1, 0x0400u, 0x00000000u},
    {1, 0x0020u, 0x00004520u},
    {1, 0x0024u, 0x00004510u},
    {1, 0x0028u, 0x00004514u},
    {1, 0x0600u, 0xeaaae5a0u},
    {1, 0x0604u, 0xe1a1ebabu},
    {1, 0x0608u, 0xa2e0a581u},
    {1, 0x060cu, 0xecac82e2u},
    {1, 0x0610u, 0x0020edadu},
    {2, 0x4520u, 0x00000000u},
    {2, 0x4500u, 0x80000001u},
};
