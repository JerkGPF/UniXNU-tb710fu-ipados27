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

// NOT stubbed here: native_ram_block_gpu_addon.
//
// zzy-native-gpu-addon-mount.patch declares it weak_import for kern_exec.c and
// skips the mount when the pointer is null, which made it look like the provider
// was the absent GPU addon archive. It is not: the RamBlock component defines it
// (core drivers/RamBlock/NativeRamBlock.cpp:693) and RamBlock IS in this build's
// archive list, so a stub here is a duplicate symbol - the link said exactly
// that:
//
//   duplicate symbol '_native_ram_block_gpu_addon' in:
//       libShengSourceStorage.a[...](Tb710fuStorageFallbacks.o)
//       libShengSourceStorage.a[...](NativeRamBlock.late.o)
//
// General rule for this file: only stub what nothing else in the archive list
// provides. A stub for a symbol that IS provided fails loudly at link time, and
// a stub for one that is NOT provided is what keeps the link (and the
// chained-fixup import table) clean.

