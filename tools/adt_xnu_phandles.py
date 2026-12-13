#!/usr/bin/env python3
"""Give the generated ADT the property names XNU actually resolves phandles by.

WHY THIS EXISTS

The iPadOS 27 ADT on this board is generated from the Linux FDT
(scripts/unixnu/devicetree.py in the UniXNU core), so every node stores its
handle as "phandle". XNU does not read that name:

  iokit/Kernel/IODeviceTreeSupport.cpp:171   gIODTPHandleKey = "AAPL,phandle"
  iokit/Kernel/IODeviceTreeSupport.cpp:552   AddPHandle() only indexes a node
                                             that has BOTH "#interrupt-cells"
                                             and "AAPL,phandle"

so gIODTPHandles stays empty, FindPHandle() returns NULL for every lookup, and
IODTMapInterruptsSharing() -- the first phandle consumer in the boot, reached
right after IODeviceTreeAlloc's io6 marker -- passes that NULL into
IODTGetICellCounts(), whose first instruction is `ldr x16,[x0]`.

This tool copies each node's "phandle" value into "AAPL,phandle" (same 4-byte
little-endian word) so the kernel's table is populated exactly the way an Apple
device tree populates it. Both names are kept: "phandle" is what the generator
and any FDT-side consumer reads.

A node can also point at a handle the trimmed ADT no longer carries. The one on
this board is /arm-io/qcommsmeud -> 0x2e (the PDC at 0xb220000, present in the
FDT, absent from the 207-node ADT). --drop-interrupts removes that node's
"interrupts" and "interrupt-parent" instead of inventing a target: without a
resolvable parent the mapping is meaningless, and XNU's IODTMapOneInterrupt
would spin in its `do { } while (parent)` loop (no controller and no
interrupt-map in the chain).

The ADT is re-encoded through the packager's own schema helpers, and the result
is re-parsed and re-validated against the kernel's lookup rules before it is
written; a round-trip that is not byte-identical is refused.

Usage:
    python3 tools/adt_xnu_phandles.py --adt kernel.macho.adt --out kernel.macho.adt \
        --drop-interrupts qcommsmeud
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import struct
import sys

PHANDLE = 'phandle'
APPLE_PHANDLE = 'AAPL,phandle'
INTERRUPT_CELLS = '#interrupt-cells'


def load_helpers():
    here = pathlib.Path(__file__).resolve().parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    import check_adt_identity as cai  # type: ignore
    spec = importlib.util.spec_from_file_location('adt_set_defaults', here / 'adt_set_defaults.py')
    ads = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ads)  # type: ignore
    return cai, ads


def walk(node, path=''):
    props, children = node
    name = ''
    for key, value in props:
        if key == 'name':
            name = value.rstrip(b'\x00').decode('latin-1')
            break
    here = (path.rstrip('/') + '/' + name) if path else '/'
    yield here, node
    for child in children:
        yield from walk(child, here)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--adt', required=True, type=pathlib.Path)
    ap.add_argument('--out', required=True, type=pathlib.Path)
    ap.add_argument('--drop-interrupts', action='append', default=[], metavar='NODE',
                    help='node name whose interrupts/interrupt-parent are dropped because '
                         'its handle is not in the ADT; repeatable')
    ap.add_argument('--memory-map-root-policies', action='store_true',
                    help='add the 16-byte RootPolicies placeholder to /chosen/memory-map. '
                         'DarwinBoot fills it from Payloads/kernel.macho.vroot, and refuses to '
                         'boot unless the entry and that file are both present.')
    args = ap.parse_args()

    cai, ads = load_helpers()
    original = args.adt.read_bytes()
    tree = cai.read_nodes(original)
    if ads.enc_node(tree) != original:
        raise SystemExit('ADT did not round-trip through the schema helpers unchanged; refusing to edit')

    added = 0
    for path, node in walk(tree):
        props, _children = node
        keys = {key for key, _ in props}
        if PHANDLE not in keys or APPLE_PHANDLE in keys:
            continue
        value = next(value for key, value in props if key == PHANDLE)
        if len(value) != 4:
            raise SystemExit(f'{path}: phandle is {len(value)} bytes, expected one 32-bit cell')
        props.append((APPLE_PHANDLE, value))
        added += 1

    dropped = []
    for wanted in args.drop_interrupts:
        hits = [(path, node) for path, node in walk(tree) if path.rsplit('/', 1)[-1] == wanted]
        if not hits:
            raise SystemExit(f'--drop-interrupts {wanted}: no such node')
        for path, node in hits:
            props, _children = node
            kept = [(key, value) for key, value in props
                    if key not in ('interrupts', 'interrupt-parent')]
            removed = len(props) - len(kept)
            props[:] = kept
            dropped.append((path, removed))

    policy_placeholder = None
    if args.memory_map_root_policies:
        maps = [(path, node) for path, node in walk(tree) if path == '/chosen/memory-map']
        if not maps:
            raise SystemExit('--memory-map-root-policies: /chosen/memory-map not found')
        _path, (props, _children) = maps[0]
        keys = {key for key, _ in props}
        if 'RootPolicies' in keys:
            policy_placeholder = 'already present'
        else:
            props.append(('RootPolicies', bytes(16)))
            policy_placeholder = 'added (16 zero bytes)'

    encoded = ads.enc_node(tree)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(encoded)

    # Re-read the written file and replay the kernel's lookup rules on it.
    nodes = list(walk(cai.read_nodes(encoded)))
    by_path = {path: props for path, (props, _children) in nodes}
    handles = {}
    for path, (props, _children) in nodes:
        keys = {key for key, _ in props}
        if INTERRUPT_CELLS in keys and APPLE_PHANDLE in keys:
            value = next(v for k, v in props if k == APPLE_PHANDLE)
            handles[struct.unpack('<I', value[:4])[0]] = path
    problems = []
    for path, (props, _children) in nodes:
        keys = {key for key, _ in props}
        if 'interrupts' not in keys and 'AAPL,interrupts' not in keys:
            continue
        if 'interrupt-parent' not in keys:
            # IODTFindInterruptParent falls back to the parent entry; with no
            # interrupt-controller / interrupt-map there, IODTMapOneInterrupt's
            # `do { } while (parent)` never terminates.
            problems.append(f'{path}: has interrupts but no interrupt-parent')
            continue
        value = next(v for k, v in props if k == 'interrupt-parent')
        handle = struct.unpack('<I', value[:4])[0]
        target = handles.get(handle)
        if target is None:
            problems.append(f'{path}: interrupt-parent {handle:#x} is not an indexed '
                            f'controller (#interrupt-cells + {APPLE_PHANDLE})')
            continue
        target_keys = {key for key, _ in by_path[target]}
        if 'interrupt-controller' not in target_keys and 'interrupt-map' not in target_keys:
            problems.append(f'{path}: interrupt-parent {handle:#x} ({target}) is neither an '
                            f'interrupt-controller nor an interrupt-map node')
    counts = {'nodes': len(nodes),
              'properties': sum(len(props) for _path, (props, _kids) in nodes)}
    print(f'phandle -> {APPLE_PHANDLE}: {added} nodes')
    for path, removed in dropped:
        print(f'{path}: dropped {removed} interrupt property/ies')
    print(f'indexed controllers: {len(handles)} -> '
          + ', '.join(sorted(path for path in handles.values())))
    print(f'nodes={counts["nodes"]} properties={counts["properties"]} '
          f'bytes={len(original)}->{len(encoded)}')
    if problems:
        for problem in problems:
            print('UNRESOLVED ' + problem)
        return 1
    print('every node with interrupts resolves to an indexed controller')
    if policy_placeholder:
        print(f'/chosen/memory-map RootPolicies placeholder: {policy_placeholder}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
