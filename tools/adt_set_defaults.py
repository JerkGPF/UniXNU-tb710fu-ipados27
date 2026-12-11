#!/usr/bin/env python3
"""Set a property in the ADT's /defaults node.

XNU's PE_get_default() looks up a property under /defaults in the flattened device
tree, and several kernel behaviours are gated on properties it finds there rather
than on boot arguments. The one this tool exists for is "sleep-disabled":

    IOPMrootDomain.cpp: PE_get_default("sleep-disabled", &gSleepDisabledFlag, ...)
    writePMSetting:     if (gSleepDisabledFlag) return kPMConfigPreventSystemSleep;

There is no boot argument for it, so the only way to keep the machine out of idle
sleep from the kernel side is to put the property in the ADT. That matters on this
board because idle sleep does not come back: COM5 stops, the panel keeps its
backlight and nothing wakes it (measured, not assumed - see the sleep log in
docs). The user-side workaround is System Settings > Lock Screen > "Turn display
off", but that lives on the Data volume and is lost whenever a package carrying
data-reset=1 is flashed.

The /defaults node does not exist in the vendor ADT this port starts from, so this
tool creates it when absent. A property added to /defaults is visible to
PE_get_default() only if it is a direct property of that node, which is why the
value is written there rather than under /chosen or /product.

Usage:
    python3 tools/adt_set_defaults.py --adt kernel.macho.adt \\
        --set sleep-disabled=1 --out kernel.macho.adt

The ADT is re-encoded through the same helper the packager uses, so node order and
property encoding stay identical to what package_pl16_v6.py produces.
"""

from __future__ import annotations

import argparse
import importlib.util
import pathlib
import struct
import sys


def load_pss(framework: pathlib.Path):
    """Import the packager's ADT helpers (read_nodes / enc_node / unique_child).

    The source-storage component owns the flattened-device-tree encoder this port
    uses; package_pl16_v6.py imports it as ``package_source_storage as pss`` and
    edits the ADT through it, so this tool does the same rather than carrying a
    second encoder that could drift from the packing path.
    """
    repo = pathlib.Path(__file__).resolve().parents[1]
    # package_source_storage imports its siblings by bare name (verify_kernel,
    # verify_storage_integration, verify_reporter_transform, ...), so every directory
    # that could hold one of them has to be on sys.path, not just the one that holds
    # package_source_storage itself. Order matters: the tool's own checkout first,
    # then the framework checkout it was pointed at.
    searched = [repo / 'tools', framework / 'tools', framework / 'scripts', repo, framework]
    for directory in searched:
        if (directory / 'package_source_storage.py').is_file():
            sys.path.insert(0, str(directory))
    if not any((d / 'package_source_storage.py').is_file() for d in searched):
        raise SystemExit('package_source_storage.py not found in: '
                         + ', '.join(str(d) for d in searched))
    # Append the remaining directories so a sibling that is missing from the first
    # checkout is still found in the other one.
    for directory in searched:
        if directory.is_dir() and str(directory) not in sys.path:
            sys.path.append(str(directory))
    try:
        import package_source_storage as pss  # type: ignore
    except ImportError as exc:
        # package_source_storage pulls in its siblings by bare name (verify_kernel,
        # verify_storage_integration, verify_reporter_transform, ...). A partial
        # checkout can have the one file without the rest, so report what actually
        # failed instead of claiming the module is missing.
        raise SystemExit(f'cannot import package_source_storage from {sys.path[0]}: {exc}')
    return pss


def enc_prop(key: str, value: bytes) -> bytes:
    """One device-tree property: 32-byte NUL-padded name, little-endian length, value, 4-byte pad."""
    return key.encode().ljust(32, b'\0') + struct.pack('<I', len(value)) + value + b'\0' * ((-len(value)) & 3)


def enc_node(node) -> bytes:
    """Flatten one node: (property_count, child_count), then its properties, then its children.

    This mirrors the encoder in package_pl16_v6.py exactly. It lives here rather than in
    package_source_storage because that module only exposes the reader; the packager
    defines its own writer, and re-using the identical layout is what lets this tool
    refuse to write anything the packer would not produce.
    """
    props, kids = node
    out = bytearray(struct.pack('<II', len(props), len(kids)))
    for key, value in props:
        out += enc_prop(key, value)
    for child in kids:
        out += enc_node(child)
    return bytes(out)


def encode_value(text: str) -> bytes:
    """Encode a value the way XNU's SecureDTGetProperty callers expect.

    PE_get_default() copies the raw property bytes into the caller's uint32, so a
    numeric value has to be a 4-byte big-endian word. Values are therefore read as
    integers unless they are quoted or plainly not numeric; a string keeps its NUL
    terminator, which is what /defaults string properties carry on Apple hardware.
    """
    if text.startswith('"') and text.endswith('"') and len(text) >= 2:
        return text[1:-1].encode('utf-8') + b'\x00'
    try:
        return struct.pack('>I', int(text, 0))
    except ValueError:
        return text.encode('utf-8') + b'\x00'


def find_or_create_child(tree, name: str):
    """Return the named child of a node, creating an empty one if needed.

    read_nodes returns a node as ``(properties, children)``: properties is a list of
    (key, bytes) pairs whose first entry is always ('name', b'<node>\\0'), and children
    is a list of nodes with the same shape. A node is named by that first property, not
    by a separate field.
    """
    properties, children = tree
    for child in children:
        for key, value in child[0]:
            if key == 'name' and value.rstrip(b'\x00') == name.encode():
                return child
            break
    created = ([('name', name.encode() + b'\x00')], [])
    children.append(created)
    return created


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--adt', required=True, type=pathlib.Path,
                    help='kernel.macho.adt to read')
    ap.add_argument('--out', type=pathlib.Path, default=None,
                    help='where to write the edited ADT (may equal --adt); '
                         'required unless --show is the only action')
    ap.add_argument('--framework', type=pathlib.Path, default=None,
                    help='UniXNU checkout holding scripts/platform_schema_support.py')
    ap.add_argument('--set', action='append', default=[], metavar='NAME=VALUE',
                    help='property to write into /defaults; repeatable')
    ap.add_argument('--show', action='store_true',
                    help='print the current /defaults properties and exit')
    args = ap.parse_args()

    if not args.set and not args.show:
        ap.error('nothing to do: pass --set NAME=VALUE or --show')

    framework = args.framework
    if framework is None:
        # The tool lives in <repo>/tools, and the framework checkout is recorded
        # beside it; fall back to the resolved work tree the build scripts use.
        repo = pathlib.Path(__file__).resolve().parents[1]
        candidate = repo / '.work' / 'UniXNU'
        framework = candidate if candidate.is_dir() else repo
    pss = load_pss(framework)

    original = args.adt.read_bytes()
    tree = pss.read_nodes(original)
    if enc_node(tree) != original:
        raise SystemExit('ADT did not round-trip through the schema helpers unchanged; '
                         'refusing to edit it')

    try:
        defaults = pss.unique_child(tree, 'defaults')
    except Exception:
        defaults = None

    if args.show:
        if defaults is None:
            print('/defaults: absent')
        else:
            # The first property is the node's own name; report the rest, which is what
            # PE_get_default can actually find.
            shown = 0
            for key, value in defaults[0]:
                if key == 'name':
                    continue
                print(f'/defaults {key} = {value.hex()}')
                shown += 1
            if not shown:
                print('/defaults: present, no properties')
        return 0

    if defaults is None:
        defaults = find_or_create_child(tree, 'defaults')
        print('/defaults: created')

    for assignment in args.set:
        name, sep, text = assignment.partition('=')
        if not sep or not name:
            raise SystemExit(f'--set needs NAME=VALUE, got {assignment!r}')
        encoded = encode_value(text)
        replaced = False
        for index, (key, _) in enumerate(defaults[0]):
            if key == name:
                defaults[0][index] = (name, encoded)
                replaced = True
                break
        if not replaced:
            defaults[0].append((name, encoded))
        print(f'/defaults {name} = {encoded.hex()}'
              f'{" (replaced)" if replaced else " (added)"}')

    encoded_tree = enc_node(tree)
    if encoded_tree == original:
        print('ADT unchanged')
    else:
        args.out.write_bytes(encoded_tree)
        print(f'wrote {args.out} ({len(encoded_tree)} B, was {len(original)} B)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
