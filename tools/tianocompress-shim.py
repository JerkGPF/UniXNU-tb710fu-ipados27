#!/usr/bin/env python3
"""A TianoCompress-compatible shim, so `unixnu`'s UNXNFAT1 packer works here.

`scripts/unixnu/ramdisk.py` shells out to EDK2's BaseTools TianoCompress:

    TianoCompress -e --uefi -q -o <out> <in>     # compress
    TianoCompress -d --uefi -q -o <out> <in>     # decompress

This box has no EDK2 tree (no `uefi/`, no `edk2/`, no `refer/edk2`), so that
binary does not exist and the payload volume cannot be packed - which matters
because the prelinked kernel is 91.5 MiB and the unpacked FAT does not fit the
96 MiB vendor_boot partition. The previous port sidestepped it by packing the
whole volume (its 86 MiB FAT became 45.6 MiB of chunks), and DarwinBoot decodes
`UNXNFAT1` natively.

`EfiCompressor` (pip) exposes EDK2's own UEFI/Tiano codec as `UefiCompress` /
`UefiDecompress`, so this shim is a thin adapter. Install it as
`TianoCompress` somewhere on PATH:

    python3 -m pip install --user EfiCompressor
    install -m755 tools/tianocompress-shim.py ~/.local/bin/TianoCompress

Use the real BaseTools binary when an EDK2 tree is available; this exists to
make the packing step reachable without one.
"""
import argparse
import sys
from pathlib import Path

try:
    import EfiCompressor
except ImportError:  # pragma: no cover - message beats a traceback
    sys.exit('EfiCompressor is not installed: python3 -m pip install --user EfiCompressor')


def main():
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('-e', '--encode', action='store_true')
    ap.add_argument('-d', '--decode', action='store_true')
    ap.add_argument('--uefi', action='store_true')
    ap.add_argument('-q', '--quiet', action='store_true')
    ap.add_argument('--stdout', action='store_true')
    ap.add_argument('-o', '--output')
    ap.add_argument('input')
    args = ap.parse_args()

    if bool(args.encode) == bool(args.decode):
        sys.exit('pass exactly one of -e / -d')
    if not args.uefi:
        # The EFI11/Tiano difference lives in the block header, and this codec is
        # built for the UEFI variant; refuse rather than emit a mismatched stream.
        sys.exit('only --uefi is supported by this shim')

    data = Path(args.input).read_bytes()
    result = EfiCompressor.UefiCompress(data) if args.encode else EfiCompressor.UefiDecompress(data)
    if result is None:
        sys.exit(f'{"compress" if args.encode else "decompress"} failed')

    if args.stdout or not args.output:
        sys.stdout.buffer.write(result)
    else:
        Path(args.output).write_bytes(result)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
