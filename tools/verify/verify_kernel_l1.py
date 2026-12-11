#!/usr/bin/env python3
"""L1 minimal display + input kernel artifact verifier for TB710FU.

Verifies a built Mach-O / prelinked kernel artifact offline:
- Valid 64-bit Mach-O magic (0xfeedfacf) and non-trivial size
- Computes exact SHA-256
- Rejects forbidden probe and legacy GPU symbols (LiveLog, metal2vulkan, turnip, old AdrenoMetal)
- Optionally emits JSON verification report
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

MH_MAGIC_64 = 0xFEEDFACF
FORBIDDEN_MARKERS = (
    b"tb710fu_live_log_",
    b"tb710fu_ramoops_",
    b"metal2vulkan",
    b"tb710fu_gpu_",
    b"Tb710fuGpu",
    b"NativeBridgeMetalFrontend",
    b"NativeAdrenoMetalDevice",
    b"libvulkan_freedreno",
    b"TB710FU_BSD_TEXT",
)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_kernel(path: Path, allow_legacy_markers: bool = False) -> dict:
    if not path.is_file():
        return {"passed": False, "failures": [f"kernel file not found: {path}"]}
    data = path.read_bytes()
    failures: list[str] = []
    if len(data) < 4096:
        failures.append(f"kernel image too small: {len(data)} bytes")
    else:
        (magic,) = struct.unpack_from("<I", data, 0)
        if magic != MH_MAGIC_64:
            failures.append(f"unexpected Mach-O magic: 0x{magic:08x} (expected 0x{MH_MAGIC_64:08x})")

    found_forbidden: list[str] = []
    if not allow_legacy_markers:
        for marker in FORBIDDEN_MARKERS:
            if marker in data:
                found_forbidden.append(marker.decode("ascii"))
        if found_forbidden:
            failures.append(f"forbidden probe/legacy-GPU markers found in kernel: {found_forbidden}")

    return {
        "path": path.name,
        "size": len(data),
        "sha256": sha256_file(path),
        "forbidden_markers_found": found_forbidden,
        "passed": len(failures) == 0,
        "failures": failures,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify L1 TB710FU Mach-O kernel artifact.")
    ap.add_argument("--kernel", required=True, type=Path, help="Path to kernel Mach-O artifact.")
    ap.add_argument("--json-out", type=Path, default=None, help="Optional JSON output path.")
    args = ap.parse_args(argv)

    result = verify_kernel(args.kernel)
    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not result["passed"]:
        print("FAIL: L1 kernel verification failed:", file=sys.stderr)
        for item in result["failures"]:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(f"PASS: L1 kernel {result['path']} sha256={result['sha256'][:16]}... ({result['size']} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
