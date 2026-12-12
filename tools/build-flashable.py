#!/usr/bin/env python3
"""Turn a built kernel into the four images slot A needs, in one command.

    ./tools/build-flashable.py --kernel <prelinked kernel.macho> \
        [--data-ramdisk data.dbr] [--ipsw FILE] [--out out/tb710fu-ipados27]

Steps, in order. Each aborts the whole run on failure, so a half-built image set
never reaches the flasher:

 1. `unixnu payload`     kernel + IPSW inputs -> out/.../payload/payload.img
                         (an 86 MiB FAT; if the files do not fit, retried with the
                         kernel LZMA'd by pack-payload-lzma.py)
 2. `unixnu vendor_boot` stock header + stock DTB + our payload -> raw vendor_boot
 3. avbtool add_hash_footer --algorithm NONE pads it to the 96 MiB partition
 4. boot: the firmware image that runs DarwinBoot and loads this payload
 5. vbmeta: the stock descriptor set with two entries replaced, re-signed
 6. flash-plan.json for tools/edl-flash-ipados.py

WHY IT LOOKS LIKE THIS (each point cost a round to learn)

* **boot is not optional.** On this board the `boot` partition holds the UEFI
  firmware (DarwinBoot + UFS stack), and `vendor_boot` holds the FAT volume that
  firmware mounts. Flashing only vendor_boot leaves Android's kernel in boot and
  the tablet simply starts Android. The reference flashing notes say it plainly:
  `fastboot flash boot_b tb710fu-boot-uefi-ufs.signed.img`.
  Building that firmware needs the edk2/uefi-sheng trees, which this repo does
  not carry, so the default is to reuse the already-flashed testkey-signed image
  from the previous port (--boot). Override it whenever a real firmware build
  exists.

* **vendor_boot's own footer is unsigned** (--algorithm NONE). The stock
  vendor_boot footer is NONE as well, and what actually authenticates the volume
  is the hash descriptor inside the testkey-signed vbmeta. Signing vendor_boot
  with a key instead would add an authenticated vbmeta of its own, which the
  stock descriptor set does not chain to.

* **vbmeta is the stock vbmeta with two descriptors replaced**, not a minimal
  fresh one. The stock set carries 23 descriptors: chain entries for boot /
  recovery / vbmeta_system, hash trees for super, properties. Dropping them
  means ABL stops finding a chain for a partition it still verifies. So: keep
  everything, swap the boot chain's key to testkey (same rollback location 3),
  and swap the vendor_boot hash digest for ours. Rollback index, flags and
  release string stay exactly as stock (rollback 0 on this unit, so the
  anti-rollback counter cannot trip).

* 86 MiB payload: vendor_boot_a is 24576 x 4096 = 96 MiB, and the stock
  ramdisk/DTB/signature need the other ~10 MiB.
"""
import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
DEFAULT_CORE = PROJECT.parent / 'UniXNU'
DEFAULT_HYPEROS = PROJECT.parent / 'tb710fu-hyperos'
DEFAULT_PREVIOUS = PROJECT.parent / 'UniXNU-tb710fu-iPadOS'
STOCK = PROJECT / '.local' / 'stock'

PARTITION_BYTES = 100663296            # boot and vendor_boot, 24576 x 4096
VBMETA_PARTITION_BYTES = 65536         # vbmeta_a, 16 x 4096


def payload_mib():
    """The FAT size the payload step will use: board.toml [payload] size_mib.

    It was hardcoded to 86 (the macOS baseline's number). The real value is a
    property of this board's board.toml, and for the first-light image it has to
    be 94 because the prelinked kernel alone is 91.48 MiB.
    """
    import tomllib
    board = tomllib.loads((PROJECT / 'board.toml').read_text())
    return int(board['payload']['size_mib'])
ABL_BYTES = 1 << 20
TESTKEY_SHA1 = '2597c218aae470a130f61162feaae70afd97f011'


def say(msg):
    print(f'== {msg}', flush=True)


def die(msg):
    sys.exit(f'build-flashable: {msg}')


def run(cmd, **kw):
    say(' '.join(str(c) for c in cmd))
    result = subprocess.run([str(c) for c in cmd], **kw)
    if result.returncode != 0:
        die(f'command failed with {result.returncode}: {" ".join(str(c) for c in cmd)}')
    return result


def sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def info(image, avbtool):
    return run([sys.executable, avbtool, 'info_image', '--image', image],
               capture_output=True, text=True).stdout


def footer_original_size(image):
    import struct
    data = Path(image).read_bytes()
    if data[-64:-60] != b'AVBf':
        die(f'{image} has no AVB footer')
    original, offset, size = struct.unpack_from('>QQQ', data, len(data) - 64 + 12)
    if original != offset or original + size > len(data):
        die(f'{image} footer layout is odd (original {original} offset {offset})')
    return original


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--kernel', type=Path, required=True,
                    help='prelinked kernel Mach-O from the build')
    ap.add_argument('--data-ramdisk', type=Path,
                    help='Data seed from prelink; without it the image is not flashable')
    ap.add_argument('--ipsw', type=Path, help='target IPSW (only if payload needs it)')
    ap.add_argument('--stock-vendor', type=Path, default=STOCK / 'vendor_boot_a.bin')
    ap.add_argument('--stock-vbmeta', type=Path, default=STOCK / 'vbmeta_a.bin')
    ap.add_argument('--stock-boot', type=Path, default=STOCK / 'boot_a.bin',
                    help='stock boot, read only for its rollback index and salt')
    ap.add_argument('--boot', type=Path,
                    default=DEFAULT_PREVIOUS / 'work/out/ipados27-g5-v28/boot.img',
                    help='testkey-signed boot image (UEFI/DarwinBoot) to flash')
    ap.add_argument('--abl', type=Path, default=DEFAULT_PREVIOUS / 'work/abl/abl.img')
    ap.add_argument('--payload', type=Path,
                    help='use this FAT volume instead of running `unixnu payload` '
                         '(e.g. one rebuilt by tools/repack-payload.py at a size that fits)')
    ap.add_argument('--compress', choices=('auto', 'never', 'always'), default='auto',
                    help='LZMA the kernel when the payload does not fit (auto), never, or always')
    ap.add_argument('--core', type=Path, default=DEFAULT_CORE)
    ap.add_argument('--hyperos', type=Path, default=DEFAULT_HYPEROS)
    ap.add_argument('--os', default='27')
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()

    out = (args.out or PROJECT / 'out' / 'tb710fu-ipados27').resolve()
    out.mkdir(parents=True, exist_ok=True)

    kernel = args.kernel.expanduser().resolve()
    for what, path in (('kernel', kernel), ('stock vendor_boot', args.stock_vendor),
                       ('stock vbmeta', args.stock_vbmeta), ('stock boot', args.stock_boot),
                       ('boot (UEFI) to flash', args.boot), ('abl', args.abl)):
        if not Path(path).is_file():
            die(f'{what} not found: {path}')
    if Path(args.abl).stat().st_size != ABL_BYTES:
        die('abl is not 1 MiB')

    avbtool = args.hyperos / 'tools' / 'avb' / 'avbtool.py'
    testkey = args.hyperos / 'tools' / 'avb' / 'testkey_rsa4096.pem'
    for p in (avbtool, testkey):
        if not p.is_file():
            die(f'missing signing asset: {p}')
    sys.path.insert(0, str(args.hyperos / 'tools'))
    from tb import avb  # noqa: E402

    unixnu = args.core / 'unixnu'
    if not unixnu.is_file():
        die(f'unixnu not found: {unixnu}')

    say(f'kernel {kernel} ({kernel.stat().st_size / 2**20:.2f} MiB)')

    # ---- 1. payload ----------------------------------------------------
    work = args.core / 'out' / 'tb710fu' / 'ipados-27.0.1-24A446' / 'tb710fu_ipados27'
    payload = work / 'payload' / 'payload.img'
    base = [sys.executable, unixnu, 'payload', '-D', PROJECT, '--os', args.os,
            '--kernel', kernel]
    if args.data_ramdisk:
        seed = args.data_ramdisk.expanduser().resolve()
        if not seed.is_file():
            die(f'Data seed not found: {seed}')
        base += ['--data-ramdisk', seed]
    else:
        say('no --data-ramdisk: the payload will not carry a Data seed '
            '(fine for a pipeline test, NOT flashable)')
    if args.ipsw:
        base += ['--ipsw', args.ipsw.expanduser().resolve()]

    mib = payload_mib()
    packer = [sys.executable, HERE / 'pack-payload-lzma.py', '--work', work,
              '--size-mib', str(mib), '--label', 'UNIXNU']

    compressed = False
    if args.payload:
        given = args.payload.expanduser().resolve()
        if not given.is_file():
            die(f'payload not found: {given}')
        work.mkdir(parents=True, exist_ok=True)
        payload.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(given, payload)
        say(f'payload supplied: {given} ({given.stat().st_size / 2**20:.2f} MiB)')
    elif args.compress == 'always':
        run(base, cwd=args.core)
        run(packer, cwd=PROJECT)
        compressed = True
    elif args.compress != 'always':
        attempt = subprocess.run([str(c) for c in base], cwd=str(args.core),
                                 capture_output=True, text=True)
        if attempt.returncode == 0:
            say('the files fit uncompressed')
        elif args.compress == 'never':
            sys.stdout.write(attempt.stdout[-3000:] + attempt.stderr[-3000:])
            die('payload does not fit and --compress=never')
        else:
            say('payload does not fit uncompressed -> retrying with the kernel LZMA\'d')
            sys.stdout.write(attempt.stdout[-2000:])
            run(packer, cwd=PROJECT)
            compressed = True

    if not payload.is_file():
        die(f'unixnu payload did not produce {payload}')
    if args.payload:
        # A supplied volume is sized by whoever built it; vendor_boot below is
        # the authoritative fit check against the 96 MiB partition.
        say(f'payload {payload.stat().st_size / 2**20:.2f} MiB (supplied)')
    elif payload.stat().st_size != mib * 2**20:
        die(f'payload is {payload.stat().st_size} B, expected {mib} MiB')
    say(f'payload {payload.stat().st_size / 2**20:.2f} MiB ({"LZMA kernel" if compressed else "raw kernel"})')

    # The firmware's EnhancedFatDxe rejects a FAT32 volume below 65,525
    # clusters; UniXNU then cannot mount the payload, finds no unixnu.toml and
    # falls back to its built-in menu ("no boot entry found" on the device).
    # This cost a full flash cycle on 2026-12-12 - make it an unconditional
    # gate so an unmountable volume can never reach the flasher again.
    sys.path.insert(0, str(HERE))
    from check_payload_fat import geometry as _fat_geometry
    _g = _fat_geometry(payload.read_bytes())
    say(f'payload FAT: {_g["kind"]} {_g["clusters"]} clusters ({_g["cluster_bytes"]} B/cluster)')
    if not _g["mountable"]:
        die(f'payload volume is NOT mountable by board firmware: {_g["reason"]}. '
            'Rebuild it as FAT16 (mkfs.fat -F16 -s 8) or a FAT32 with >=65525 clusters.')

    # ---- 2/3. vendor_boot: raw, then hash footer only -------------------
    vendor_raw = out / 'vendor_boot.raw.img'
    run([sys.executable, unixnu, 'vendor_boot', '-D', PROJECT, '--os', args.os,
         '--stock', args.stock_vendor.resolve(), '--ramdisk', payload, '-o', vendor_raw],
        cwd=args.core)

    vendor = out / 'vendor_boot.img'
    vendor.write_bytes(vendor_raw.read_bytes()[:footer_original_size(vendor_raw)])
    run([sys.executable, avbtool, 'add_hash_footer',
         '--image', vendor,
         '--partition_name', 'vendor_boot',
         '--partition_size', PARTITION_BYTES,
         '--hash_algorithm', 'sha256',
         '--algorithm', 'NONE'])
    if vendor.stat().st_size != PARTITION_BYTES:
        die(f'vendor_boot is {vendor.stat().st_size} B, partition is {PARTITION_BYTES} B')

    # ---- 4. boot: verify the firmware image is testkey-signed -----------
    boot = out / 'boot.img'
    shutil.copy2(args.boot, boot)
    boot_info = info(boot, avbtool)
    if TESTKEY_SHA1 not in boot_info:
        die('boot image is not signed with the AOSP test key:\n' + boot_info[:800])
    if boot.stat().st_size != PARTITION_BYTES:
        die(f'boot is {boot.stat().st_size} B, partition is {PARTITION_BYTES} B')

    stock_boot_info = info(args.stock_boot, avbtool)
    import re
    boot_rollback = int(re.search(r'Rollback Index:\s+(\d+)', stock_boot_info).group(1))
    say(f'stock boot rollback index {boot_rollback}; flashed boot is testkey-signed')

    # ---- 5. vbmeta: stock descriptors, two replaced, re-signed ----------
    stock_vb = avb.find_vbmeta(Path(args.stock_vbmeta).read_bytes())
    header = avb.parse_vbmeta(stock_vb)

    scratch = out / 'scratch'
    scratch.mkdir(exist_ok=True)
    pubkey = scratch / 'testkey.avbpubkey'
    run([sys.executable, avbtool, 'extract_public_key', '--key', testkey, '--output', pubkey])
    chain_image = scratch / 'chain_boot.vbmeta'
    run([sys.executable, avbtool, 'make_vbmeta_image', '--output', chain_image,
         '--algorithm', 'NONE', '--chain_partition', f'boot:3:{pubkey}'])
    chain = [d for d in avb.descriptor_list(avb.find_vbmeta(chain_image.read_bytes()))
             if d[0] == 4 and d[1] == 'boot']
    if len(chain) != 1:
        die('the generated boot chain descriptor is not unique')

    signed_vendor_vb = avb.find_vbmeta(vendor.read_bytes())
    vendor_desc = [d for d in avb.descriptor_list(signed_vendor_vb) if d[0] == 2 and d[1] == 'vendor_boot']
    if len(vendor_desc) != 1:
        die('the signed vendor_boot footer has no unique vendor_boot hash descriptor')

    merged, replaced = [], []
    for tag, name, raw in avb.descriptor_list(stock_vb):
        if tag == 4 and name == 'boot':
            merged.append(chain[0][2]); replaced.append('boot chain -> testkey:3')
        elif tag == 2 and name == 'vendor_boot':
            merged.append(vendor_desc[0][2]); replaced.append('vendor_boot hash -> ours')
        else:
            merged.append(raw)
    if len(replaced) != 2:
        die(f'expected to replace exactly 2 descriptors, replaced {replaced}')

    unsigned = scratch / 'vbmeta.unsigned'
    unsigned.write_bytes(avb.unsigned_vbmeta(stock_vb, merged))
    vbmeta = out / 'vbmeta.img'
    run([sys.executable, avbtool, 'make_vbmeta_image', '--output', vbmeta,
         '--key', testkey, '--algorithm', 'SHA256_RSA4096',
         '--rollback_index', str(header['rollback']),
         '--rollback_index_location', str(header['rollback_location']),
         '--flags', str(header['flags']),
         '--include_descriptors_from_image', unsigned])
    if vbmeta.stat().st_size > VBMETA_PARTITION_BYTES:
        die(f'vbmeta is {vbmeta.stat().st_size} B, partition is {VBMETA_PARTITION_BYTES} B')
    vbmeta.write_bytes(vbmeta.read_bytes().ljust(VBMETA_PARTITION_BYTES, b'\0'))

    # ---- 6. plan --------------------------------------------------------
    plan = {
        'slot': 'a',
        '_comment': [
            'Generated by tools/build-flashable.py.',
            'abl first: the stock 495 ABL verifies with Lenovo key only, so a',
            'testkey vbmeta is rejected until the 279 ABL is in place.',
            'vbmeta last: it is the commit point for boot and vendor_boot.',
            'Rollback: .local/stock/{abl_a,boot_a,vbmeta_a,vendor_boot_a}.bin',
            'must be written back together - a testkey ABL with a Lenovo vbmeta',
            'boots neither Android nor this kernel.',
        ],
        'images': [
            {'partition': 'abl_a', 'image': str(Path(args.abl).resolve())},
            {'partition': 'boot_a', 'image': str(boot)},
            {'partition': 'vendor_boot_a', 'image': str(vendor)},
            {'partition': 'vbmeta_a', 'image': str(vbmeta)},
        ],
    }
    plan_path = out / 'flash-plan.json'
    plan_path.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + '\n')

    report = {
        'kernel': {'path': str(kernel), 'bytes': kernel.stat().st_size, 'sha256': sha256(kernel)},
        'payload': {'path': str(payload), 'bytes': payload.stat().st_size,
                    'sha256': sha256(payload), 'kernel_compressed': compressed},
        'vendor_boot': {'path': str(vendor), 'bytes': vendor.stat().st_size, 'sha256': sha256(vendor)},
        'boot': {'path': str(boot), 'bytes': boot.stat().st_size, 'sha256': sha256(boot),
                 'source': str(args.boot)},
        'vbmeta': {'path': str(vbmeta), 'bytes': vbmeta.stat().st_size, 'sha256': sha256(vbmeta),
                   'replaced': replaced, 'rollback': header['rollback']},
        'flash_plan': str(plan_path),
        'data_seed': str(args.data_ramdisk) if args.data_ramdisk else None,
    }
    (out / 'build-flashable.json').write_text(json.dumps(report, indent=2) + '\n')

    say('done')
    for name in ('payload', 'vendor_boot', 'boot', 'vbmeta'):
        r = report[name]
        print(f'  {name:12} {r["bytes"] / 2**20:7.2f} MiB  {r["sha256"][:16]}…  {r["path"]}')
    print(f'  flash plan   {plan_path}  ({len(plan["images"])} partitions)')
    print('\nNext: tools/edl-flash-ipados.py --plan ' + str(plan_path) + ' --dry-run')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
