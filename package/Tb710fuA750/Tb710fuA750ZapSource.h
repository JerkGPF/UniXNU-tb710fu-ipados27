/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* TB710FU Lenovo-signed gen70900_zap.mbn layout and SHA-256 verification facts.
 *
 * Provenance:
 *   - Reserved carveout: TB710FU adt-input.dts (/reserved-memory/gpu_microcode_region@9b09a000)
 *   - ELF segments & SHA-256: TB710FU local stock gen70900_zap.mbn (12,088 B, Lenovo-signed)
 */
#pragma once
#include <stdint.h>

#define TB_ZAP_IMAGE_BYTES      UINT64_C(0x2f38)      /* 12,088 B */
#define TB_ZAP_PHYSICAL_BASE    UINT64_C(0x9b09a000)
#define TB_ZAP_PHYSICAL_BYTES   UINT64_C(0x2000)      /* 8 KiB */
#define TB_ZAP_ELF_HEADER_BYTES UINT64_C(0x94)
#define TB_ZAP_HASH_OFFSET      UINT64_C(0x2000)
#define TB_ZAP_HASH_BYTES       UINT64_C(0xf38)
#define TB_ZAP_METADATA_BYTES   UINT64_C(0xfcc)       /* 0x94 + 0xf38 */
#define TB_ZAP_LOAD_OFFSET      UINT64_C(0x1000)
#define TB_ZAP_LOAD_FILE_BYTES  UINT64_C(0x430)
#define TB_ZAP_LOAD_MEMORY_BYTES UINT64_C(0x430)
#define TB_ZAP_RELOCATED_BYTES  UINT64_C(0x1000)

static const uint8_t tb710fu_a750_zap_sha256[32] = {
    0xc4, 0xf0, 0x86, 0x95, 0x64, 0x67, 0xa8, 0xbc,
    0x7a, 0x67, 0xc3, 0xcc, 0x5e, 0xb8, 0xed, 0xc1,
    0x7e, 0xee, 0x6f, 0xe9, 0x39, 0x0b, 0x9f, 0x32,
    0xdd, 0x63, 0x05, 0xd1, 0xe2, 0xf0, 0xf6, 0xcb,
};
