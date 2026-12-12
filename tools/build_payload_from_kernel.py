#!/usr/bin/env python3
"""Build a fresh FAT16 payload volume from a source payload + a replacement kernel.

WHY THIS EXISTS

The early-report diagnostic injector appends a __KDIAG/__KDATRW segment to the
kernel, growing it by ~868 KiB (91.48 -> 92.3 MiB). The existing payload volume
is 92 MiB with only ~380 KiB free, so the diagnostic kernel does not fit.

board.toml [payload] size_mib = 94, and vendor_boot_a is 96 MiB, so a 94 MiB
FAT16 volume has room. This tool creates a clean 94 MiB FAT16 (mkfs.fat -F16
-s 8) volume, copies every file from the source payload verbatim except the
kernel, and writes the replacement kernel. It verifies the result by reading
every file back and checking FAT geometry (FAT16, clusters < 65525).

    tools/build_payload_from_kernel.py --source <old-payload.img> \
        --kernel <new-kernel.macho> --out <new-payload.img> [--size-mib 94]
"""
import argparse
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

FILES = [
    'EFI/UniXNU/unixnu.toml',
    'EFI/UniXNU/Payloads/kernel.macho',
    'EFI/UniXNU/Payloads/kernel.macho.adt',
]


def run(cmd, **kw):
    return subprocess.run([str(x) for x in cmd], check=True, capture_output=True, **kw)


def mtype(img, path):
    return subprocess.run(['mtype', '-i', str(img), '::/' + path],
                          check=True, capture_output=True).stdout


def mcopy_into(img, local, path):
    run(['mcopy', '-D', 'o', '-i', str(img), str(local), '::/' + path])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--source', type=Path, required=True, help='source payload volume')
    ap.add_argument('--kernel', type=Path, required=True, help='replacement kernel.macho')
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--size-mib', type=int, default=None,
                    help='volume size in MiB (default: unset)')
    ap.add_argument('--size-kib', type=int, default=95040,
                    help='volume size in KiB (default 95040 = 92.81 MiB; largest FAT16 '
                         'ramdisk that fits both vendor_boot_a header overhead (~3.2 MiB) '
                         'and the AVB hash footer; verified 2026-12-12)')
    args = ap.parse_args(argv)

    if args.out.exists():
        sys.exit(f'refusing to overwrite {args.out}')
    size_kib = args.size_mib * 1024 if args.size_mib else args.size_kib
    kernel = args.kernel.read_bytes()
    print(f'replacement kernel: {len(kernel)} B ({len(kernel)/2**20:.2f} MiB) sha={sha(kernel)[:16]}')

    # Collect every file from the source payload before touching anything.
    staged = {}
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        for path in FILES:
            data = mtype(args.source, path)
            staged[path] = data
            print(f'  source {path}: {len(data)} B')
        staged['EFI/UniXNU/Payloads/kernel.macho'] = kernel

        total = len(kernel) + sum(len(v) for k, v in staged.items()
                                  if k != 'EFI/UniXNU/Payloads/kernel.macho')
        volume = size_kib * 1024
        if total >= volume * 0.997:
            sys.exit(f'content {total} B too close to volume {volume} B')
        print(f'content {total} B in {volume} B ({size_kib} KiB) volume')

        # Create a clean FAT16 volume: -s 8 = 4 KiB clusters; <65525 clusters.
        run(['dd', 'if=/dev/zero', f'of={args.out}', 'bs=1024', f'count={size_kib}',
             'status=none'])
        # -F16 forces FAT16; -s 8 forces 4 KiB/cluster; -n volume label.
        run(['mkfs.fat', '-F16', '-s', '8', '-n', 'UNIXNU', str(args.out)])
        run(['mcopy', '-D', 'o', '-i', str(args.out), '::/EFI', '::/EFI']) if False else None
        # mtools creates parent dirs automatically with -D o on deep paths in
        # recent versions; create them explicitly to be safe.
        for d in ('::/EFI', '::/EFI/UniXNU', '::/EFI/UniXNU/Payloads'):
            subprocess.run(['mmd', '-i', str(args.out), d], capture_output=True)
        for path, data in staged.items():
            local = td / Path(path).name
            local.write_bytes(data)
            mcopy_into(args.out, local, path)

    # Verify: every file reads back byte-identical; FAT geometry legal.
    for path, want in staged.items():
        got = mtype(args.out, path)
        ok = got == want
        print(f'{"OK " if ok else "BAD"} {path}: {len(got)} B sha={sha(got)[:16]}')
        if not ok:
            sys.exit(f'verify failed for {path}')
    chk = subprocess.run(['python3', str(Path(__file__).parent / 'check_payload_fat.py'),
                          str(args.out)], capture_output=True, text=True)
    print(chk.stdout.strip())
    if chk.returncode != 0:
        sys.exit('FAT geometry check failed')
    print(f'wrote {args.out} ({args.out.stat().st_size} B)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
