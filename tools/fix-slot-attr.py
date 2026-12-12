#!/usr/bin/env python3
"""Reset an Android GPT slot attribute so ABL will read the partition again.

Why this exists
---------------
On this board ABL honours the GPT partition-attribute byte at attr >> 48
(reference: companyProject/07_历史文档/M5-启动链路打通-2026-11-04.md §①).
"boot_a" carries 0x77 while bootable:

    bit7 = 0   bootable
    bit6 = 1   boot successful
    retry = 6  remaining attempts

After any failed boot ABL writes 0xF7 (bit7 = 1, "unbootable") and then **skips
the boot partition entirely**, dropping straight to fastboot. No image change
can help until bit7 is cleared: ABL does not even read the partition. The error
ABL surfaces in that state ("Load Error") is misleading — it is not a load
failure, it is "the GPT says do not boot".

So every flash-then-boot test needs this reset when the previous boot failed.

Usage
-----
    fix-slot-attr.py --read  out/gpt4/before.bin   # dump + report
    fix-slot-attr.py --patch before.bin --out fixed.bin [--partition boot_a] [--value 0x77]

`--read` and `--write` go through EDL (rs/ws) and therefore need the device in
9008; `--patch` works offline on a dumped image.
"""
import argparse
import struct
import sys
import zlib

SECTOR = 4096          # LUN4 logical sector on this board
HEADER_SIG = b'EFI PART'
ATTR_SHIFT = 48


def parse_gpt(image, base_lba):
    """Return (header_offset, entries_offset, count, esize) for one GPT copy.

    `image` holds whole sectors starting at LBA `base_lba`; a primary table has
    its header in sector 1 and its entries from sector 2, a backup table has the
    entries first and the header in the last sector of the dumped range.
    """
    # primary: header at sector 1
    hdr_off = SECTOR
    if image[hdr_off:hdr_off + 8] == HEADER_SIG:
        ent_lba, = struct.unpack_from('<Q', image, hdr_off + 72)
        count, esize = struct.unpack_from('<II', image, hdr_off + 80)
        return hdr_off, (ent_lba - base_lba) * SECTOR, count, esize
    # backup: header in the last sector of the dump
    for idx in range(len(image) // SECTOR - 1, -1, -1):
        off = idx * SECTOR
        if image[off:off + 8] == HEADER_SIG:
            ent_lba, = struct.unpack_from('<Q', image, off + 72)
            count, esize = struct.unpack_from('<II', image, off + 80)
            return off, (ent_lba - base_lba) * SECTOR, count, esize
    raise SystemExit('no GPT header in the image')


def find_entry(image, hdr_off, ent_off, count, esize, name):
    for i in range(count):
        off = ent_off + i * esize
        if image[off:off + 16] == b'\0' * 16:
            continue
        label = bytes(image[off + 56:off + 128]).decode('utf-16-le').rstrip('\x00')
        if label == name:
            return i, off
    raise SystemExit(f'partition {name} not found')


def reinterpret_header(image, hdr_off, ent_off, count, esize, hdr_lba, alt_lba):
    """Recompute the entries CRC and the header CRC after an attribute edit."""
    entries = bytes(image[ent_off:ent_off + count * esize])
    struct.pack_into('<I', image, hdr_off + 88, zlib.crc32(entries) & 0xffffffff)
    hsize, = struct.unpack_from('<I', image, hdr_off + 12)
    head = bytearray(image[hdr_off:hdr_off + hsize])
    head[16:20] = b'\0\0\0\0'
    struct.pack_into('<I', image, hdr_off + 16, zlib.crc32(bytes(head)) & 0xffffffff)
    # sanity: the CRCs we just wrote must verify
    h = bytes(image[hdr_off:hdr_off + hsize])
    check = bytearray(h)
    check[16:20] = b'\0\0\0\0'
    if zlib.crc32(check) & 0xffffffff != struct.unpack_from('<I', h, 16)[0]:
        raise SystemExit('header CRC self-check failed')
    if zlib.crc32(bytes(image[ent_off:ent_off + count * esize])) & 0xffffffff \
            != struct.unpack_from('<I', h, 88)[0]:
        raise SystemExit('entries CRC self-check failed')


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--patch', metavar='IMAGE', help='GPT copy to patch (offline)')
    ap.add_argument('--out', metavar='IMAGE', help='where to write the patched copy')
    ap.add_argument('--base-lba', type=lambda v: int(v, 0), required=False, default=0,
                    help='LBA of the first sector in IMAGE (0 for a primary dump, '
                         'the backup entries LBA for a backup dump)')
    ap.add_argument('--partition', default='boot_a')
    ap.add_argument('--value', type=lambda v: int(v, 0), default=0x77,
                    help='attribute byte to write at attr>>48 (default 0x77)')
    ap.add_argument('--report', action='store_true', help='print every entry attribute')
    args = ap.parse_args()

    if not (args.patch and args.out):
        raise SystemExit('--patch and --out are required')

    image = bytearray(open(args.patch, 'rb').read())
    hdr_off, ent_off, count, esize = parse_gpt(image, args.base_lba)
    if args.report:
        print(f'  {"index":>5} {"name":24} {"first":>12} {"last":>12}  attr')
    for i in range(count):
        off = ent_off + i * esize
        if image[off:off + 16] == b'\0' * 16:
            continue
        label = bytes(image[off + 56:off + 128]).decode('utf-16-le').rstrip('\x00')
        first, last = struct.unpack_from('<QQ', image, off + 32)
        attr, = struct.unpack_from('<Q', image, off + 48)
        if args.report:
            print(f'  {i:5} {label:24} {first:12} {last:12}  {attr:#018x} (attr>>48={attr >> ATTR_SHIFT:#04x})')

    idx, off = find_entry(image, hdr_off, ent_off, count, esize, args.partition)
    attr, = struct.unpack_from('<Q', image, off + 48)
    old_byte = attr >> ATTR_SHIFT
    new_attr = (attr & ~(0xff << ATTR_SHIFT)) | (args.value << ATTR_SHIFT)
    struct.pack_into('<Q', image, off + 48, new_attr)
    # the primary header sits at LBA1 with its backup at the last LBA, and vice
    # versa; keep MyLBA/AlternateLBA exactly as read so this works for either copy
    my_lba, = struct.unpack_from('<Q', image, hdr_off + 24)
    alt_lba, = struct.unpack_from('<Q', image, hdr_off + 32)
    reinterpret_header(image, hdr_off, ent_off, count, esize, my_lba, alt_lba)
    open(args.out, 'wb').write(image)
    print(f'  {args.partition}: attr>>48 {old_byte:#04x} -> {args.value:#04x}'
          f'  (bit7 {"clear" if not (args.value & 0x80) else "SET"})')
    print(f'  wrote {args.out} ({len(image)} B), CRCs recomputed and self-checked')
    return 0


if __name__ == '__main__':
    sys.exit(main())
