// SPDX-License-Identifier: BSD-2-Clause-Patent
// TB710FU iPadOS 27 GopDisplay CDC report.
//
// The macOS GopDisplaySupport.cpp is tied to the 26C5035r IOAV/family ABI and
// is not linked on iPadOS. This file reports the counters that the shared
// NativeLegacyDisplay.cpp already owns; it does not claim frame injection.
#include <IOKit/IOLib.h>
#include <stddef.h>
#include <string.h>

extern "C" {
extern volatile uint32_t native_legacy_direct[14];
extern volatile uint32_t native_legacy_swapstat[16];
extern volatile uint64_t native_legacy_gop_virtual, native_legacy_gop_bytes;
extern volatile uint32_t native_legacy_gop_width, native_legacy_gop_height;
/* NativeLegacyDisplay lifecycle, from Tb710fuDisplayProbe.cpp. The GOP counters
 * only prove that the presenter moved frames; these say whether the display
 * service was published and whether a client ever submitted a swap. */
extern volatile uint32_t native_legacy_stage;
extern volatile int native_legacy_meta_status, native_legacy_surface_status, native_legacy_client_pid;
extern volatile uint32_t native_legacy_init_result, native_legacy_start_result, native_legacy_probe_match;
extern volatile uint32_t native_legacy_surface_found, native_legacy_client_calls;
extern char native_legacy_client_class[64];
extern volatile uint32_t native_legacy_swap_accepted_count, native_legacy_swap_rejected_count, native_legacy_rej_reason;
extern volatile uint32_t native_legacy_frame_count, native_legacy_gpu_fallbacks, native_legacy_gpu_last_status;
extern volatile uint32_t native_legacy_pm_stage, native_legacy_pm_calls;
extern volatile uint32_t native_legacy_transfer_calls;
extern volatile int native_legacy_transfer_status;
extern volatile uint32_t native_legacy_retirement_calls, native_legacy_retired_frames;
extern volatile int native_legacy_unit_scale_status;

void tb710fu_gop_display_report(void)
{
    printf("TB710FU GOP: direct=%u/%u/%u swaps=%u/%u/%u fence=%u/%u copy=%u lat=%u/%uus reject=%u\n",
           native_legacy_direct[0], native_legacy_direct[1], native_legacy_direct[2],
           native_legacy_swapstat[0], native_legacy_swapstat[1], native_legacy_swapstat[2],
           native_legacy_swapstat[6], native_legacy_direct[9],
           native_legacy_swapstat[7], native_legacy_swapstat[13], native_legacy_swapstat[14],
           native_legacy_swapstat[3]);
    printf("TB710FU GOP full: validated=%u kicks=%u inflight=%u notready=%u nohead=%u latchbusy=%u "
           "fence=%u copy=%u blank=%u flips=%u latches=%u retires=%u slow=%u maxus=%u totalus=%u depth=%u "
           "map=%u/%u/%u bootflips=%u gpuwait=%u/%u/%u long250=%u miss8=%u\n",
           native_legacy_swapstat[0], native_legacy_swapstat[1], native_legacy_swapstat[2],
           native_legacy_swapstat[3], native_legacy_swapstat[4], native_legacy_swapstat[5],
           native_legacy_swapstat[6], native_legacy_swapstat[7], native_legacy_swapstat[8],
           native_legacy_swapstat[9], native_legacy_swapstat[10], native_legacy_swapstat[11],
           native_legacy_swapstat[12], native_legacy_swapstat[13], native_legacy_swapstat[14],
           native_legacy_swapstat[15], native_legacy_direct[0], native_legacy_direct[1],
           native_legacy_direct[2], native_legacy_direct[8], native_legacy_direct[9],
           native_legacy_direct[10], native_legacy_direct[11], native_legacy_direct[12],
           native_legacy_direct[13]);
    printf("TB710FU LEGACY: stage=%u meta=%d init=%u start=%u probe=%u surface=%d/%u scale=%d "
           "client=%u/%d/%s swaps=+%u/-%u(%u) frames=%u pm=%u/%u xfer=%u/%d retire=%u/%u gpu-fb=%u/%u\n",
           native_legacy_stage, native_legacy_meta_status, native_legacy_init_result,
           native_legacy_start_result, native_legacy_probe_match, native_legacy_surface_status,
           native_legacy_surface_found, native_legacy_unit_scale_status,
           native_legacy_client_calls, native_legacy_client_pid, native_legacy_client_class,
           native_legacy_swap_accepted_count, native_legacy_swap_rejected_count, native_legacy_rej_reason,
           native_legacy_frame_count, native_legacy_pm_stage, native_legacy_pm_calls,
           native_legacy_transfer_calls, native_legacy_transfer_status,
           native_legacy_retirement_calls, native_legacy_retired_frames,
           native_legacy_gpu_fallbacks, native_legacy_gpu_last_status);
}

static void frameStatus(void (*emit)(const char *, size_t))
{
    if (!emit) return;
    char line[384];
    int bytes = snprintf(line, sizeof line,
        "TB710FU FRAME status w=%u h=%u base=%llx bytes=%llu stride=%llu flips=%u swaps=%u inflight=%u retires=%u copy=%u half=%u\n",
        native_legacy_gop_width, native_legacy_gop_height,
        (unsigned long long)native_legacy_gop_virtual, (unsigned long long)native_legacy_gop_bytes,
        native_legacy_gop_height ? (unsigned long long)(native_legacy_gop_bytes / native_legacy_gop_height) : 0ull,
        native_legacy_direct[0], native_legacy_swapstat[0], native_legacy_swapstat[2],
        native_legacy_swapstat[11], native_legacy_swapstat[7], native_legacy_swapstat[8]);
    if (bytes > 0) emit(line, (size_t)bytes);
}

static void frameSample(void (*emit)(const char *, size_t))
{
    if (!emit) return;
    const unsigned width = native_legacy_gop_width, height = native_legacy_gop_height;
    const uint64_t bytes = native_legacy_gop_bytes, base = native_legacy_gop_virtual;
    if (!base || !width || !height || width > 16384u || height > 16384u) {
        static const char message[] = "TB710FU FRAME error reason=no-framebuffer\n";
        emit(message, sizeof(message) - 1); return;
    }
    const uint64_t stride = bytes / height;
    if (stride < (uint64_t)width * 4u || stride * height > bytes) {
        static const char message[] = "TB710FU FRAME error reason=bad-layout\n";
        emit(message, sizeof(message) - 1); return;
    }
    enum { OUT_W = 160, OUT_H = 100 };
    char line[4 * OUT_W + 80];
    int at = snprintf(line, sizeof line, "TB710FU FRAME PGM %u %u\n", OUT_W, OUT_H);
    if (at > 0) emit(line, (size_t)at);
    const volatile uint8_t *pixels = (const volatile uint8_t *)(uintptr_t)base;
    constexpr char hex[] = "0123456789abcdef";
    for (unsigned oy = 0; oy < OUT_H; ++oy) {
        const unsigned y = (oy * (height - 1u)) / (OUT_H - 1u);
        at = 0;
        for (unsigned ox = 0; ox < OUT_W; ++ox) {
            const unsigned x = (ox * (width - 1u)) / (OUT_W - 1u);
            const volatile uint8_t *pixel = pixels + (uint64_t)y * stride + (uint64_t)x * 4u;
            const unsigned b = pixel[0], g = pixel[1], r = pixel[2];
            const unsigned luma = (r * 77u + g * 150u + b * 29u) >> 8;
            line[at++] = hex[luma >> 4]; line[at++] = hex[luma & 15u];
        }
        line[at++] = '\n';
        emit(line, (size_t)at);
    }
}

void tb710fu_gop_frame_command(const char *arg, void (*emit)(const char *, size_t))
{
    if (!emit) return;
    if (!arg || !*arg) { frameSample(emit); return; }
    if (strcmp(arg, "status") == 0) { frameStatus(emit); return; }
    if (strcmp(arg, "shot") == 0) { frameSample(emit); return; }
    static const char message[] = "TB710FU FRAME error reason=syntax\n";
    emit(message, sizeof(message) - 1);
}
}
