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

void tb710fu_gop_display_report(void)
{
    printf("TB710FU GOP: direct=%u/%u/%u swaps=%u/%u/%u fence=%u/%u copy=%u lat=%u/%uus reject=%u\n",
           native_legacy_direct[0], native_legacy_direct[1], native_legacy_direct[2],
           native_legacy_swapstat[0], native_legacy_swapstat[1], native_legacy_swapstat[2],
           native_legacy_swapstat[6], native_legacy_direct[9],
           native_legacy_swapstat[7], native_legacy_swapstat[13], native_legacy_swapstat[14],
           native_legacy_swapstat[3]);
}

void tb710fu_gop_frame_command(const char *arg, void (*emit)(const char *, size_t))
{
    (void)arg;
    if (emit) {
        static const char message[] = "TB710FU FRAME error reason=not-implemented-in-ipados-candidate\n";
        emit(message, sizeof(message) - 1);
    }
}
}
