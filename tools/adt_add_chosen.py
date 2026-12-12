#!/usr/bin/env python3
"""Add macOS/iPadOS platform-identity strings to an ADT's /chosen node.

WHY THIS EXISTS

tools/check_adt_identity.py reports, on the shipped iPadOS ADT:

    [FAIL] /chosen has boot-uuid: MISSING
    [FAIL] /chosen has apfs-preboot-uuid: MISSING
    [FAIL] /chosen has chip-id: MISSING
    [FAIL] /chosen has unique-chip-id: MISSING

and concludes "this ADT is not a macOS device tree and the kernel would match no
platform expert". Without a platform-expert match, IOKit's IODeviceTreeAlloc ->
MakeReferenceTable never completes, which is exactly where this port stalls.

The macOS OS profile (profiles/os/macos-27.3-26C5035r/profile.toml) carries these
strings under ["adt"."chosen"."string"]; the iPadOS 27 profile does not. This
tool writes the same strings into an already-built ADT so the running kernel sees
them without a full `unixnu payload` rebuild (which needs macOS hdiutil).

The ADT is re-encoded through the packager's own schema helpers, so node order and
property encoding stay byte-identical to what the packager produces; a round-trip
check refuses to write anything the packer would not.

Usage:
    python3 tools/adt_add_chosen.py --adt kernel.macho.adt --out kernel.macho.adt \
        --set-string boot-uuid=84581E99-85BE-4957-AC53-2947E887B3E4 \
        --set-string apfs-preboot-uuid=84581E99-85BE-4957-AC53-2947E887B3E4
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import struct
import sys


def load_helpers(framework: pathlib.Path):
    """Import read_nodes from package_source_storage and enc_node from adt_set_defaults."""
    repo = pathlib.Path(__file__).resolve().parents[1]
    searched = [repo / 'tools', framework / 'tools', framework / 'scripts', repo, framework]
    for directory in searched:
        if (directory / 'package_source_storage.py').is_file():
            sys.path.insert(0, str(directory))
    if not any((d / 'package_source_storage.py').is_file() for d in searched):
        raise SystemExit('package_source_storage.py not found in: '
                         + ', '.join(str(d) for d in searched))
    for directory in searched:
        if directory.is_dir() and str(directory) not in sys.path:
            sys.path.append(str(directory))
    try:
        import package_source_storage as pss  # type: ignore
    except ImportError as exc:
        raise SystemExit(f'cannot import package_source_storage: {exc}')

    # enc_node + find_or_create_child live in adt_set_defaults.py next to us.
    here = pathlib.Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location('adt_set_defaults', here / 'adt_set_defaults.py')
    ads = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ads)  # type: ignore
    return pss, ads


def child_named(tree, name: str):
    _, children = tree
    for child in children:
        for key, value in child[0]:
            if key == 'name' and value.rstrip(b'\x00') == name.encode():
                return child
            break
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--adt', required=True, type=pathlib.Path)
    ap.add_argument('--out', required=True, type=pathlib.Path)
    ap.add_argument('--framework', type=pathlib.Path, default=None)
    ap.add_argument('--set-string', action='append', default=[], metavar='NAME=VALUE',
                    help='string property to write into /chosen (NUL-terminated); repeatable')
    ap.add_argument('--set-u32', action='append', default=[], metavar='NAME=VALUE',
                    help='u32 (little-endian) property to write into /chosen; repeatable')
    ap.add_argument('--set-u64', action='append', default=[], metavar='NAME=VALUE',
                    help='u64 (little-endian) property to write into /chosen; repeatable. '
                         'unique-chip-id must be exactly 8 bytes for generatePlatformUUID.')
    ap.add_argument('--set-hex', action='append', default=[], metavar='NAME=HEXBYTES',
                    help='raw property bytes from a hex string; repeatable')
    args = ap.parse_args()

    if not args.set_string and not args.set_u32:
        ap.error('nothing to do: pass --set-string or --set-u32')

    framework = args.framework or pathlib.Path(__file__).resolve().parents[1]
    pss, ads = load_helpers(framework)

    original = args.adt.read_bytes()
    tree = pss.read_nodes(original)
    if ads.enc_node(tree) != original:
        raise SystemExit('ADT did not round-trip through the schema helpers unchanged; refusing to edit')

    chosen = child_named(tree, 'chosen')
    if chosen is None:
        chosen = ads.find_or_create_child(tree, 'chosen')
        print('/chosen: created')

    props, _children = chosen
    existing = {key for key, _ in props}

    def put(key: str, value: bytes):
        if key in existing:
            for i, (k, _) in enumerate(props):
                if k == key:
                    props[i] = (k, value)
                    break
            print(f'/chosen {key}: replaced ({len(value)} B)')
        else:
            props.append((key, value))
            print(f'/chosen {key}: added ({len(value)} B)')

    for item in args.set_string:
        name, sep, text = item.partition('=')
        if not sep or not name:
            raise SystemExit(f'--set-string needs NAME=VALUE, got {item!r}')
        put(name, text.encode('utf-8') + b'\x00')
    for item in args.set_u32:
        name, sep, text = item.partition('=')
        if not sep or not name:
            raise SystemExit(f'--set-u32 needs NAME=VALUE, got {item!r}')
        put(name, struct.pack('<I', int(text, 0)))
    for item in args.set_u64:
        name, sep, text = item.partition('=')
        if not sep or not name:
            raise SystemExit(f'--set-u64 needs NAME=VALUE, got {item!r}')
        put(name, struct.pack('<Q', int(text, 0)))
    for item in args.set_hex:
        name, sep, text = item.partition('=')
        if not sep or not name:
            raise SystemExit(f'--set-hex needs NAME=HEX, got {item!r}')
        put(name, bytes.fromhex(text))

    encoded = ads.enc_node(tree)
    args.out.write_bytes(encoded)
    print(f'wrote {args.out} ({len(encoded)} B)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
