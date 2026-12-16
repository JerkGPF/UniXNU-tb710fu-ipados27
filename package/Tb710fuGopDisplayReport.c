// SPDX-License-Identifier: BSD-2-Clause-Patent
// TB710FU iPadOS 27 GopDisplay CDC report.
//
// The macOS GopDisplaySupport.cpp is tied to the 26C5035r IOAV/family ABI and
// is not linked on iPadOS. This file reports the counters that the shared
// NativeLegacyDisplay.cpp already owns; it does not claim frame injection.
#include <stdint.h>
#include <IOKit/IOLib.h>
#include <stddef.h>
#include <string.h>

extern "C" {
extern volatile uint32_t native_legacy_direct[14];
extern volatile uint32_t native_legacy_swapstat[16];
extern volatile uint64_t native_legacy_gop_virtual, native_legacy_gop_bytes;
extern volatile uint32_t native_legacy_gop_width, native_legacy_gop_height;
/* NativeLegacyDisplay lifecycle and swap validation state, maintained by
 * Tb710fuDisplayProbe.cpp. These are read-only observations: the GOP counters
 * above only count accepted swaps, while these distinguish "userspace never
 * submitted a swap" (validation_calls == 0) from "submitted and rejected"
 * (rejected_count > 0, with the rejection reason and request fields below).
 * The GPU handoff counters live in NativeGOPPresenter.cpp (gpu offers and
 * completions for fb-gpu=1). */
extern volatile uint32_t native_legacy_stage;
extern volatile int native_legacy_meta_status, native_legacy_surface_status, native_legacy_client_pid;
extern volatile uint32_t native_legacy_init_result, native_legacy_start_result, native_legacy_probe_match;
extern volatile uint32_t native_legacy_surface_found, native_legacy_dt_attached;
extern volatile int native_legacy_unit_scale_status;
extern volatile uint32_t native_legacy_client_calls;
extern char native_legacy_client_class[64];
extern volatile uint32_t native_legacy_swap_validation_calls, native_legacy_swap_validation_result;
extern volatile uint32_t native_legacy_swap_validation_reason;
extern volatile uint32_t native_legacy_swap_accepted_count, native_legacy_swap_rejected_count, native_legacy_rej_reason;
extern volatile uint64_t native_legacy_rej_surfaces[4];
extern volatile uint32_t native_legacy_rej_state[3], native_legacy_rej_options[3], native_legacy_rej_size[2];
extern volatile uint32_t native_legacy_rej_rects[2][4];
extern char native_legacy_rej_class[32];
extern volatile uint64_t native_legacy_rej_surface[7];
extern volatile uint32_t native_legacy_frame_count;
extern volatile uint32_t native_legacy_prepare_calls, native_legacy_prepare_failures;
extern volatile uint32_t native_legacy_pm_stage, native_legacy_pm_calls;
extern volatile uint32_t native_legacy_transfer_calls;
extern volatile int native_legacy_transfer_status;
extern volatile uint32_t native_legacy_retirement_calls, native_legacy_retired_frames;
extern volatile uint32_t native_legacy_gpu_fallbacks, native_legacy_gpu_last_status;
extern volatile uint64_t native_gop_gpu_offers, native_gop_gpu_completions, native_gop_gpu_failures, native_gop_gpu_abandoned;
/* Display refresh tick: [0] armed [1] sent [2] idle stop [3] late [4] started [5] refresh reported [6] hz. */
extern volatile uint64_t native_legacy_vsync_events[8];
/* [0] probe ran [1] arg on [2] AppleARMPlatform load [3] postModLoad [4] class [5] attach [6] register [7] setProperties calls [8] level */
extern volatile int32_t tb710fu_backlight_status[12];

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
    printf("TB710FU LEGACY: stage=%u meta=%d init=%u start=%u probe=%u dt=%u surface=%d/%u scale=%d "
           "client=%u/%d/%s validate=%u/%u/%u swaps=+%u/-%u(rej=%u) frames=%u "
           "pm=%u/%u xfer=%u/%d prepare=%u/%u retire=%u/%u gpu-fb=%u/%u handoff=%llu/%llu/%llu/%llu\n",
           (unsigned)native_legacy_stage, (int)native_legacy_meta_status,
           (unsigned)native_legacy_init_result, (unsigned)native_legacy_start_result,
           (unsigned)native_legacy_probe_match, (unsigned)native_legacy_dt_attached,
           (int)native_legacy_surface_status, (unsigned)native_legacy_surface_found,
           (int)native_legacy_unit_scale_status,
           (unsigned)native_legacy_client_calls, (int)native_legacy_client_pid, native_legacy_client_class,
           (unsigned)native_legacy_swap_validation_calls, (unsigned)native_legacy_swap_validation_result,
           (unsigned)native_legacy_swap_validation_reason,
           (unsigned)native_legacy_swap_accepted_count, (unsigned)native_legacy_swap_rejected_count,
           (unsigned)native_legacy_rej_reason, (unsigned)native_legacy_frame_count,
           (unsigned)native_legacy_pm_stage, (unsigned)native_legacy_pm_calls,
           (unsigned)native_legacy_transfer_calls, (int)native_legacy_transfer_status,
           (unsigned)native_legacy_prepare_calls, (unsigned)native_legacy_prepare_failures,
           (unsigned)native_legacy_retirement_calls, (unsigned)native_legacy_retired_frames,
           (unsigned)native_legacy_gpu_fallbacks, (unsigned)native_legacy_gpu_last_status,
           (unsigned long long)native_gop_gpu_offers, (unsigned long long)native_gop_gpu_completions,
           (unsigned long long)native_gop_gpu_failures, (unsigned long long)native_gop_gpu_abandoned);
    printf("TB710FU VSYNC: armed=%llu sent=%llu idle=%llu late=%llu start=%llu refresh=%llu hz=%llu\n",
           (unsigned long long)native_legacy_vsync_events[0], (unsigned long long)native_legacy_vsync_events[1],
           (unsigned long long)native_legacy_vsync_events[2], (unsigned long long)native_legacy_vsync_events[3],
           (unsigned long long)native_legacy_vsync_events[4], (unsigned long long)native_legacy_vsync_events[5],
           (unsigned long long)native_legacy_vsync_events[6]);
    printf("TB710FU BL: ran=%d on=%d kload=%d reg_step=%d cls=%d attach=%d reg=%d calls=%d level=%d\n",
           (int)tb710fu_backlight_status[0], (int)tb710fu_backlight_status[1], (int)tb710fu_backlight_status[2],
           (int)tb710fu_backlight_status[3], (int)tb710fu_backlight_status[4], (int)tb710fu_backlight_status[5],
           (int)tb710fu_backlight_status[6], (int)tb710fu_backlight_status[7], (int)tb710fu_backlight_status[8]);
    if (native_legacy_swap_rejected_count) {
        printf("TB710FU LEGACY reject: reason=%u class=%s surf=%llux%llu fmt=%llx planes=%llu stride=%llu alloc=%llu bytes=%llu "
               "dims=%ux%u rect0=%u,%u,%u,%u rect1=%u,%u,%u,%u masks=%x/%x/%x opts=%x/%x/%x surfaces=%llx/%llx/%llx/%llx\n",
               (unsigned)native_legacy_rej_reason, native_legacy_rej_class,
               (unsigned long long)native_legacy_rej_surface[0], (unsigned long long)native_legacy_rej_surface[1],
               (unsigned long long)native_legacy_rej_surface[2], (unsigned long long)native_legacy_rej_surface[3],
               (unsigned long long)native_legacy_rej_surface[4], (unsigned long long)native_legacy_rej_surface[5],
               (unsigned long long)native_legacy_rej_surface[6],
               (unsigned)native_legacy_rej_size[0], (unsigned)native_legacy_rej_size[1],
               (unsigned)native_legacy_rej_rects[0][0], (unsigned)native_legacy_rej_rects[0][1],
               (unsigned)native_legacy_rej_rects[0][2], (unsigned)native_legacy_rej_rects[0][3],
               (unsigned)native_legacy_rej_rects[1][0], (unsigned)native_legacy_rej_rects[1][1],
               (unsigned)native_legacy_rej_rects[1][2], (unsigned)native_legacy_rej_rects[1][3],
               (unsigned)native_legacy_rej_state[0], (unsigned)native_legacy_rej_state[1],
               (unsigned)native_legacy_rej_state[2],
               (unsigned)native_legacy_rej_options[0], (unsigned)native_legacy_rej_options[1],
               (unsigned)native_legacy_rej_options[2],
               (unsigned long long)native_legacy_rej_surfaces[0], (unsigned long long)native_legacy_rej_surfaces[1],
               (unsigned long long)native_legacy_rej_surfaces[2], (unsigned long long)native_legacy_rej_surfaces[3]);
    }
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
