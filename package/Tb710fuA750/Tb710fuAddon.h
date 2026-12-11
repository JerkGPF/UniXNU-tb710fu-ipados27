/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Bounds-checked reader + libkern zlib inflater for the NGPUADD2 boot addon
 * container (UniXNU scripts/make-gpu-addon.py).
 *
 * Origin-Commit: UniXNU-xiaomipad8pro PianoFirmwareCore.c / archive/codex-dirty-cb03cb2 Tb710fuAddon.{h,c}
 * Reason: Deliver TB710FU local stock firmware blobs (gmu_gen70900.bin,
 * gen70900_sqe.fw, gen70900_zap.mbn) inside kernel.macho.gpuaddon at flash time
 * without committing proprietary binaries to Git or CI.
 */
#ifndef TB710FU_A750_ADDON_H
#define TB710FU_A750_ADDON_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define TB710FU_ADDON_MAGIC       "NGPUADD2"
#define TB710FU_ADDON_HEADER      24u
#define TB710FU_ADDON_ENTRY       24u
#define TB710FU_ADDON_PATH_MAX    160u
#define TB710FU_ADDON_MAX_ENTRIES 4096u
#define TB710FU_ADDON_MAX_BYTES   (64ULL << 20)

enum {
    TB710FU_ADDON_OK        = 0,
    TB710FU_ADDON_NOT_FOUND = 1,
    TB710FU_ADDON_DAMAGED   = 2,
    TB710FU_ADDON_NO_ADDON  = 3,
    TB710FU_ADDON_BAD_SIZE  = 4,
    TB710FU_ADDON_NO_MEM    = 5,
    TB710FU_ADDON_INFLATE   = 6,
};

typedef struct {
    const char *path;
    uint32_t mode;
    uint64_t size;
    const uint8_t *packed;
    uint64_t packed_bytes;
} Tb710fuAddonEntry;

int tb710fu_addon_find(const uint8_t *addon, uint64_t bytes, const char *path, Tb710fuAddonEntry *entry);

/* Extract and inflate one entry from native_ram_block_gpu_addon() into a
 * kalloc_data-allocated buffer of exact size expected_bytes. Caller retains
 * or frees via tb710fu_a750_addon_free(*out_data, expected_bytes). */
int tb710fu_a750_addon_extract(const char *path, uint64_t expected_bytes, uint8_t **out_data);
void tb710fu_a750_addon_free(uint8_t *data, uint64_t bytes);

#ifdef __cplusplus
}
#endif

#endif /* TB710FU_A750_ADDON_H */
