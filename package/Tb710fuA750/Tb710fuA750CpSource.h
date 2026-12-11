/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Adreno 750 CP register offsets, power-up register list (a7xx_pwrup_reglist),
 * and CP_PROTECT table (a730_protect).
 *
 * Provenance:
 *   - Register offsets: external/NativeMetal/.../mesa-registers/generated/a6xx.xml.h
 *   - CGC mode & tables: Linux a7xx_catalog.c (0x43051401) & UniXNU NativeAdreno{A740HwInit,PwrupRegs}.h
 */
#pragma once
#include <stdint.h>
#include "NativeAdrenoA740HwInit.h"
#include "NativeAdrenoPwrupRegs.h"

#define TB_CP_GBIF_HALT                  0x03c45u
#define TB_CP_GBIF_SCACHE_CNTL0          0x03c01u
#define TB_CP_GBIF_SCACHE_CNTL1          0x03c02u
#define TB_CP_RBBM_GBIF_HALT             0x00016u
#define TB_CP_RBBM_INT_0_MASK            0x00038u
#define TB_CP_RBBM_INT_0_STATUS          0x00201u
#define TB_CP_RBBM_INT_CLEAR_CMD         0x00037u
#define TB_CP_RBBM_SW_RESET_CMD          0x00043u
#define TB_CP_RBBM_GBIF_CLIENT_QOS_CNTL  0x00011u
#define TB_CP_RBBM_PERFCTR_GPU_BUSY_MASKED 0x0050bu
#define TB_CP_RBBM_PERFCTR_CNTL          0x00500u
#define TB_CP_RBBM_INTERFACE_HANG_INT_CNTL 0x0001fu
#define TB_CP_RBBM_STATUS                0x00210u
#define TB_CP_RBBM_STATUS3               0x00213u
#define TB_CP_RBBM_CLOCK_CNTL_GLOBAL     0x000adu
#define TB_CP_RBBM_CGC_GLOBAL_LOAD_CMD   0x0011eu
#define TB_CP_RBBM_CGC_P2S_TRIG_CMD      0x0011fu
#define TB_CP_RBBM_CGC_P2S_STATUS        0x00122u
#define TB_CP_RBBM_NC_MODE_CNTL          0x00534u
#define TB_CP_UCHE_GBIF_GX_CONFIG        0x00e3au
#define TB_CP_UCHE_TRAP_BASE             0x00e09u
#define TB_CP_UCHE_WRITE_THRU_BASE       0x00e07u
#define TB_CP_UCHE_GMEM_RANGE_MIN        0x00e0bu
#define TB_CP_UCHE_GMEM_RANGE_MAX        0x00e0du
#define TB_CP_UCHE_CACHE_WAYS            0x00e17u
#define TB_CP_UCHE_CMDQ_CONFIG           0x00e3cu
#define TB_CP_UCHE_CLIENT_PF             0x00e19u
#define TB_CP_UCHE_MODE_CNTL             0x00e01u
#define TB_CP_CP_AHB_CNTL                0x0098du
#define TB_CP_CP_APRIV_CNTL              0x00844u
#define TB_CP_CP_BV_APRIV_CNTL           0x00ad0u
#define TB_CP_CP_PROTECT_CNTL            0x0084fu
#define TB_CP_CP_PROTECT                 0x00850u
#define TB_CP_CP_SQE_INSTR_BASE          0x00830u
#define TB_CP_CP_SQE_CNTL                0x00808u
#define TB_CP_CP_BV_RB_RPTR_ADDR         0x00a98u
#define TB_CP_CP_RB_RPTR                 0x00806u
#define TB_CP_CP_RB_WPTR                 0x00807u
#define TB_CP_CP_HW_FAULT                0x00821u
#define TB_CP_CP_PROTECT_STATUS          0x00824u
#define TB_CP_CP_APERTURE_CNTL_HOST      0x00a00u
#define TB_CP_RB_CMP_DBG_ECO_CNTL        0x08e28u
#define TB_CP_TPL1_DBG_ECO_CNTL1         0x0b602u
#define TB_CP_RB_NC_MODE_CNTL            0x08e08u
#define TB_CP_TPL1_NC_MODE_CNTL          0x0b604u
#define TB_CP_SP_NC_MODE_CNTL            0x0ae02u
#define TB_CP_GRAS_NC_MODE_CNTL          0x08602u

#define TB_CP_A750_GMU_CGC_MODE          0x00020202u
#define TB_CP_A750_GPU_IRQ_MASK          0x33d283c2u
