/*
 * Weak fallbacks for the CDC transport's cross-archive imports.
 *
 * CdcXnu.c declares the console/shell/board hooks it can optionally drive with
 * __attribute__((weak_import)) and guards every call with `if (fn)`. That is
 * correct Mach-O, but the XNU kernel link refuses to leave a weak import
 * undefined (the same rule that forced Tb710fuStorageFallbacks.cpp for
 * ml_static_mfree_prepare), so the archive has to carry a definition for each
 * one even when the provider is not part of this build.
 *
 * Every symbol here is a STRONG definition on purpose. A weak definition solves
 * the link but breaks the prelinker: with -fixup_chains, lld records a weak
 * definition in the LC_DYLD_CHAINED_FIXUPS import table (it must, to allow a
 * strong definition to win at load time), and XnuPrelink's kc_image.fixups()
 * rejects any image whose import count is nonzero:

 *     ValueError: Chained fixup imports are not supported

 * That cost several rounds: nm -u reported zero undefined symbols while the
 * import table held 25 entries. Strong definitions leave the table empty.
 *
 * These are safe to define strongly because no other archive in this build
 * provides them - the GopDisplay / A750 / Power / ADSP / Audio / Input / WiFi /
 * BT / Macos27Services archives are all absent. If one is ever added, the link
 * will fail with a duplicate symbol and that stub must be dropped, which is
 * exactly the diagnostic we want.
 *
 * Semantics when the provider is absent: the address is non-null, so the `if
 * (fn)` test passes and a no-op (or a failure return) runs instead of the call
 * being skipped. That is the intended "component not present" behaviour:
 *
 *   - void hooks report nothing;
 *   - bool/int hooks report failure so the caller takes its error path;
 *   - pointer hooks return NULL, which every caller already checks;
 *
 * Parameters are voided explicitly: this archive is compiled with
 * -Wall -Wextra -Werror from the real XNU compile record.
 */

#include <IOKit/IOLib.h>
#include <IOKit/IOLocks.h>
#include <stdbool.h>
#include <stdint.h>

/* ---- statistics / process helpers (shell commands) ---- */

/* armcpu_stats_row is NOT stubbed here: core drivers/ArmCpu/ArmCpu.cpp:1404
 * already defines it, and a second definition would be a duplicate symbol. */

/* The CDC worker runs as a kernel thread, so the "ps" verb can walk the BSD
 * process table directly. Observation only: each pid is printed with its
 * parent, name, thread count and physical footprint. */
struct proc;
struct task;
extern struct proc *proc_find(int pid);
extern void proc_rele(struct proc *p);
extern int proc_ppid(struct proc *p);
extern int proc_name(int pid, char *buf, int size);
extern struct task *proc_task(struct proc *p);
extern int get_task_numacts(struct task *t);
extern uint64_t get_task_phys_footprint(struct task *t);
extern int printf(const char *format, ...);

void
tb710fu_dump_procs(void)
{
    unsigned count = 0;
    printf("TB710FU PS: begin\n");
    for (int pid = 1; pid <= 512; ++pid) {
        struct proc *p = proc_find(pid);
        if (p != 0) {
            char name[33] = { 0 };
            struct task *t;
            int threads;
            uint64_t footprint;
            proc_name(pid, name, (int)sizeof(name));
            t = proc_task(p);
            threads = t ? get_task_numacts(t) : -1;
            footprint = t ? get_task_phys_footprint(t) : 0;
            printf("TB710FU PS: pid=%d ppid=%d name=%s thr=%d fp=%llu\n",
                   pid, proc_ppid(p), name, threads, (unsigned long long)footprint);
            proc_rele(p);
            ++count;
        }
    }
    printf("TB710FU PS: end count=%u\n", count);
}

void
tb710fu_ioreg_dump(const char *filter)
{
	(void)filter;
}

/* ---- display / GPU bring-up ----
 *
 * native_tb710fu_gop_display_start, tb710fu_gop_display_report and
 * tb710fu_gop_frame_command come from the display archive
 * (libNativeLegacyDisplay.late.a: Tb710fuLinkDefaults.c /
 * Tb710fuGopDisplayReport.c). The A750 archive now owns tb710fu_a750_start,
 * tb710fu_a750_report, native_adreno_fences(_detail), surface_fence and the
 * display-watch hooks; do not stub any of them here or they collide with the
 * real strong definitions at kernel link.
 */

/* ---- probes the display driver calls for other subsystems ---- */

void
tb710fu_wifi_probe(void)
{
}

void
tb710fu_bluetooth_probe(void)
{
}

void
tb710fu_adsp_probe(void)
{
}

void
tb710fu_battery_start(void)
{
}

int
tb710fu_input_start(void)
{
	return 0;
}

int
boot_kthread_report_nth(const char *prefix, unsigned nth, char *name,
    unsigned name_size, char *out, unsigned size)
{
	(void)prefix;
	(void)nth;
	(void)name;
	(void)name_size;
	(void)out;
	(void)size;
	return 1;                       /* no matching kernel thread */
}

/* ---- panel backlight ---- */

bool
tb710fu_backlight_power(bool on)
{
	(void)on;
	return false;                   /* cannot switch: no panel driver */
}

int
tb710fu_backlight_set_level(uint32_t level)
{
	(void)level;
	return -1;                      /* not supported */
}

void
tb710fu_backlight_report(void)
{
}

/* ---- board power / thermal ---- */

void
tb710fu_battery_report(void)
{
}

void
tb710fu_cpufreq_report(void)
{
}

/* ---- RPMH (mailbox) ---- */

/*
 * Without the Power archive, CdcXnu still drives the APPS RSC itself. The
 * fallback has to behave like Tb710fuRpmhXnu.cpp: mask/unmask the RSC IRQ
 * enable bits with a read-modify-write and return the previous word (not
 * UINT32_MAX), and hand out a real IOLock for the shared TCS 2 slot. Returning
 * NULL here made cdc_tcs_lock() fail inside cdc_power_rails(), so the CDC
 * worker refused at "rpmh-vote" before touching DWC3 (p101-p104 no 1209:0001).
 */
uint32_t
tb710fu_rpmh_irq_update(uintptr_t address, uint32_t mask, uint32_t value)
{
	volatile uint32_t *irq = (volatile uint32_t *)address;
	const uint32_t before = *irq;
	if (before != UINT32_MAX) {
		*irq = (before & ~mask) | (value & mask);
		__asm__ volatile("dsb sy" ::: "memory");
	}
	return before;
}

IOLock *
tb710fu_rpmh_tcs2_lock(void)
{
	static IOLock *lock;
	IOLock *current = __atomic_load_n(&lock, __ATOMIC_ACQUIRE);
	if (current) {
		return current;
	}
	IOLock *created = IOLockAlloc();
	if (!created) {
		return NULL;
	}
	IOLock *expected = NULL;
	if (!__atomic_compare_exchange_n(&lock, &expected, created, false,
	    __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
		IOLockFree(created);
		return expected;
	}
	return created;
}

/* ---- input ---- */

void
tb710fu_input_report(void)
{
}

void
tb710fu_input_type(const char *text)
{
	(void)text;
}

/* ---- audio / ADSP ---- */

void
tb710fu_audio_report(void)
{
}

void
tb710fu_adsp_report(void)
{
}

/* ---- wireless ---- */

void
tb710fu_wifi_cdc_command(const char *arg)
{
	(void)arg;
}

/* ---- shell file helpers ---- */

int
tb710fu_shell_cat(const char *path)
{
	(void)path;
	return -1;
}

int
tb710fu_shell_ls(const char *path)
{
	(void)path;
	return -1;
}

int
tb710fu_shell_stat(const char *path)
{
	(void)path;
	return -1;
}

int
tb710fu_shell_tail(const char *args)
{
	(void)args;
	return -1;
}

int
tb710fu_shell_threads(const char *args)
{
	(void)args;
	return -1;
}

/* ---- display frame command / SMMU inspection ---- */

void
tb710fu_iris_inspect_smmu(uintptr_t base, void (*log)(const char *, ...))
{
	(void)base;
	(void)log;
}

/* ---- storage state published by the UFS stack ----
 *
 * NOT stubbed: native_ufs_dpu_state and native_ufs_dpu_smmu[24].
 *
 * NativeUfs.cpp:305-306 carries them as
 *
 *     extern "C" volatile uint32_t native_ufs_dpu_smmu[24];
 *     extern "C" volatile uint32_t native_ufs_dpu_state;
 *
 * and it is easy to read those as declarations, so I stubbed both here. They
 * are definitions: in C++ "extern \"C\"" is a linkage specification, not a
 * storage class, so a bare `extern "C" T x;` at namespace scope defines x. The
 * link proved it:
 *
 *     duplicate symbol '_native_ufs_dpu_state' in:
 *         libTb710fuCdcLog.a[...](CdcLinkFallbacks.o)
 *         libShengSourceStorage.a[...](NativeUfs.late.o)
 *
 * Rule for this file: stub only what no archive in the list defines. */

/*
 * Symbols the reference device repo's CdcXnu.c expects from its display
 * components, and the two boot-progress checkpoints our own tree references
 * from startup.o. Same rule as above: the kernel link refuses an undefined
 * import, so this archive carries a strong definition for each.
 */
#include <stddef.h>

void __attribute__((noinline)) tb710fu_cs1(void) { __asm__ volatile("" ::: "memory"); }
void __attribute__((noinline)) tb710fu_cs2(void) { __asm__ volatile("" ::: "memory"); }

/* Reference repo: no panel/iris provider in this build. The caller guards the
 * call with `if (fn)` and treats a nonzero/zero result as "no report", so a
 * failing stub keeps the transport path unchanged. */
int tb710fu_panel_switch_hz(unsigned targetHz)
{
	(void)targetHz;
	return -1;
}

unsigned tb710fu_iris33_report(char *dst, size_t size)
{
	if (dst && size) {
		dst[0] = 0;
	}
	return 0;
}
