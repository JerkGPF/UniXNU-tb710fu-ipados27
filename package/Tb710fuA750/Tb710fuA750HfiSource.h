/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Gen7.9.0 HFI 2.6.1 queue table layout from qualcomm-linux/kgsl adreno_hfi.h:
 *   HFI_QUEUE_DEFAULT_CNT = 3, HFI_QUEUE_DISPATCH_MAX_CNT = 14 -> 17 reserved headers
 *   table_dwords = 6 + 17 * 12 = 210 (840 B), ring_start = align16(840) = 848 B (212 dwords)
 *   HFI_CMD_PRI = 10, HFI_MSG_PRI = 10, HFI_DBG_PRI = 40
 */
#pragma once

#define TB710FU_HFI_TABLE_DWORDS      210u
#define TB710FU_HFI_RING_DWORD_OFFSET 212u
#define TB710FU_HFI_QUEUE_TYPE(queue) \
    (((queue) == 2u ? 40u : 10u) << 8 | (queue))
