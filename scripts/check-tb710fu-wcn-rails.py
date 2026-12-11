#!/usr/bin/env python3
"""Cross-check the WCN7850 rail table against the device's own exported device tree.

The rail resource names in package/Tb710fuWifi/Tb710fuWcnPmu.h are cmd-db ids, and cmd-db
matching is an exact byte compare on an 8-byte NUL-padded name. A misspelling therefore does not
fail loudly: the rail simply resolves MISSING and the module never powers up. That is exactly what
happened once already - the five SMPS entries were transcribed from the DTS *node* names
(smps4/smps2 under qcom,pmic-id "i"/"c") as smp4i/smp2c/..., while every real cmd-db id on this
SoC puts the PMIC letter before the number (ldoi1, ldob15, ...).

The device's exported DT is the authoritative list: every rpmh-vrm-regulator node carries
qcom,resource-name. This script reads that file, extracts the names, and compares them with the
table in the header. It is the "is this name real?" check that check-tb710fu-wcn-pmu.py cannot do
on its own, because that test builds a synthetic command database out of the same table.

The ADT lives under .local/ which is gitignored, so this is a developer-machine check, not a CI
gate. It exits 0 when it agrees, 1 when it disagrees, and 77 (skip) when no ADT is present - so it
can be wired into a local pre-commit or a script that runs on the workstation without turning a
CI run red on a clean checkout.

Usage:
  python3 scripts/check-tb710fu-wcn-rails.py [--adt PATH] [--header PATH] [-v]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HEADER = ROOT / 'package/Tb710fuWifi/Tb710fuWcnPmu.h'
# The device-exported DT. Other adt-inputN.dts copies sit beside it and agree; .local is outside
# the repo, so this is resolved relative to the checkout that contains it.
ADT_CANDIDATES = [
    ROOT.parent / '.local/adt/adt-input.dts',
    Path('D:/unixnu-tb710fu-clean/.local/adt/adt-input.dts'),
]

RESOURCE_RE = re.compile(r'qcom,resource-name\s*=\s*"(\w+)"\s*;')


def find_adt(explicit: Path | None) -> Path | None:
    if explicit:
        return explicit if explicit.is_file() else None
    for candidate in ADT_CANDIDATES:
        if candidate.is_file():
            return candidate
    return None


ENTRY_RE = re.compile(r'\{"(\w+)",\s*"([\w.]+)",\s*(\d+)\}')

# The device's Android BT node (/soc/bt_kiwi, compatible "qcom,kiwi") states the operating point
# for each rail as qcom,bt-vdd-*-config = <min max step mode>. The Linux vreg_* nodes only carry
# conservative whole-board minimums, and for two rails those sit below what Bluetooth asks for.
BT_CONFIG_RE = re.compile(r'qcom,(bt-vdd[\w-]*)-config\s*=\s*<\s*(0x[0-9a-fA-F]+|\d+)')


def table_entries(header: Path) -> list[tuple[str, str, int]]:
    """(resource, dts label, millivolts) for each entry, in order."""
    text = header.read_text()
    parts = text.split('tb_wcn_rails[] = {', 1)
    if len(parts) != 2:
        raise SystemExit(f'{header}: could not locate tb_wcn_rails[]')
    body = parts[1].split('};', 1)[0]
    return [(m.group(1), m.group(2), int(m.group(3))) for m in ENTRY_RE.finditer(body)]


def table_names(header: Path) -> list[str]:
    """The resource field of each entry in tb_wcn_rails[], in order."""
    return [entry[0] for entry in table_entries(header)]


def bt_node_voltages(adt_text: str) -> dict[str, int]:
    """The qcom,kiwi node's per-rail voltage requirement, in whole millivolts."""
    voltages = {}
    for name, value in BT_CONFIG_RE.findall(adt_text):
        microvolts = int(value, 0)
        if microvolts:
            voltages[name] = microvolts // 1000
    return voltages


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--adt', type=Path, default=None, help='path to the exported device tree')
    ap.add_argument('--header', type=Path, default=HEADER)
    ap.add_argument('-v', '--verbose', action='store_true')
    args = ap.parse_args()

    adt = find_adt(args.adt)
    if adt is None:
        print('SKIP: no device-exported DT found (looked for .local/adt/adt-input.dts).')
        print('      This check needs the ADT dump; it is not available on a clean checkout.')
        return 77

    names = table_names(args.header)
    if not names:
        raise SystemExit(f'{args.header}: tb_wcn_rails[] has no entries')

    declared = RESOURCE_RE.findall(adt.read_text(errors='replace'))
    if not declared:
        raise SystemExit(f'{adt}: no qcom,resource-name values found; wrong file?')
    known = set(declared)

    print(f'ADT:    {adt}')
    print(f'header: {args.header}')
    print(f'resource names in the DT: {len(known)}')
    print()

    bad = 0
    for index, name in enumerate(names):
        if name in known:
            print(f'  OK      [{index}] {name}')
        else:
            bad += 1
            # Suggest the transposition that historically caused this: smp<num><letter> vs
            # smp<letter><num>, and the same for ldo/bob.
            suggestion = ''
            m = re.fullmatch(r'(smp|ldo|bob)(\d+)([a-z])', name)
            if m:
                swapped = f'{m.group(1)}{m.group(3)}{m.group(2)}'
                if swapped in known:
                    suggestion = f'  -> did you mean "{swapped}"?'
            elif re.fullmatch(r'(smp|ldo|bob)([a-z])(\d+)', name):
                m2 = re.fullmatch(r'(smp|ldo|bob)([a-z])(\d+)', name)
                swapped = f'{m2.group(1)}{m2.group(3)}{m2.group(2)}'
                if swapped in known:
                    suggestion = f'  -> did you mean "{swapped}"?'
            print(f'  MISSING [{index}] {name}{suggestion}')

    print()
    if bad:
        print(f'FAIL: {bad} of {len(names)} rail resource names are not in the device DT.')
        print('      cmd-db matches these byte-for-byte, so each one would resolve MISSING on')
        print('      hardware and the WCN7850 would never be powered.')
        return 1

    print(f'PASS: all {len(names)} rail resource names exist in the device DT.')

    # Voltage check, against the Android BT node only. The Linux vreg_* nodes carry whole-board
    # minimums; /soc/bt_kiwi states what Bluetooth actually asks for, and on two rails that is
    # higher. A table that uses the Linux minimum leaves the RF blocks under-driven, which looks
    # exactly like a dead module: every rail resolves and the UART is fine, yet the ROM never
    # answers. Report it as a warning rather than a failure, because the board may legitimately
    # run a rail lower when a different node owns it - but never silently.
    wanted = bt_node_voltages(adt.read_text(errors='replace'))
    # Map each rail's DTS label to the bt_kiwi config that governs it.
    governed = {
        'vreg_s1c_1p2': 'bt-vdd-rfa1',
        'vreg_s3c_0p9': 'bt-vdd-dig',
        'vreg_s6c_1p8': 'bt-vdd-rfa2',
        'vreg_l3c_1p2': 'bt-vdd12-io',
        'vreg_l15b_1p8': 'bt-vdd18-aon',
    }
    low = 0
    for resource, label, millivolts in table_entries(args.header):
        key = governed.get(label)
        if not key or key not in wanted:
            continue
        required = wanted[key]
        if millivolts < required:
            low += 1
            print(f'  LOW     {resource} ({label}) {millivolts} mV, '
                  f'bt_kiwi {key} asks {required} mV')
    if low:
        print(f'WARN: {low} rail(s) below the voltage the board BT node asks for.')
        if args.verbose:
            print('      bt_kiwi states:', ', '.join(f'{k}={v}mV' for k, v in sorted(wanted.items())))
    else:
        print('PASS: every mapped rail meets the board BT node voltage.')

    if args.verbose:
        extra = sorted(k for k in known if k.startswith(('smp', 'ldo', 'bob')))
        print(f'      (the DT declares {len(extra)} regulator resources in total)')
        if wanted:
            print('      bt_kiwi voltages:', ', '.join(f'{k}={v}mV' for k, v in sorted(wanted.items())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
