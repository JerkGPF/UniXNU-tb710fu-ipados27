#!/usr/bin/env python3
"""L0 baseline lock verifier and build-receipt.json emitter for TB710FU.

Fail-fast rules:
- Reads manifests/baseline.lock.json (no hardcoded local paths).
- Requires explicit --base-dir or UNIXNU_BASELINE_DIR (never implicitly falls back to out/).
- Verifies SHA-256 and byte size of every locked required baseline artifact.
- Enforces explicit --adt-vendor decoupling: its SHA-256 MUST match adt_vendor_boot
  and MUST NOT equal avb_base_vendor_boot.
- Runs L0 /arm-io/intc ADT hard assertions via verify_adt.py.
- Emits build-receipt.json recording full provenance on success.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from verify_adt import inspect_adt

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LOCK = REPO_ROOT / "manifests" / "baseline.lock.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def git_head_short() -> str:
    try:
        r = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        )
        return r.stdout.strip()
    except Exception:
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify locked L0 baseline inputs and emit build-receipt.json.")
    ap.add_argument("--lock", type=Path, default=DEFAULT_LOCK, help="Path to manifests/baseline.lock.json.")
    ap.add_argument(
        "--base-dir",
        type=Path,
        default=None,
        help="Root directory containing read-only baseline artifacts (or set UNIXNU_BASELINE_DIR).",
    )
    ap.add_argument(
        "--adt-vendor",
        type=Path,
        default=None,
        help="Explicit --adt-vendor image path; if omitted, uses locked adt_vendor_boot inside --base-dir.",
    )
    ap.add_argument(
        "--adt",
        type=Path,
        default=None,
        help="Optional candidate ADT blob to verify; defaults to locked adt_blob inside --base-dir.",
    )
    ap.add_argument(
        "--include-optional",
        action="store_true",
        help="Also verify optional artifacts listed in baseline.lock.json.",
    )
    ap.add_argument(
        "--receipt-out",
        type=Path,
        default=None,
        help="Output path for build-receipt.json.",
    )
    args = ap.parse_args(argv)

    base_dir = args.base_dir
    if base_dir is None:
        env_dir = os.environ.get("UNIXNU_BASELINE_DIR", "").strip()
        if not env_dir:
            print(
                "FAIL: --base-dir (or UNIXNU_BASELINE_DIR) is required; implicit out/ fallback is forbidden.",
                file=sys.stderr,
            )
            return 2
        base_dir = Path(env_dir)

    if not base_dir.is_dir():
        print(f"FAIL: baseline directory does not exist: {base_dir}", file=sys.stderr)
        return 2

    if not args.lock.is_file():
        print(f"FAIL: lock manifest not found: {args.lock}", file=sys.stderr)
        return 2

    lock = json.loads(args.lock.read_text(encoding="utf-8"))
    artifacts: dict[str, Any] = lock.get("artifacts", {})
    failures: list[str] = []
    verified: dict[str, dict[str, Any]] = {}

    for key, spec in artifacts.items():
        role = spec.get("role", "required")
        if role != "required" and not args.include_optional:
            continue
        rel = spec["relative_path"]
        target = base_dir / rel
        if not target.is_file():
            failures.append(f"[{key}] missing file: {rel}")
            continue
        actual_size = target.stat().st_size
        actual_sha = sha256_file(target)
        if actual_size != spec["size"]:
            failures.append(f"[{key}] size drift: got {actual_size}, locked {spec['size']}")
        if actual_sha != spec["sha256"]:
            failures.append(f"[{key}] sha256 drift: got {actual_sha[:16]}..., locked {spec['sha256'][:16]}...")
        verified[key] = {
            "relative_path": rel,
            "size": actual_size,
            "sha256": actual_sha,
            "ok": actual_size == spec["size"] and actual_sha == spec["sha256"],
        }

    # Explicit --adt-vendor invariant check (prevents pl113-pl122 silent fallback to avb_base_vendor_boot)
    adt_vendor_spec = artifacts.get("adt_vendor_boot")
    avb_vendor_spec = artifacts.get("avb_base_vendor_boot")
    if adt_vendor_spec and avb_vendor_spec:
        adt_vendor_path = args.adt_vendor or (base_dir / adt_vendor_spec["relative_path"])
        if not adt_vendor_path.is_file():
            failures.append(f"[--adt-vendor] file not found: {adt_vendor_path}")
        else:
            adt_vendor_sha = sha256_file(adt_vendor_path)
            if adt_vendor_sha == avb_vendor_spec["sha256"]:
                failures.append(
                    "[--adt-vendor] FORBIDDEN: matches avb_base_vendor_boot (no /arm-io/intc); "
                    "must use locked adt_vendor_boot"
                )
            elif adt_vendor_sha != adt_vendor_spec["sha256"]:
                failures.append(
                    f"[--adt-vendor] sha256 drift: got {adt_vendor_sha[:16]}..., "
                    f"locked {adt_vendor_spec['sha256'][:16]}..."
                )

    # Verify ADT blob (/arm-io/intc hard assertions)
    adt_report: dict[str, Any] | None = None
    adt_path = args.adt
    if adt_path is None and "adt_blob" in artifacts:
        adt_path = base_dir / artifacts["adt_blob"]["relative_path"]
    if adt_path is not None:
        if not adt_path.is_file():
            failures.append(f"[--adt] file not found: {adt_path}")
        else:
            try:
                adt_report = inspect_adt(adt_path.read_bytes())
                if not adt_report["passed"]:
                    failures.extend(f"[adt] {m}" for m in adt_report["failures"])
            except ValueError as exc:
                failures.append(f"[adt] parse error: {exc}")

    receipt = {
        "schema_version": 1,
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "repo_commit": git_head_short(),
        "lock_sha256": sha256_file(args.lock),
        "board": lock.get("board"),
        "soc": lock.get("soc"),
        "os_profile": lock.get("os_profile"),
        "upstream_unixnu_commit": lock.get("upstream_unixnu_commit"),
        "upstream_xnu_commit": lock.get("upstream_xnu_commit"),
        "verified_artifacts": verified,
        "adt_verification": adt_report,
        "passed": len(failures) == 0,
        "failures": failures,
    }

    if args.receipt_out is not None:
        args.receipt_out.parent.mkdir(parents=True, exist_ok=True)
        args.receipt_out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if failures:
        print("FAIL: L0 baseline verification failed:", file=sys.stderr)
        for item in failures:
            print(f"  - {item}", file=sys.stderr)
        return 1

    print(
        f"PASS: L0 baseline verified ({len(verified)} artifacts, /arm-io/intc OK, "
        f"lock={receipt['lock_sha256'][:12]}...)"
    )
    if args.receipt_out is not None:
        print(f"RECEIPT: {args.receipt_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
