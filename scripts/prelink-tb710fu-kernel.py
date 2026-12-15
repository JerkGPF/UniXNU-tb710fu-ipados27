#!/usr/bin/env python3
"""Run the pinned XnuPrelink with TB710FU FairPlayIOKit + AppleCredentialManager roots.

Also binds the one reviewed ABI identity no automatic anchor reaches
(thread_get_kernel_stack, see REVIEWED below).

Origin-Commit: breezeczz/UniXNU-caihong@53670d21 (scripts/prelink_pad_kernel.py)
Upstream-Ref: UniXNU/UniXNU@main (profiles/os/macos-27.3-26C5035r/profile.toml)
"""
from pathlib import Path
import runpy
import sys
import types

EXTRA_ROOTS = (
    "com.apple.driver.AppleCredentialManager",
    "com.apple.driver.FairPlayIOKit",
    "!com.apple.driver.AppleSEPManager",
    "!com.apple.driver.IOSlaveProcessor",
)

tree = Path(__file__).resolve().parents[1]
kit = tree / "kits/XnuPrelink"
sys.path.insert(0, str(kit))

path = kit / "fileset_segmented.py"
source = path.read_text()

rebind_anchor = "        if native is None:\n            native = self.pairs.get(target)\n"
fairplay_interior = '''        if native is None:
            native = self.pairs.get(target)
        if native is None and self.owner(site) == 'com.apple.driver.FairPlayIOKit':
            # FairPlayIOKit's __DATA_CONST table holds two interior +4 pointers
            # into 8-byte vm_map_t globals (_ipc_kernel_map and _kernel_map).
            # Verify the base symbol name in both original and native kernels.
            base_native = self.pairs.get(target - 4)
            if base_native is not None:
                if not hasattr(self, '_tb_orig_syms'):
                    self._tb_orig_syms = self.old.symbols()
                    self._tb_native_syms = self.native.symbols()
                orig_names = set(self._tb_orig_syms.get(target - 4, ()))
                native_names = set(self._tb_native_syms.get(base_native, ()))
                if (orig_names & native_names) & {'_ipc_kernel_map', '_kernel_map'}:
                    native = base_native + 4
                    self.report['fairplay_interior_pointer_pairs'] = (
                        self.report.get('fairplay_interior_pointer_pairs', 0) + 1
                    )
'''

if source.count(rebind_anchor) != 1:
    raise SystemExit("Review the changed upstream XnuPrelink rebind anchor")

module = types.ModuleType("fileset_segmented")
module.__file__ = str(path)
sys.modules[module.__name__] = module
patched = source.replace(rebind_anchor, fairplay_interior, 1)
exec(compile(patched, str(path), "exec"), module.__dict__)

# A reviewed ABI identity the automatic anchors cannot reach.
#
# Every 24A446 kext that touches the kernel stack calls 0xfffffe000ad94128 (sandbox does
# it while exec'ing launchd, caller 0xfffffff00aa7bd74). In the pinned kernelcache that
# address is thread_get_kernel_stack: bti j; cbz x0,+8; ldr x0,[x0,#0x4f0]; ret, the only
# function of that shape, source osfmk/kern/thread.c "return th ? th->kernel_stack : 0".
# This build defines the same accessor (nm: _thread_get_kernel_stack) but its struct
# thread puts kernel_stack at 0xe8, so the instruction shape differs by the immediate and
# the matcher could not pair them; all 28 sites fell through to
# _unixnu_fileset_unmapped (kernel.json stubbed[], report of p89/p90). Listing the symbol
# in config/Private.exports does not help: DEVELOPMENT_ARM64 does not link with
# all-kpi.exp at all, and the function was in the kernel since p86 anyway.
#
# The binding is by name, so a rebuilt native kernel keeps it; the record is accepted only
# for this kernelcache and only if the original bytes still hash as reviewed.
REVIEWED = {
    'inputs': {
        'kernelcache_sha256': '38e6d9fa5f789b8228f4617ef4c6d2a3fd8ab564abdc9b62920f1db53fc1780a',
        'entry': 'com.apple.kernel',
    },
    'functions': [
        {
            'original': '0xfffffe000ad94128',
            'original_size': 16,
            'original_sha256': '486f0d0485670e933a6986389c215972ab15ae46a265bfa627f24f6f43ee3ab1',
            'native_symbol': '_thread_get_kernel_stack',
            'evidence': (
                'bti j; cbz x0,+8; ldr x0,[x0,#0x4f0]; ret, the unique accessor of that shape in the '
                '24A446 kernelcache: returns th->kernel_stack or 0 (osfmk/kern/thread.c:4299, the only '
                'source match). Referenced by AppleARMPlatform, AppleARMWatchdogTimer, AppleM2ScalerCSCDriver, '
                'AppleMobileFileIntegrity, ApplePMGR, FairPlayIOKit, IODARTFamily, apfs, IOAVFamily, '
                'IOCryptoAcceleratorFamily, IOGPUFamily, IOHDCPFamily, IOSurface, AppleImage4, Image4 and '
                'sandbox, which calls it at 0xfffffff00aa7bd74 while exec-ing /sbin/launchd (p89 UFS log). '
                'The native kernel defines _thread_get_kernel_stack with the same body at 0x4e8 because its '
                'struct thread carries fewer conditional fields, so shape pairing cannot bind the two; the '
                'name is the identity.'
            ),
        },
    ],
}

import fileset_match

_upstream_reviewed_records = fileset_match.Matcher.reviewed_records


def reviewed_records(self, inputs):
    yield from _upstream_reviewed_records(self, inputs)
    if all(REVIEWED['inputs'][key] == inputs[key] for key in REVIEWED['inputs']):
        yield REVIEWED


fileset_match.Matcher.reviewed_records = reviewed_records

# Inject upstream macOS 27.3 FairPlayIOKit + AppleCredentialManager roots
# (with AppleSEPManager / IOSlaveProcessor excluded) if not already present.
existing_roots = set()
argv = list(sys.argv)
for i in range(1, len(argv) - 1):
    if argv[i] == "--root":
        existing_roots.add(argv[i + 1])

insert_args = []
for root in EXTRA_ROOTS:
    if root not in existing_roots:
        insert_args.extend(["--root", root])

if insert_args:
    # Insert right before --output if present, otherwise append.
    if "--output" in argv:
        idx = argv.index("--output")
        argv[idx:idx] = insert_args
    else:
        argv.extend(insert_args)
    sys.argv = argv

runpy.run_path(str(kit / "emit_prelink.py"), run_name="__main__")
