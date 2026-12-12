#!/usr/bin/env python3
"""Rebuild the payload FAT with a size and cluster size that fit the partition.

WHY THIS EXISTS

`unixnu payload` writes the volume with fixed mformat flags (no cluster-size
control). At 92 MiB that volume cannot hold the 91.48 MiB prelinked kernel:

    unixnu: cannot populate the 92 MiB payload FAT volume; previous image
    retained: mcopy failed (1): Disk full

Measured on this host with the same kernel:

    92 MiB, default clusters  -> Disk full
    92 MiB, -c 64 (32 KiB)    -> fits
    93 MiB, default clusters  -> fits, but 93 MiB + 3.11 MiB of vendor_boot
                                 overhead (DTB + table + bootconfig + vbmeta)
                                 exceeds the 96 MiB partition

So the partition's real ceiling is a 92 MiB FAT, and it only works with 32 KiB
clusters, because the FAT itself (two copies at 4 bytes per cluster) plus the
root directory otherwise eats the ~540 KiB of headroom. The volume holds three
files here, so the larger cluster's slack costs nothing.

USAGE

    tools/repack-payload.py --image <payload.img> --out <smaller.img> \
        [--size-mib 92] [--cluster 64]

It extracts the existing volume with mcopy, rebuilds with mformat, copies the
tree back in the same order, then verifies that the file list and every file's
size are identical before it reports success.
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

VOLUME_LABEL = 'UNIXNU'
VOLUME_SERIAL = '53484e47'          # mformat -N


def run(argv, **kw):
    result = subprocess.run([str(a) for a in argv], capture_output=True, text=True, **kw)
    if result.returncode:
        sys.exit(f'{Path(str(argv[0])).name} failed ({result.returncode}):\n{result.stdout}\n{result.stderr}')
    return result.stdout


def listing(image):
    """Every entry under ::/ , files with their sizes."""
    out = run(['mdir', '-i', image, '-/b', '-a', '::'])
    entries = []
    for line in out.splitlines():
        line = line.strip()
        if line.startswith('::/'):
            entries.append(line)
    sizes = {}
    for path in entries:
        if path.endswith('/'):
            continue
        detail = run(['mdir', '-i', image, path[len('::/'):]])
        for row in detail.splitlines():
            parts = row.split()
            if len(parts) >= 4 and parts[0].lower().endswith(('.toml', '.macho', '.adt', '.data',
                                                             '.trustcache', '.vroot', '.gpuaddon',
                                                             '.img', '.plist')):
                try:
                    sizes[path] = int(parts[1])
                except (IndexError, ValueError):
                    pass
    return entries, sizes


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--image', type=Path, required=True, help='existing payload FAT')
    ap.add_argument('--out', type=Path, required=True, help='rebuilt FAT to write')
    ap.add_argument('--size-mib', type=int, required=True)
    ap.add_argument('--cluster', type=int, default=64,
                    help='cluster size in sectors (64 = 32 KiB); larger clusters shrink the FAT')
    ap.add_argument('--label', default=VOLUME_LABEL)
    args = ap.parse_args()

    for tool in ('mformat', 'mcopy', 'mdir'):
        if not shutil.which(tool):
            sys.exit(f'{tool} not found (mtools)')
    if not args.image.is_file():
        sys.exit(f'{args.image} not found')

    with tempfile.TemporaryDirectory(prefix='repack-payload-') as directory:
        work = Path(directory)
        stage = work / 'stage'
        stage.mkdir()
        # mcopy -s -m keeps the tree, -Q fewer seeks; names are all ASCII here.
        run(['mcopy', '-i', args.image, '-s', '-n', '-m', '-Q', '::/EFI', str(stage) + '/'])

        bytes_in = sum(p.stat().st_size for p in stage.rglob('*') if p.is_file())
        print(f'source volume holds {bytes_in / 2**20:.2f} MiB in '
              f'{sum(1 for p in stage.rglob("*") if p.is_file())} file(s)')

        candidate = work / 'candidate.img'
        sectors = args.size_mib * 2048
        run(['mformat', '-C', '-F', '-T', str(sectors), '-c', str(args.cluster),
             '-v', args.label[:11], '-N', VOLUME_SERIAL, '-i', candidate, '::'])
        run(['mcopy', '-i', candidate, '-s', '-Q', '-m', str(stage / 'EFI'), '::/'])

        # Verify by reading every file back out and comparing digests: a size
        # check alone would miss a truncated cluster chain, which is exactly the
        # failure mode a too-small FAT has.
        import hashlib
        check = work / 'check'
        check.mkdir()
        run(['mcopy', '-i', candidate, '-s', '-n', '-Q', '::/EFI', str(check) + '/'])
        problems = []
        for source in sorted((stage / 'EFI').rglob('*')):
            if not source.is_file():
                continue
            relative = source.relative_to(stage)
            copy = check / relative
            if not copy.is_file():
                problems.append(f'{relative}: missing from the rebuilt volume')
                continue
            want = hashlib.sha256(source.read_bytes()).hexdigest()
            got = hashlib.sha256(copy.read_bytes()).hexdigest()
            if want != got:
                problems.append(f'{relative}: digest differs')
        if problems:
            sys.exit('rebuilt volume does not match the source:\n  ' + '\n  '.join(problems))

        size = candidate.stat().st_size
        expected = args.size_mib * 2**20
        if size != expected:
            sys.exit(f'rebuilt volume is {size} B, expected {expected} B')
        args.out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(candidate, args.out)
        print(f'rebuilt {args.out}  {size / 2**20:.2f} MiB  cluster {args.cluster * 512 // 1024} KiB  '
              f'{len(got)} file(s) verified')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
