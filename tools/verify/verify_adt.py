#!/usr/bin/env python3
"""L0 ADT identity and /arm-io/intc hard-assertion verifier for TB710FU.

Enforces all invariants required to prevent pl113-pl122 silent GIC/ADT regressions:
- /arm-io/intc MUST exist directly under /arm-io (root-level /intc is rejected)
- /arm-io/intc MUST declare compatible containing 'arm,gic-v3', plus
  reg, redistributor-stride, #interrupt-cells, and interrupt-controller
- /arm-io/ranges MUST map the SM8650 GIC physical window (0x1700000000)
- /chosen MUST exist and memory window MUST NOT fall back to 0x80000000 (2 GiB)
- Root model/compatible MUST match macOS TB710FU identity (not raw Qualcomm DTS)

Zero hardcoded local paths; zero implicit out/ fallbacks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Any

REQUIRED_INTC_PROPS = (
    "compatible",
    "reg",
    "redistributor-stride",
    "#interrupt-cells",
    "interrupt-controller",
)
SM8650_GIC_WINDOW_PHYS = 0x17000000
FORBIDDEN_2GIB_WINDOW = 0x80000000


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_adt(blob: bytes) -> tuple[dict[str, bytes], list[Any]]:
    """Parse a flat Apple Device Tree (ADT) binary blob."""
    cursor = [0]

    def read_node() -> tuple[dict[str, bytes], list[Any]]:
        if cursor[0] + 8 > len(blob):
            raise ValueError(f"ADT truncated at offset {cursor[0]}")
        prop_count, child_count = struct.unpack_from("<II", blob, cursor[0])
        cursor[0] += 8
        props: dict[str, bytes] = {}
        for _ in range(prop_count):
            if cursor[0] + 36 > len(blob):
                raise ValueError(f"ADT property header truncated at offset {cursor[0]}")
            key = blob[cursor[0] : cursor[0] + 32].split(b"\0", 1)[0].decode("latin-1")
            cursor[0] += 32
            (size,) = struct.unpack_from("<I", blob, cursor[0])
            cursor[0] += 4
            if cursor[0] + size > len(blob):
                raise ValueError(f"ADT property '{key}' truncated at offset {cursor[0]}")
            value = blob[cursor[0] : cursor[0] + size]
            cursor[0] += size + (-size % 4)
            props[key] = value
        children = [read_node() for _ in range(child_count)]
        return props, children

    root = read_node()
    if cursor[0] != len(blob):
        raise ValueError(f"ADT trailing bytes: parsed {cursor[0]} of {len(blob)}")
    return root


def node_name(node: tuple[dict[str, bytes], list[Any]]) -> str:
    raw = node[0].get("name", b"")
    return raw.rstrip(b"\0").decode("latin-1", "replace") if raw else "?"


def decode_cstr_list(raw: bytes) -> list[str]:
    return [part for part in raw.decode("latin-1", "replace").split("\0") if part]


def decode_cstr(raw: bytes) -> str:
    return raw.rstrip(b"\0").decode("latin-1", "replace")


def ranges_contains_u64(ranges_raw: bytes, target: int) -> bool:
    """Check whether any 8-byte aligned little-endian u64 in /arm-io/ranges equals target."""
    if len(ranges_raw) < 8:
        return False
    for off in range(0, len(ranges_raw) - 7, 8):
        (val,) = struct.unpack_from("<Q", ranges_raw, off)
        if val == target:
            return True
    return False


def inspect_adt(blob: bytes, require_model: str | None = None) -> dict[str, Any]:
    root_props, children = parse_adt(blob)
    model = decode_cstr(root_props.get("model", b""))
    compatible = decode_cstr_list(root_props.get("compatible", b""))

    failures: list[str] = []
    if not model or "Qualcomm" in model or "Pineapple" in model:
        failures.append(f"invalid root model (raw DTS?): {model!r}")
    if require_model and model != require_model:
        failures.append(f"root model mismatch: got {model!r}, expected {require_model!r}")
    if not any("K114cAP" in c or "Mac" in c or "AppleARM" in c for c in compatible):
        failures.append(f"root compatible lacks macOS board identity: {compatible!r}")

    chosen_node = None
    arm_io_node = None
    product_node = None
    root_intc_nodes = []

    for child in children:
        cname = node_name(child)
        if cname == "chosen":
            chosen_node = child
        elif cname == "arm-io":
            arm_io_node = child
        elif cname == "product":
            product_node = child
        elif cname == "intc":
            root_intc_nodes.append(child)

    if root_intc_nodes:
        failures.append("illegal root-level /intc node present; GIC MUST live under /arm-io/intc")

    if chosen_node is None:
        failures.append("missing /chosen node")
        chosen_props: dict[str, bytes] = {}
    else:
        chosen_props = chosen_node[0]

    # Check memory window size is not silently reverted to 2 GiB (0x80000000)
    window_size = None
    for win_key in ("memory-window-size", "dram-size", "owned-memory-size"):
        raw = chosen_props.get(win_key) or root_props.get(win_key)
        if raw and len(raw) in (4, 8):
            window_size = struct.unpack("<Q" if len(raw) == 8 else "<I", raw)[0]
            if window_size == 0 or window_size == FORBIDDEN_2GIB_WINDOW:
                failures.append(f"invalid memory window {win_key}=0x{window_size:x} (forbidden 0 or 2GiB fallback)")
            break

    if product_node is None:
        failures.append("missing /product node")

    intc_summary: dict[str, Any] = {"present": False}
    ranges_has_gic = False

    if arm_io_node is None:
        failures.append("missing /arm-io node")
    else:
        arm_io_props, arm_io_children = arm_io_node
        ranges_raw = arm_io_props.get("ranges", b"")
        ranges_has_gic = ranges_contains_u64(ranges_raw, SM8650_GIC_WINDOW_PHYS)
        if not ranges_has_gic:
            failures.append(
                f"/arm-io/ranges missing SM8650 GIC physical window 0x{SM8650_GIC_WINDOW_PHYS:x}"
            )

        intc_matches = [c for c in arm_io_children if node_name(c) == "intc"]
        if len(intc_matches) != 1:
            failures.append(f"expected exactly 1 /arm-io/intc node, found {len(intc_matches)}")
        else:
            intc_props = intc_matches[0][0]
            intc_compat = decode_cstr_list(intc_props.get("compatible", b""))
            missing_props = [k for k in REQUIRED_INTC_PROPS if k not in intc_props]
            if missing_props:
                failures.append(f"/arm-io/intc missing required properties: {missing_props}")
            if "arm,gic-v3" not in intc_compat:
                failures.append(f"/arm-io/intc compatible missing 'arm,gic-v3': {intc_compat!r}")
            intc_summary = {
                "present": True,
                "path": "/arm-io/intc",
                "compatible": intc_compat,
                "reg_bytes": len(intc_props.get("reg", b"")),
                "has_all_required_props": not missing_props,
            }

    return {
        "sha256": sha256_bytes(blob),
        "size": len(blob),
        "model": model,
        "compatible": compatible,
        "window_size": hex(window_size) if window_size is not None else None,
        "arm_io_ranges_has_0x1700000000": ranges_has_gic,
        "intc": intc_summary,
        "passed": len(failures) == 0,
        "failures": failures,
    }


def compare_intc_with_baseline(target_blob: bytes, baseline_blob: bytes) -> list[str]:
    """Fail if /arm-io/intc or /arm-io/ranges drifted from the locked baseline ADT."""
    t_root = parse_adt(target_blob)
    b_root = parse_adt(baseline_blob)

    def extract_arm_io(root: tuple[dict[str, bytes], list[Any]]) -> tuple[bytes, dict[str, bytes]]:
        for c in root[1]:
            if node_name(c) == "arm-io":
                ranges_raw = c[0].get("ranges", b"")
                intc_props: dict[str, bytes] = {}
                for gc in c[1]:
                    if node_name(gc) == "intc":
                        intc_props = gc[0]
                return ranges_raw, intc_props
        return b"", {}

    t_ranges, t_intc = extract_arm_io(t_root)
    b_ranges, b_intc = extract_arm_io(b_root)
    diffs: list[str] = []
    if t_ranges != b_ranges:
        diffs.append("/arm-io/ranges differs from locked baseline ADT")
    for k in REQUIRED_INTC_PROPS:
        if t_intc.get(k) != b_intc.get(k):
            diffs.append(f"/arm-io/intc/{k} differs from locked baseline ADT")
    return diffs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify TB710FU ADT identity and /arm-io/intc invariants.")
    ap.add_argument("--adt", required=True, type=Path, help="Path to ADT binary blob to verify.")
    ap.add_argument("--baseline-adt", type=Path, default=None, help="Optional locked baseline ADT for /arm-io/intc delta check.")
    ap.add_argument("--require-model", default=None, help="Optional exact root model string to require.")
    ap.add_argument("--json-out", type=Path, default=None, help="Optional path to write JSON report.")
    args = ap.parse_args(argv)

    if not args.adt.is_file():
        print(f"FAIL: ADT file not found: {args.adt}", file=sys.stderr)
        return 2

    blob = args.adt.read_bytes()
    try:
        report = inspect_adt(blob, require_model=args.require_model)
    except ValueError as exc:
        print(f"FAIL: ADT parse error: {exc}", file=sys.stderr)
        return 2

    if args.baseline_adt is not None:
        if not args.baseline_adt.is_file():
            print(f"FAIL: baseline ADT not found: {args.baseline_adt}", file=sys.stderr)
            return 2
        baseline_diffs = compare_intc_with_baseline(blob, args.baseline_adt.read_bytes())
        report["baseline_adt_sha256"] = sha256_bytes(args.baseline_adt.read_bytes())
        report["baseline_diffs"] = baseline_diffs
        if baseline_diffs:
            report["failures"].extend(baseline_diffs)
            report["passed"] = False

    if args.json_out is not None:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if not report["passed"]:
        print(f"FAIL: ADT verification failed for {args.adt}:", file=sys.stderr)
        for item in report["failures"]:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(
        f"PASS: ADT {args.adt.name} sha256={report['sha256'][:16]}... "
        f"model={report['model']!r} intc={report['intc']['path']} ({','.join(report['intc']['compatible'])})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
