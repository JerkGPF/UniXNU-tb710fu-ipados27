// TB710FU: fallbacks for weak imports that the iPadOS 27 kernel does not provide.
//
// XNU cannot leave a weak import undefined at link time, so every weak_import in
// the storage archive needs a definition. build-sheng-source-storage.py's
// weak_defaults() only generates zeros for BootLog.c; NativeRamBlock.cpp also
// declares one, guarded by a truthiness test that is exactly "does this kernel
// have the hook?":
//
//   bool ml_static_mfree_prepare(vm_offset_t, vm_size_t) __attribute__((weak_import));
//   if (ml_static_mfree_prepare && ...) ml_static_mfree_prepare(...)
//
// The hook comes from the macOS-only patches (memwired-kc-segment-release /
// payload-addon-release), which iPadOS 27 does not apply. Returning false is the
// documented "absent" behaviour: the loader pages are not handed back to the VM.
//
// Add further stubs here rather than editing core drivers; keep this file in the
// same archive so the RELEASE reference and the kernel see identical symbols.

#include <mach/vm_types.h>
#include <stdint.h>

extern "C" bool ml_static_mfree_prepare(vm_offset_t, vm_size_t)
{
	return false;
}

// kern_exec.c gets this from zzy-native-gpu-addon-mount.patch, which declares it
// weak_import and skips the whole mount when the pointer is null:
//
//   extern int native_ram_block_gpu_addon(const uint8_t **, uint64_t *)
//       __attribute__((weak_import));
//   if (!native_ram_block_gpu_addon || !native_ram_block_gpu_addon(&addon, &bytes)) return;
//
// The provider is the GPU addon archive; this build has none (ADRENO off), so the
// import stays unbound and the prelinker stops at "Chained fixup imports are not
// supported" before matching anything. Returning 0 is the caller's "no addon"
// branch. Strong, not weak: a weak definition lands in the chained-fixup
// import table, which the prelinker rejects.
extern "C" int
native_ram_block_gpu_addon(const uint8_t **data, uint64_t *bytes)
{
	(void)data;
	(void)bytes;
	return 0;
}

