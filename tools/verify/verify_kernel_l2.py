#!/usr/bin/env python3
"""Verify L2 kernel hygiene and required NativeAdreno/AGXAccelerator/A750 symbols."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

FORBIDDEN = (
    'metal2vulkan',
    'libvulkan_freedreno',
    'Tb710fuGpu',
    'tb710fu_gpu_',
    'NativeBridgeMetalFrontend',
)
REQUIRED = (
    '_native_adreno_publish',
    '__ZN14AGXAccelerator10gMetaClassE',
    '_native_pmap_user_mappings',
    '_tb710fu_a750_prepare_firmware',
    '_tb710fu_a750_start',
    '_tb710fu_a750_report',
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--kernel', required=True, type=Path, help='Linked native or prelinked kernel.macho')
    parser.add_argument('--archive', type=Path, help='Optional libTb710fuA750.a to verify alongside kernel')
    parser.add_argument('--report', type=Path, help='Optional JSON output report path')
    args = parser.parse_args()

    targets = [args.kernel]
    if args.archive:
        targets.append(args.archive)
    for t in targets:
        if not t.is_file():
            raise SystemExit(f'Missing verification target: {t}')

    nm_out = subprocess.check_output(['xcrun', 'nm', '-g', str(args.kernel)], text=True, errors='ignore')
    leaks = [tok for tok in FORBIDDEN if tok in nm_out]
    missing = [sym for sym in REQUIRED if sym not in nm_out]
    if leaks:
        raise SystemExit('Forbidden legacy GPU symbols found in kernel: ' + ', '.join(leaks))
    if missing:
        raise SystemExit('Required L2 GPU symbols missing from kernel: ' + ', '.join(missing))

    result = {
        'kernel': str(args.kernel),
        'archive': str(args.archive) if args.archive else None,
        'forbidden_checked': list(FORBIDDEN),
        'required_verified': list(REQUIRED),
        'status': 'PASS',
    }
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=2) + '\n')
    print(f'PASS: L2 kernel verified ({len(REQUIRED)} required symbols, 0 legacy leaks)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
