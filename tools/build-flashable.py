#!/usr/bin/env python3
"""Turn a built kernel into the three images slot A needs, in one command.

    ./tools/build-flashable.py --kernel <prelinked kernel.macho> \
        [--data-ramdisk data.dbr] [--ipsw FILE] [--out out/tb710fu-ipados27]

Steps, in order (each one aborts the whole run on failure, so a half-built
image set never reaches the flasher):

 1. `unixnu payload`        kernel + IPSW inputs -> out/.../payload/payload.img
 2. pack-payload-lzma.py    kernel.macho -> LZMA_ALONE, rebuild the 86 MiB FAT
 3. `unixnu vendor_boot`    stock header + stock dtb + our ramdisk -> vendor_boot.img
 4. avbtool add_hash_footer pads to the 96 MiB partition and signs
 5. avbtool make_vbmeta_image signs a vbmeta that covers only vendor_boot
 6. writes flash-plan.json for tools/edl-flash-ipados.py

Why each constraint exists (all measured, see 10-完整复盘-2026-12-11.md):

* 86 MiB payload: vendor_boot_a is 24576 x 4096 = 96 MiB, and the stock
  ramdisk/DTB/vbmeta/signature need the other ~10 MiB.
* The kernel must be LZMA'd: it is far larger raw, and core's `unixnu payload`
  never compresses. DarwinBoot decompresses it only with the 0002 firmware patch
  (ci_firmware.py build --lzma).
* `vendor_boot.build()` requires the stock image: it parses the stock header and
  DTB and only swaps the ramdisk.
* AVB: algorithm SHA256_RSA4096 and testkey_rsa4096, rollback index 0 (the stock
  vbmeta_a is 0, so this cannot trip the anti-rollback check), and NO chain
  descriptors. Chaining boot/recovery/vbmeta_system would force us to honour
  their rollback indexes 1736035200 / 1783209600 instead of 0.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
DEFAULT_CORE = PROJECT.parent / 'UniXNU'
DEFAULT_HYPEROS = PROJECT.parent / 'tb710fu-hyperos'
STOCK = PROJECT / '.local' / 'stock'

PARTITION_BYTES = 24576 * 4096          # vendor_boot_a, 96 MiB
PAYLOAD_MIB = 86                        # what fits after ramdisk/DTB/vbmeta/sig
VBMETA_PARTITION_BYTES = 16 * 4096      # vbmeta_a


def say(msg):
    print(f'== {msg}', flush=True)


def die(msg):
    sys.exit(f'build-flashable: {msg}')


def run(cmd, **kw):
    say(' '.join(str(c) for c in cmd))
    result = subprocess.run([str(c) for c in cmd], **kw)
    if result.returncode != 0:
        die(f'command failed with {result.returncode}: {" ".join(str(c) for c in cmd)}')


def sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--kernel', type=Path, required=True,
                    help='prelinked kernel Mach-O from the build')
    ap.add_argument('--data-ramdisk', type=Path,
                    help='Data seed (data.dbr) from the first prelink; required for a flashable image')
    ap.add_argument('--ipsw', type=Path, help='target IPSW (default: board.toml [ipsw])')
    ap.add_argument('--stock', type=Path, default=STOCK / 'vendor_boot_a.bin',
                    help='stock vendor_boot used as the layout template')
    ap.add_argument('--core', type=Path, default=DEFAULT_CORE, help='UniXNU core checkout')
    ap.add_argument('--hyperos', type=Path, default=DEFAULT_HYPEROS, help='tb710fu-hyperos checkout')
    ap.add_argument('--out', type=Path, help='output directory (default: <project>/out/tb710fu-ipados27)')
    ap.add_argument('--os', default='27', help='OS profile for unixnu')
    args = ap.parse_args()

    out = (args.out or PROJECT / 'out' / 'tb710fu-ipados27').resolve()
    out.mkdir(parents=True, exist_ok=True)

    # ---- inputs -------------------------------------------------------
    kernel = args.kernel.expanduser().resolve()
    if not kernel.is_file():
        die(f'kernel not found: {kernel}')
    if not args.stock.is_file():
        die(f'stock vendor_boot not found: {args.stock}\n'
            'It cannot live in git (96 MiB); copy it out of the 9008 backup:\n'
            '  cp <backup>/vendor_boot_a.bin .local/stock/')
    avbtool = args.hyperos / 'tools' / 'avb' / 'avbtool.py'
    testkey = args.hyperos / 'tools' / 'avb' / 'testkey_rsa4096.pem'
    for p in (avbtool, testkey):
        if not p.is_file():
            die(f'missing signing asset: {p}')
    unixnu = args.core / 'unixnu'
    if not unixnu.is_file():
        die(f'unixnu not found: {unixnu}')

    say(f'kernel {kernel} ({kernel.stat().st_size / 2**20:.2f} MiB, sha256 {sha256(kernel)[:16]}…)')

    # ---- 1. payload ---------------------------------------------------
    payload_cmd = [sys.executable, unixnu, 'payload', '-D', PROJECT, '--os', args.os,
                   '--kernel', kernel]
    if args.data_ramdisk:
        seed = args.data_ramdisk.expanduser().resolve()
        if not seed.is_file():
            die(f'Data seed not found: {seed}')
        payload_cmd += ['--data-ramdisk', seed]
    else:
        say('no --data-ramdisk: the payload will not carry a Data seed '
            '(fine for a pipeline test, NOT flashable to a device that needs Data)')
    if args.ipsw:
        payload_cmd += ['--ipsw', args.ipsw.expanduser().resolve()]
    run(payload_cmd, cwd=args.core)

    work = args.core / 'out' / 'tb710fu' / 'ipados-27.0.1-24A446' / 'tb710fu_ipados27'
    payload = work / 'payload' / 'payload.img'
    if not payload.is_file():
        die(f'unixnu payload did not produce {payload}')
    say(f'payload {payload.stat().st_size / 2**20:.2f} MiB')

    # ---- 2. compress the kernel inside the FAT ------------------------
    run([sys.executable, HERE / 'pack-payload-lzma.py', '--work', work,
         '--size-mib', str(PAYLOAD_MIB), '--label', 'UNIXNU'], cwd=PROJECT)
    if payload.stat().st_size != PAYLOAD_MIB * 2**20:
        die(f'payload is {payload.stat().st_size} B, expected {PAYLOAD_MIB} MiB')

    # ---- 3. vendor_boot ----------------------------------------------
    vendor_raw = out / 'vendor_boot.img'
    run([sys.executable, unixnu, 'vendor_boot', '-D', PROJECT, '--os', args.os,
         '--stock', args.stock.expanduser().resolve(),
         '--ramdisk', payload, '-o', vendor_raw], cwd=args.core)

    # ---- 4. sign vendor_boot into the full partition size -------------
    vendor_signed = out / 'vendor_boot.signed.img'
    shutil.copy2(vendor_raw, vendor_signed)
    run([sys.executable, avbtool, 'add_hash_footer',
         '--image', vendor_signed,
         '--partition_name', 'vendor_boot',
         '--partition_size', PARTITION_BYTES,
         '--key', testkey,
         '--algorithm', 'SHA256_RSA4096',
         '--hash_algorithm', 'sha256',
         '--rollback_index', '0'])
    if vendor_signed.stat().st_size != PARTITION_BYTES:
        die(f'signed vendor_boot is {vendor_signed.stat().st_size} B, '
            f'partition is {PARTITION_BYTES} B')

    # ---- 5. vbmeta covering only vendor_boot --------------------------
    vbmeta = out / 'vbmeta.img'
    run([sys.executable, avbtool, 'make_vbmeta_image',
         '--output', vbmeta,
         '--key', testkey,
         '--algorithm', 'SHA256_RSA4096',
         '--rollback_index', '0',
         '--flags', '0',
         '--include_descriptors_from_image', vendor_signed,
         '--padding_size', '4096'])
    if vbmeta.stat().st_size > VBMETA_PARTITION_BYTES:
        die(f'vbmeta is {vbmeta.stat().st_size} B, partition is {VBMETA_PARTITION_BYTES} B')

    # ---- 6. flash plan ------------------------------------------------
    # abl replaces the bootloader itself: the stock 495 ABL verifies with Lenovo's
    # key only, so a testkey-signed vbmeta is rejected until this one is in place.
    abl = (PROJECT.parent / 'UniXNU-tb710fu-iPadOS' / 'work' / 'abl' / 'abl.img').resolve()
    if not abl.is_file():
        die(f'pinned ABL not found: {abl}\n'
            'It is the CN ZUI 17.0.04.279 ABL (sha256 6cfa16e6...), the only one that '
            'trusts the AOSP test key on this board.')
    plan = {
        'slot': 'a',
        '_comment': [
            'Generated by tools/build-flashable.py. Order matters: abl first, then',
            'vbmeta, then vendor_boot, all inside one 9008 session.',
            'Rollback: write .local/stock/{abl_a,vbmeta_a,vendor_boot_a}.bin back.',
        ],
        'images': [
            {'partition': 'abl_a', 'image': str(abl)},
            {'partition': 'vbmeta_a', 'image': str(vbmeta)},
            {'partition': 'vendor_boot_a', 'image': str(vendor_signed)},
        ],
    }
    plan_path = out / 'flash-plan.json'
    plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + '\n')

    report = {
        'kernel': {'path': str(kernel), 'bytes': kernel.stat().st_size, 'sha256': sha256(kernel)},
        'payload': {'path': str(payload), 'bytes': payload.stat().st_size, 'sha256': sha256(payload)},
        'vendor_boot': {'path': str(vendor_signed), 'bytes': vendor_signed.stat().st_size,
                        'sha256': sha256(vendor_signed), 'partition_bytes': PARTITION_BYTES},
        'vbmeta': {'path': str(vbmeta), 'bytes': vbmeta.stat().st_size, 'sha256': sha256(vbmeta)},
        'flash_plan': str(plan_path),
        'data_seed': str(args.data_ramdisk) if args.data_ramdisk else None,
    }
    (out / 'build-flashable.json').write_text(json.dumps(report, indent=2) + '\n')

    say('done')
    for name in ('payload', 'vendor_boot', 'vbmeta'):
        r = report[name]
        print(f'  {name:12} {r["bytes"]/2**20:7.2f} MiB  {r["sha256"][:16]}…  {r["path"]}')
    print(f'  flash plan   {plan_path}')
    print('\nNext: tools/edl-flash-ipados.py --plan ' + str(plan_path) + ' --dry-run')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
