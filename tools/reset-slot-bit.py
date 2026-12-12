#!/usr/bin/env python3
"""Clear a slot attribute bit in the live GPT over EDL (read, patch, write, verify).

Split out from fix-slot-attr.py, which only edits a dumped image: this wrapper
does the three EDL round trips and re-reads the table afterwards so a silent
write failure cannot pass as success.

On this board ABL marks boot_a unbootable (attr >> 48 = 0xF7) after any failed
boot and then refuses to read the partition, so this has to run before every
attempt that follows a failure.
"""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIXER = HERE / 'fix-slot-attr.py'


def run(cmd, tail=3):
    p = subprocess.run(cmd, capture_output=True, text=True, errors='replace')
    out = (p.stdout or '') + (p.stderr or '')
    if p.returncode != 0:
        raise SystemExit(f'command failed ({p.returncode}): {" ".join(map(str, cmd))}\n'
                         + '\n'.join(out.splitlines()[-tail:]))
    return out


def edl(binary, loader, *args):
    return run([str(binary), *map(str, args), f'--loader={loader}', '--memory=ufs'])


def dump(binary, loader, start, count, path):
    edl(binary, loader, 'rs', start, count, path)
    return Path(path)


def write(binary, loader, start, path):
    edl(binary, loader, 'ws', start, path)


def patch(src, dst, partition, value, base_lba):
    run([sys.executable, str(FIXER), '--patch', str(src), '--out', str(dst),
         '--partition', partition, '--value', hex(value), '--base-lba', str(base_lba)],
        tail=6)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--edl', required=True)
    ap.add_argument('--loader', required=True)
    ap.add_argument('--lun', type=int, required=True)
    ap.add_argument('--partition', default='boot_a')
    ap.add_argument('--value', type=lambda v: int(v, 0), default=0x77)
    ap.add_argument('--primary-sectors', type=int, default=6)
    ap.add_argument('--backup-lba', type=int, required=True)
    ap.add_argument('--backup-sectors', type=int, default=5)
    ap.add_argument('--base-lba', type=int, required=True,
                    help='LBA of the first sector in the backup dump')
    args = ap.parse_args()

    work = Path(tempfile.mkdtemp(prefix='slotbit-'))
    failed = []

    # ---- primary copy -------------------------------------------------------
    p_before = work / 'primary-before.bin'
    p_fixed = work / 'primary-fixed.bin'
    dump(args.edl, args.loader, 0, args.primary_sectors, p_before)
    patch(p_before, p_fixed, args.partition, args.value, 0)
    write(args.edl, args.loader, 0, p_fixed)
    p_after = dump(args.edl, args.loader, 0, args.primary_sectors, work / 'primary-after.bin')
    if p_after.read_bytes() != p_fixed.read_bytes():
        failed.append('primary readback differs')

    # ---- backup copy --------------------------------------------------------
    b_before = work / 'backup-before.bin'
    b_fixed = work / 'backup-fixed.bin'
    dump(args.edl, args.loader, args.backup_lba, args.backup_sectors, b_before)
    patch(b_before, b_fixed, args.partition, args.value, args.base_lba)
    write(args.edl, args.loader, args.backup_lba, b_fixed)
    b_after = dump(args.edl, args.loader, args.backup_lba, args.backup_sectors,
                   work / 'backup-after.bin')
    if b_after.read_bytes() != b_fixed.read_bytes():
        failed.append('backup readback differs')

    # ---- report -------------------------------------------------------------
    import struct
    for tag, path in (('primary', p_after), ('backup', b_after)):
        data = path.read_bytes()
        hdr = 4096 if data[4096:4104] == b'EFI PART' else (len(data) - 4096)
        ent_lba, = struct.unpack_from('<Q', data, hdr + 72)
        count, esize = struct.unpack_from('<II', data, hdr + 80)
        ent_off = (ent_lba - (0 if tag == 'primary' else args.base_lba)) * 4096
        for i in range(count):
            off = ent_off + i * esize
            if data[off:off + 16] == b'\0' * 16:
                continue
            label = data[off + 56:off + 128].decode('utf-16-le').rstrip('\x00')
            if label == args.partition:
                attr, = struct.unpack_from('<Q', data, off + 48)
                print(f'  {tag}: {label} attr>>48={attr >> 48:#04x} '
                      f'bit7={(attr >> 48) >> 7 & 1}')
                if (attr >> 48) >> 7 & 1:
                    failed.append(f'{tag} still has bit7 set')

    if failed:
        raise SystemExit('FAILED: ' + '; '.join(failed))
    print(f'  {args.partition}: bit7 clear in both GPT copies')
    return 0


if __name__ == '__main__':
    sys.exit(main())
