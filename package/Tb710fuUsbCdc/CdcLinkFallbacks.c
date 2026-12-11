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
 * Every symbol here is defined weak on purpose: if the real provider is linked
 * in (GopDisplay, A750, Power, ADSP, Audio, Input, WiFi, BT, Macos27Services,
 * ShengUfs), the linker prefers that strong definition and this file changes
 * nothing. When the provider is absent, the weak definition keeps the address
 * non-null, so the `if (fn)` test passes and a no-op (or a failure return) runs
 * instead of the call being skipped. Both outcomes are the intended
 * "component not present" behaviour:
 *
 *   - void hooks report nothing;
 *   - bool/int hooks report failure so the caller takes its error path;
 *   - pointer hooks return NULL, which every caller already checks;
 *   - armcpu_stats_row reports zero rows, i.e. "no statistics".
 *
 * Parameters are voided explicitly: this archive is compiled with
 * -Wall -Wextra -Werror from the real XNU compile record.
 */

#include <IOKit/IOLib.h>
#include <stdbool.h>
#include <stdint.h>

/* ---- statistics / process helpers (shell commands) ---- */

__attribute__((weak)) unsigned
armcpu_stats_row(unsigned index, char *row, unsigned size)
{
	(void)index;
	(void)row;
	(void)size;
	return 0;                       /* no rows */
}

__attribute__((weak)) void
tb710fu_dump_procs(void)
{
}

__attribute__((weak)) void
tb710fu_ioreg_dump(const char *filter)
{
	(void)filter;
}

/* ---- display / GPU bring-up ---- */

__attribute__((weak)) void
native_tb710fu_gop_display_start(void)
{
}

__attribute__((weak)) void
tb710fu_gop_display_report(void)
{
}

__attribute__((weak)) void
tb710fu_a750_start(void)
{
}

__attribute__((weak)) void
tb710fu_a750_report(void)
{
}

/* ---- panel backlight ---- */

__attribute__((weak)) bool
tb710fu_backlight_power(bool on)
{
	(void)on;
	return false;                   /* cannot switch: no panel driver */
}

__attribute__((weak)) int
tb710fu_backlight_set_level(uint32_t level)
{
	(void)level;
	return -1;                      /* not supported */
}

__attribute__((weak)) void
tb710fu_backlight_report(void)
{
}

/* ---- board power / thermal ---- */

__attribute__((weak)) void
tb710fu_battery_report(void)
{
}

__attribute__((weak)) void
tb710fu_cpufreq_report(void)
{
}

/* ---- RPMH (mailbox) ---- */

__attribute__((weak)) uint32_t
tb710fu_rpmh_irq_update(uintptr_t cookie, uint32_t index, uint32_t value)
{
	(void)cookie;
	(void)index;
	(void)value;
	return 0;                       /* no pending clock request */
}

__attribute__((weak)) IOLock *
tb710fu_rpmh_tcs2_lock(void)
{
	return NULL;                    /* caller keeps its own lock */
}

/* ---- input ---- */

__attribute__((weak)) void
tb710fu_input_report(void)
{
}

__attribute__((weak)) void
tb710fu_input_type(const char *text)
{
	(void)text;
}

/* ---- audio / ADSP ---- */

__attribute__((weak)) void
tb710fu_audio_report(void)
{
}

__attribute__((weak)) void
tb710fu_adsp_report(void)
{
}

/* ---- wireless ---- */

__attribute__((weak)) void
tb710fu_wifi_cdc_command(const char *arg)
{
	(void)arg;
}

/* ---- shell file helpers ---- */

__attribute__((weak)) int
tb710fu_shell_cat(const char *path)
{
	(void)path;
	return -1;
}

__attribute__((weak)) int
tb710fu_shell_ls(const char *path)
{
	(void)path;
	return -1;
}

__attribute__((weak)) int
tb710fu_shell_stat(const char *path)
{
	(void)path;
	return -1;
}

__attribute__((weak)) int
tb710fu_shell_tail(const char *args)
{
	(void)args;
	return -1;
}

__attribute__((weak)) int
tb710fu_shell_threads(const char *args)
{
	(void)args;
	return -1;
}

/* ---- display frame command / SMMU inspection ---- */

__attribute__((weak)) void
tb710fu_gop_frame_command(const char *arg, void (*emit)(const char *, size_t))
{
	(void)arg;
	(void)emit;
}

__attribute__((weak)) void
tb710fu_iris_inspect_smmu(uintptr_t base, void (*log)(const char *, ...))
{
	(void)base;
	(void)log;
}

/* ---- storage state published by the UFS stack ---- */

/* NativeUfs.cpp declares both extern "C" and only ever writes/reads them; the
 * defining unit is not part of this build, so keep them at "no fault". */
__attribute__((weak)) volatile uint32_t native_ufs_dpu_state = 0;
__attribute__((weak)) volatile uint32_t native_ufs_dpu_smmu[24] = { 0 };
