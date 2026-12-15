// SPDX-License-Identifier: BSD-2-Clause-Patent
// TB710FU iPadOS 27 link defaults for diagnostics that are not built in.
//
// These are the framework's weak-default policy applied per symbol, without
// pulling a whole diagnostic source's headers into a generated file: a weak
// zero/absent value is used only when the owning component is not linked, and
// the component's strong definition wins when it is. No boot-critical path is
// replaced here; the real drivers are in the tb710fu-* archives.
#include <IOKit/IOLib.h>
#include <IOKit/IOService.h>
#include <IOKit/IOPlatformExpert.h>
#include <stdint.h>
#include <stddef.h>

#define WEAK __attribute__((weak, visibility("hidden")))

struct cpufreq_rec;

extern "C" {
extern void native_legacy_display_probe(void);
extern void native_legacy_display_late_probe(void);

WEAK volatile uint32_t native_aes_fairplay_key_uses;
WEAK volatile uint32_t native_aes_kat_status;
WEAK volatile uint32_t native_aes_last_unsupported_selector;
WEAK volatile uint32_t native_aes_nonce_key_uses;
WEAK volatile uint32_t native_aes_registered;
WEAK volatile uint32_t native_aes_unsupported_key;
WEAK volatile uint32_t native_vmm_hide_hits;
WEAK volatile uint32_t native_cpufreq_count;
WEAK struct cpufreq_rec *native_cpufreq_ring;
WEAK volatile uint32_t native_touch_report_count;
WEAK volatile uint64_t *native_touch_report_ring;
WEAK volatile uint32_t native_ufs_irq_mode;
WEAK volatile uint32_t native_ufs_list_mode;
WEAK volatile uint64_t native_ufs_irqs;
WEAK volatile uint64_t native_ufs_irq_sleeps;
WEAK uint64_t sheng_sb_wait_tid;

WEAK int native_ufs_dme_get(uint32_t, uint32_t, uint32_t *) { return -1; }
WEAK void native_ufs_set_spin(uint32_t) {}
WEAK void native_ufs_set_zero_copy(int) {}
WEAK int native_ufs_store_write_cached(uint64_t, uint32_t, const void *) { return -1; }
WEAK const void *sheng_touch_trace_freeze(uint32_t *total) { if (total) *total = 0; return 0; }

WEAK int (*sheng_pmu_fixup)(void *);
WEAK void (*sheng_sb_wait_hook)(unsigned, uint64_t, unsigned, int, uint32_t);
WEAK void (*sheng_unnest_hook)(uint64_t, uint64_t);
WEAK void (*sheng_user_exit_hook)(int, int, uint32_t, uint64_t, const char *, const char *);
WEAK void (*sheng_user_fault_hook)(int, const int64_t *, unsigned);
WEAK void (*arm64_platform_sleep_hook)(int);

WEAK unsigned native_legacy_request_layout[6] = {17, 81, 984, 996, 1008, 2944};

WEAK int iokit_physical_descriptor_close_notify(void *, void (*)(void *), void *) { return -1; }
WEAK bool ml_static_mfree_prepare(uintptr_t, size_t) { return false; }
WEAK unsigned int __llvm_profile_get_size_for_buffer_internal(void) { return 0; }
WEAK int __llvm_profile_write_buffer_internal(char *) { return 0; }

extern "C" int OSKextLoadKextWithIdentifier(const char *identifier);

/* Gate D2: symbols the A750 archive weak-imports until its owning code is
 * present. Weak defaults keep the XNU static link/prelink import table clean;
 * a later strong definition (pmap patch / input archive) wins. */
WEAK unsigned int native_pmap_user_mappings(uint32_t ppnum, void **first_pmap,
                                            uint64_t *first_va, char *first_name)
{
    (void)ppnum;
    if (first_pmap) *first_pmap = nullptr;
    if (first_va) *first_va = 0;
    if (first_name) first_name[0] = 0;
    return 0;
}
WEAK void sheng_sched_note_gpu_client_thread(void) {}
WEAK uint64_t tb710fu_touch_last_mach(void) { return 0; }

WEAK void native_tb710fu_gop_display_start(void)
{
    // Gate D bring-up on CDC-only boards: the bsd_init offline probe runs
    // before the DWC3 CDC worker enumerates, so a display fault there leaves no
    // console. CdcXnu's display thread calls this only after the CDC port is
    // live (or after its 8 s fallback / post-root settle deadline); run the
    // legacy probe and the late attach/start here so every step is visible on
    // the CDC console and msgbuf.
    //
    // The original prelinked IOMobileFramebufferLegacy class has its gMetaClass
    // memory mapped by the fileset, but its C++ constructors only run when the
    // owning kext is loaded. Without this call OSMetaClass::addInstance()
    // recursed into the uninitialized base metaclass during doServiceMatch()
    // and panicked at reserved->instances (x0 = gMetaClass, p112).
    printf("TB710FU GopDisplay: loading IOMobileGraphicsFamily\n");
    int loadStatus = OSKextLoadKextWithIdentifier("com.apple.iokit.IOMobileGraphicsFamily");
    printf("TB710FU GopDisplay: IOMobileGraphicsFamily load=%d\n", loadStatus);
    printf("TB710FU GopDisplay: probe start\n");
    native_legacy_display_probe();
    printf("TB710FU GopDisplay: probe returned\n");
    native_legacy_display_late_probe();
    printf("TB710FU GopDisplay: late probe returned\n");
}

/* GopFramebuffer's NativeLegacyDisplay.cpp imports these strong from the
 * diagnostic trace package; without A750 (whose NativeAdrenoPublish.o owns the
 * real ones) an iPadOS display-only build needs weak no-op defaults. */
WEAK int native_gpu_trace_enabled(void) { return 0; }
WEAK void native_gpu_trace_record(uint32_t event, uint32_t pid,
                                  const uint64_t *values, uint32_t count)
{
    (void)event;
    (void)pid;
    (void)values;
    (void)count;
}
WEAK uint32_t native_gpu_trace_snapshot(void *out, uint32_t bytes)
{
    (void)out;
    (void)bytes;
    return 0;
}
}
