#!/usr/bin/env python3
"""Inject hardware nodes from the device's own DTB into an already-built ADT.

WHY THIS EXISTS
---------------
`devicetree.generate()` only exports nodes carrying `unixnu,adt-name`, and it
rejects a tree whose exported registers translate below 16 MiB (arm-io needs a
non-zero base). The vendor DTB has 3,662 nodes but most of them sit behind a
`ranges` chain that the framework's `physical()` cannot translate, so the
generate() path ends up exporting only a handful.

The shipped ADT is the 14:52 fileset that reaches the kernel; this tool edits
*that* ADT in place using the same round-trip helpers the packager uses, so:
  - no generate() re-run, hence no arm-io base validation;
  - node order and property encoding stay byte-identical to packager output;
  - the kernel sees the real hardware nodes under /arm-io.

Input nodes come from base5.dtb, dumped from THIS device's vendor_boot.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import re
import sys

FRAMEWORK = pathlib.Path('/home/jerk/Projects/phoneProjects/TB710FU/repo/UniXNU')
HERE = pathlib.Path(__file__).resolve().parent


def load():
    for d in (HERE, FRAMEWORK / 'scripts', FRAMEWORK / 'tools'):
        if (d / 'package_source_storage.py').is_file():
            sys.path.insert(0, str(d))
    import package_source_storage as pss
    spec = importlib.util.spec_from_file_location('adt_set_defaults', HERE / 'adt_set_defaults.py')
    ads = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ads)
    from unixnu.devicetree import read_fdt, physical, registers, hardware_properties
    return pss, ads, read_fdt, physical, registers, hardware_properties


def node_name(n):
    return next((v.rstrip(b'\0').decode('ascii', 'replace') for k, v in n[0] if k == 'name'), '?')


def child_named(parent, name):
    for c in parent[1]:
        if node_name(c) == name:
            return c
    return None


def dtb_to_adt(entry, handles, base, physical, registers, hardware_properties):
    """Convert one DTB entry into the ADT node tuple used by the packager."""
    name = entry.name.split('@')[0]
    name = re.sub(r'[^a-z0-9]', '', name.lower()) or 'node'
    props, children = hardware_properties(entry, handles, base)
    # hardware_properties returns fields expected by devicetree.node; here we only
    # need the raw (key, bytes) pairs, so flatten the returned structure.
    pairs = [('name', name.encode() + b'\0')]
    for key, value in props:
        pairs.append((key, value))
    return (pairs, [])


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--adt', required=True, type=pathlib.Path)
    ap.add_argument('--dtb', required=True, type=pathlib.Path)
    ap.add_argument('--framework', type=pathlib.Path, default=FRAMEWORK)
    ap.add_argument('--out', required=True, type=pathlib.Path)
    ap.add_argument('--all', action='store_true', help='inject every translatable hardware node, not just the core whitelist')
    ap.add_argument('--max-nodes', type=int, default=200,
                    help='safety cap on how many hardware nodes to inject')
    args = ap.parse_args()

    pss, ads, read_fdt, physical, registers, hardware_properties = load()
    original = args.adt.read_bytes()
    tree = pss.read_nodes(original)
    if ads.enc_node(tree) != original:
        raise SystemExit('ADT did not round-trip through the schema helpers; refusing to edit')

    arm = child_named(tree, 'arm-io')
    if arm is None:
        raise SystemExit('ADT has no /arm-io node')

    existing = {node_name(c) for c in arm[1]}
    dtb = read_fdt(args.dtb.read_bytes())
    entries = list(dtb.walk())
    # Build the phandle -> entry table the same way devicetree.generate() does,
    # so clocks/interrupt-parent references resolve instead of producing garbage.
    handles = {}
    for e in entries:
        if 'phandle' in e.properties:
            h = e.scalar('phandle')
            if h and h not in handles:
                handles[h] = e

    added = 0
    for e in entries:
        if added >= args.max_nodes:
            break
        name_l = e.name.lower()
        if not args.all:
            if not any(k in name_l for k in ('timer', 'ufshc', 'kgsl', 'mdss', 'dpu',
                                             'ssusb', 'usb', 'cpu-pmu', 'qfprom',
                                             'interrupt-controller')):
                continue
            if any(k in name_l for k in ('region', 'qtb', 'glink', 'smp2p')):
                continue
        if 'reg' not in e.properties:
            continue
        # Prefer nodes whose reg translates cleanly and stays above 16 MiB.
        okay = False
        try:
            regs = [(physical(e, a, s), s) for a, s in registers(e)]
            okay = bool(regs) and min(p for p, _ in regs) >= 0x1000000
        except Exception:
            regs = []
        try:
            props = hardware_properties(e, handles, 0)
        except Exception as exc:
            print(f'  ! skip {e.name}: {exc}')
            continue
        name = e.name.split('@')[0]
        name = re.sub(r'[^a-z0-9]', '', name.lower()) or 'node'
        if name in existing:
            continue
        pairs = [('name', name.encode() + b'\0')]
        if okay:
            for k, v in props:
                pairs.append((k, v))
        else:
            # The node's reg cannot be translated through the framework's strict
            # ranges walk, but its identity properties are still real. Export the
            # node WITHOUT reg so IOKit can see it in the arm-io registry.
            for k, v in props:
                if k == 'reg':
                    continue
                pairs.append((k, v))
        arm[1].append((pairs, []))
        existing.add(name)
        added += 1
        print(f'  + {name:20} <- {e.name} (reg={"yes" if okay else "no"})')

    out = ads.enc_node(tree)
    args.out.write_bytes(out)
    print(f'injected {added} hardware nodes; ADT {len(original)} -> {len(out)} bytes')
    if len(out) > 356352:
        raise SystemExit('ADT exceeds the 348 KiB free space in the 14:52 payload')
    return 0


if __name__ == '__main__':
    sys.exit(main())
