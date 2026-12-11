#!/usr/bin/env python3
"""Build the vendor_boot payload FAT with an LZMA-compressed kernel.

Why this exists
---------------
`unixnu payload` copies the prelinked kernel verbatim into
`EFI/UniXNU/Payloads/kernel.macho` and then refuses to publish the volume when the
file set exceeds `[payload] size_mib`. On this board that limit is real and tight:

  vendor_boot_a = 24576 sectors x 4096 = 96 MiB  (device GPT, from the 9008 backup)
  86 MiB payload + ~10 MiB stock ramdisk/DTB/vbmeta/AVB signature = 96 MiB
  the prelinked kernel is well over 86 MiB raw, ~22.5 MiB as LZMA_ALONE

DarwinBoot expands an LZMA_ALONE kernel when the firmware carries
`firmware/patches/0002-darwinboot-lzma-kernel.patch` (applied by
`tools/ci_firmware.py build --lzma`). It recognises the payload by the 0x5D
properties byte, so the volume can simply carry the compressed file under the
same name.

What this does (never touches the device)
-----------------------------------------
  1. runs `unixnu payload`, tolerating its size refusal, so payload.py has
     already populated `<work>/payload/stage` exactly as it would normally
  2. compresses `stage/EFI/UniXNU/Payloads/kernel.macho` to LZMA_ALONE with the
     same filters the baseline packager used, keeping the raw file beside it
  3. rebuilds the FAT volume at `[payload] size_mib` with the same mformat/mcopy
     flags payload.py uses (same label, same volume id, mtimes at EPOCH)
  4. writes `payload-lzma.json` with sizes and hashes of everything published

Usage
-----
    tools/pack-payload-lzma.py                       # build (runs unixnu payload)
    tools/pack-payload-lzma.py --no-run              # reuse an existing stage
    tools/pack-payload-lzma.py --check               # report only, publish nothing

The platform seed still comes from the environment (`UNIXNU_UNIQUE_CHIP_ID`) or
`--unique-chip-id`, and is never stored in the repository.
"""
from __future__ import annotations

import argparse
import json
import lzma
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

EPOCH = 315532800  # 1980-01-01, the first FAT timestamp; keeps the volume reproducible
VOLUME_ID = "53484e47"  # same -N value payload.py passes to mformat
# The baseline packager's filters; DarwinBoot only requires FORMAT_ALONE + 0x5D.
LZMA_FILTERS = [{"id": lzma.FILTER_LZMA1, "dict_size": 8 << 20, "lc": 3, "lp": 0, "pb": 2, "preset": 6}]

HERE = Path(__file__).resolve().parent


def die(message: str) -> "NoReturn":  # noqa: F821
    print(f"pack-payload-lzma: {message}", file=sys.stderr)
    raise SystemExit(1)


def read_board(device: Path) -> dict:
    try:
        import tomllib
    except ModuleNotFoundError:  # Python < 3.11
        die("需要 Python 3.11+（tomllib）")
    with (device / "board.toml").open("rb") as stream:
        return tomllib.load(stream)


def find_core(device: Path) -> Path:
    """The framework checkout: board.toml [package] unixnu, else ../UniXNU."""
    import tomllib
    with (device / "board.toml").open("rb") as stream:
        package = tomllib.load(stream).get("package", {})
    given = package.get("unixnu")
    candidate = (device / given).resolve() if given else device.parent / "UniXNU"
    if not (candidate / "unixnu").is_file():
        die(f"找不到 UniXNU 框架：{candidate}（board.toml [package] unixnu）")
    return candidate


def find_work(core: Path, os_profile: str) -> Path:
    """Newest build directory holding either a stage tree or a kernel image."""
    roots = [p for p in (core / "out").glob("*/*/*") if p.is_dir()]
    hits = [p for p in roots if (p / "payload" / "stage").is_dir() or (p / "kernel" / "kernel.macho").is_file()]
    if not hits:
        die(f"{core/'out'} 下没有构建产物；先跑 unixnu build kernel / payload")
    preferred = [p for p in hits if os_profile and os_profile in str(p)]
    pool = preferred or hits
    return max(pool, key=lambda p: p.stat().st_mtime)


def run_payload(core: Path, device: Path, os_profile: str, seed: str | None) -> int:
    command = [sys.executable, str(core / "unixnu"), "payload", "-D", str(device), "--os", os_profile]
    if seed:
        command += ["--unique-chip-id", seed]
    env = dict(os.environ)
    if seed:
        env["UNIXNU_UNIQUE_CHIP_ID"] = seed
    print("运行:", " ".join(command), flush=True)
    return subprocess.run(command, cwd=core, env=env).returncode


def compress_in_place(kernel: Path, raw_copy: Path) -> dict:
    data = kernel.read_bytes()
    if data[:1] == b"\x5d":
        return {"already_compressed": True, "raw_bytes": None, "encoded_bytes": len(data)}
    if not raw_copy.is_file():
        raw_copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(kernel, raw_copy)
    encoded = lzma.compress(data, format=lzma.FORMAT_ALONE, filters=LZMA_FILTERS)
    if encoded[:1] != b"\x5d":
        die(f"压缩结果首字节是 {encoded[:1]!r}，不是 LZMA_ALONE 的 0x5D")
    if len(encoded) >= len(data):
        die(f"压缩没有变小（{len(data)} -> {len(encoded)}），拒绝发布")
    kernel.write_bytes(encoded)
    return {"already_compressed": False, "raw_bytes": len(data), "encoded_bytes": len(encoded)}


def stage_files(stage: Path) -> list[Path]:
    return [p for p in stage.rglob("*") if p.is_file()]


def publish_fat(stage: Path, image: Path, label: str, size_mib: int) -> dict:
    for name in ("mformat", "mcopy"):
        if not shutil.which(name):
            die(f"缺少 {name}：brew install mtools / apt install mtools")
    # Same normalisation payload.py does before sizing the volume.
    for path in [stage, *stage.rglob("*")]:
        try:
            os.utime(path, (EPOCH, EPOCH))
        except OSError:
            pass
    files = stage_files(stage)
    content = sum(p.stat().st_size for p in files)
    if content > size_mib * 1024 * 1024:
        die(f"stage 仍是 {content >> 20} MiB，超过 size_mib={size_mib} MiB；"
            f"压缩没生效，或 seed/trust/addon 太大")
    env = dict(os.environ, MTOOLS_SKIP_CHECK="1", TZ="UTC")
    image.parent.mkdir(parents=True, exist_ok=True)
    sectors = size_mib * 2048
    with tempfile.TemporaryDirectory(prefix=".payload-", dir=image.parent) as scratch:
        candidate = Path(scratch) / image.name
        subprocess.run(["mformat", "-C", "-F", "-T", str(sectors), "-v", label,
                        "-N", VOLUME_ID, "-i", str(candidate), "::"], env=env, check=True)
        for entry in sorted(stage.iterdir()):
            subprocess.run(["mcopy", "-i", str(candidate), "-s", "-Q", "-m", str(entry), "::/"], env=env, check=True)
        produced = candidate.stat().st_size
        if produced != size_mib * 1024 * 1024:
            die(f"生成的卷 {produced} B，不等于 size_mib={size_mib} MiB")
        os.replace(candidate, image)
    return {"image": str(image), "image_bytes": image.stat().st_size, "content_bytes": content,
            "files": {str(p.relative_to(stage)): p.stat().st_size for p in files}}


def main() -> int:
    device_default = HERE.parent
    ap = argparse.ArgumentParser(description="把 payload 里的内核压成 LZMA_ALONE 并重建 vendor_boot 用的 FAT 卷")
    ap.add_argument("--device", type=Path, default=device_default, help="设备仓根（默认本工程）")
    ap.add_argument("--core", type=Path, help="UniXNU 框架根（默认按 board.toml [package] unixnu）")
    ap.add_argument("--os", dest="os_profile", help="OS profile（默认 board.toml 的 os_profile）")
    ap.add_argument("--work", type=Path, help="构建输出目录（默认自动找最新）")
    ap.add_argument("--size-mib", type=int, help="payload 卷大小（默认 board.toml [payload] size_mib）")
    ap.add_argument("--label", help="FAT 卷标（默认 board.toml [payload] volume，否则 UNIXNU）")
    ap.add_argument("--unique-chip-id", help="平台种子；默认取环境变量 UNIXNU_UNIQUE_CHIP_ID")
    ap.add_argument("--no-run", action="store_true", help="不跑 unixnu payload，复用现有 stage")
    ap.add_argument("--check", action="store_true", help="只检查并打印，不压缩也不发布")
    args = ap.parse_args()

    device = args.device.resolve()
    board = read_board(device)
    spec = board.get("payload") or die("board.toml 没有 [payload]")
    os_profile = args.os_profile or board.get("board", {}).get("os_profile") or "ipados-27.0.1-24A446"
    size_mib = args.size_mib or int(spec.get("size_mib", 86))
    label = (args.label or spec.get("volume") or "UNIXNU")[:11]
    core = (args.core or find_core(device)).resolve()
    work = (args.work or find_work(core, os_profile)).resolve()
    stage = work / "payload" / "stage"
    payloads = stage / "EFI" / "UniXNU" / "Payloads"
    kernel = payloads / "kernel.macho"
    image = work / "payload" / "payload.img"
    raw_copy = work / "payload" / "kernel.raw.macho"

    print(f"device {device}\ncore   {core}\nwork   {work}\nvolume {label} {size_mib} MiB")
    if not args.no_run and not args.check:
        code = run_payload(core, device, os_profile, args.unique_chip_id or os.environ.get("UNIXNU_UNIQUE_CHIP_ID"))
        if code != 0:
            print(f"unixnu payload 退出码 {code}；若只是 size_mib 拒绝，stage 已就绪，继续压缩", flush=True)
    if not stage.is_dir():
        die(f"没有 stage 目录：{stage}（先跑 unixnu payload，或去掉 --no-run）")
    if not kernel.is_file():
        die(f"stage 里没有内核：{kernel}")

    raw_bytes = kernel.stat().st_size
    already = kernel.read_bytes()[:1] == b"\x5d"
    budget = size_mib * 1024 * 1024
    others = sum(p.stat().st_size for p in stage_files(stage) if p.name != "kernel.macho")
    estimate = (raw_bytes if already else 0) or None
    print(f"内核 {raw_bytes / 2**20:.1f} MiB（{'已是 LZMA' if already else '未压缩'}），"
          f"其它文件 {others / 2**20:.1f} MiB，卷上限 {size_mib} MiB")
    if estimate is None and raw_bytes + others <= budget:
        print("注意：未压缩也装得下，本工具仍会压缩（DarwinBoot 需已打 0002 补丁）")
    if args.check:
        print("--check：只报告，不压缩、不发布。")
        return 0

    report = {"kernel": compress_in_place(kernel, raw_copy)}
    report["kernel"]["stage_bytes_after"] = kernel.stat().st_size
    report["volume"] = publish_fat(stage, image, label, size_mib)
    report["size_mib"] = size_mib
    report["label"] = label
    (work / "payload" / "payload-lzma.json").write_text(json.dumps(report, indent=2) + "\n")

    k = report["kernel"]
    print(f"\n内核 {k['raw_bytes'] or '?'} -> {k['encoded_bytes']} B"
          f"（{k['encoded_bytes'] / 2**20:.2f} MiB）")
    print(f"卷   {report['volume']['image']}（{report['volume']['image_bytes'] / 2**20:.0f} MiB，"
          f"内容 {report['volume']['content_bytes'] / 2**20:.2f} MiB）")
    print(f"报告 {work / 'payload' / 'payload-lzma.json'}")
    print("\n下一步：vendor_boot --stock <备份的 vendor_boot_a.bin>，再用 testkey 重签；"
          "固件必须用 ci_firmware.py build --lzma 构建，否则 DarwinBoot 不认 LZMA。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
