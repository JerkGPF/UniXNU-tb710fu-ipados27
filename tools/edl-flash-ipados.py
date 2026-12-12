#!/usr/bin/env python3
"""Flash a build's images to TB710FU over EDL 9008, with read-back verification.

Why this exists: `tb710fu.py flash` writes a HyperOS/Android package (boot chain +
super + wipe scripts). An iPadOS bring-up only needs the boot-chain partitions this
port owns. The chosen slot is A (vendor_boot_a, vbmeta_a): it is the slot the
device actually boots from, so flashing A is what makes the port take effect.
That also means slot A no longer holds the stock boot image -- keep the G0 backup
(vendor_boot_a.img / vbmeta_a.img) so a rollback is a plain write-back.

This tool never guesses partitions; it takes an explicit plan:

    ./tools/edl-flash-ipados.py --plan artifacts/flash-plan.json --dry-run
    ./tools/edl-flash-ipados.py --plan artifacts/flash-plan.json --yes

plan JSON shape (written by the packaging stage, one entry per partition):

    {"slot": "a",
     "images": [{"partition": "vendor_boot_a", "image": "/abs/or/rel/path.img"},
                {"partition": "vbmeta_a",      "image": "/abs/or/rel/vbmeta.img"}]}

Safety properties (all inherited from the hyperos `tb.flash.Writer`):
  * refuses unique-data partitions (userdata/metadata/...) and any overlap with them
  * checks the image actually fits the partition and is SECTOR-aligned in length
  * reads every write back and compares sha256, aborting without reset on mismatch
  * `--dry-run` connects, validates the whole plan, prints it, writes nothing

This tool never invents images. If the plan is missing or a file is absent it
stops and says so.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_HYPEROS = HERE.parents[1] / "tb710fu-hyperos"


def load_tb(hyperos: Path):
    tools = hyperos / "tools"
    if not (tools / "tb" / "flash.py").is_file():
        sys.exit(f"找不到刷写实现：{tools / 'tb'/'flash.py'}\n"
                 f"用 --hyperos 指向 tb710fu-hyperos 仓库")
    sys.path.insert(0, str(tools))
    from tb import flash, sources  # noqa: E402
    return flash, sources


def read_plan(path: Path, require_images: bool = True) -> list[dict]:
    if not path.is_file():
        sys.exit(f"没有刷写计划：{path}\n"
                 "先跑打包阶段生成 flash-plan.json，或用 --plan 指定；"
                 "本工具不会自己猜要写哪些分区。")
    data = json.loads(path.read_text())
    images = data.get("images") if isinstance(data, dict) else data
    if not images:
        sys.exit(f"{path} 里没有 images 条目")
    out = []
    for entry in images:
        part = entry.get("partition")
        img = entry.get("image")
        if not part:
            sys.exit(f"{path}: 条目缺少 partition: {entry}")
        if not img:
            if require_images:
                sys.exit(f"{path}: 条目缺少 image: {entry}")
            out.append({"partition": part, "image": None})
            continue
        p = Path(img)
        if not p.is_absolute():
            p = (path.parent / p).resolve()
        if not p.is_file():
            sys.exit(f"镜像不存在：{p}（分区 {part}）")
        out.append({"partition": part, "image": p})
    return out


def verify_only(flash, src, plan: list[dict], args) -> int:
    """Read each planned partition and compare it with --compare. Writes nothing."""
    if args.keep_reads:
        reads = args.keep_reads
        reads.mkdir(parents=True, exist_ok=True)
    else:
        reads = Path(tempfile.mkdtemp(prefix="edl-verify-"))
    results, bad = [], 0
    for item in plan:
        name = item["partition"]
        # Same cheap guard as a write: present once, not a unique-data partition.
        flash.target(src, name, 4096)
        path = reads / f"{name}.bin"
        print(f"  读 {name} …", flush=True)
        src.read_partition(name, str(path))
        got = {"bytes": path.stat().st_size, "sha256": flash.file_sha256(path)}
        line = {"partition": name, **got}
        if args.compare:
            expected_path = args.compare / f"{name}.bin"
            if expected_path.is_file():
                want = {"bytes": expected_path.stat().st_size, "sha256": flash.file_sha256(expected_path)}
                line["expected"] = want
                if want["bytes"] == got["bytes"] and want["sha256"] == got["sha256"]:
                    line["verdict"] = "SAME"
                else:
                    line["verdict"] = "DIFF"
                    bad += 1
            else:
                line["verdict"] = "NO-EXPECTED"
        else:
            line["verdict"] = "READ"
        results.append(line)
        mark = {"SAME": "== 与原厂一致", "DIFF": "!! 不一致", "NO-EXPECTED": "?? 对照缺失", "READ": "已读出"}[line["verdict"]]
        print(f"    {name:14} {got['bytes']:>10} B  {got['sha256'][:16]}…  {mark}")

    report = reads / "verify.json"
    report.write_text(json.dumps(results, indent=2) + "\n")
    print(f"\n结果已写入 {report}")
    if args.compare:
        same = sum(1 for r in results if r["verdict"] == "SAME")
        print(f"一致 {same} / 不一致 {bad} / 对照缺失 {sum(1 for r in results if r['verdict']=='NO-EXPECTED')}")
    print("只读模式：没有写入任何分区，平板仍留在 9008（需要退出就断电重插或长按电源）。")
    return 0 if bad == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="EDL 写入 iPadOS 启动链分区（读回校验）")
    ap.add_argument("--plan", type=Path, required=True, help="flash-plan.json")
    ap.add_argument("--hyperos", type=Path, default=DEFAULT_HYPEROS, help="tb710fu-hyperos 仓库根")
    ap.add_argument("--loader", help="9008 firehose 加载器（默认自动查找）")
    ap.add_argument("--dry-run", action="store_true", help="连上平板完整校验并打印计划，不写入")
    ap.add_argument("--yes", action="store_true", help="不交互确认（自动化循环用）")
    ap.add_argument("--no-reset", action="store_true", help="写完后留在 9008")
    ap.add_argument("--verify-only", action="store_true",
                    help="只读：把计划里各分区的现有内容读出来算 sha256 并与 --compare 比对，一个字节都不写")
    ap.add_argument("--compare", type=Path,
                    help="--verify-only 的对照目录：里面按 <分区>.bin 存放期望内容（例如 9008 备份目录）")
    ap.add_argument("--keep-reads", type=Path,
                    help="--verify-only 时把读出的内容留在该目录（默认读到临时目录后删除）")
    ap.add_argument("--save-current", type=Path,
                    help="写之前把这些分区现在的镜像读出来存到这里（回滚用；默认 logs/edl-current-<时间>）")
    ap.add_argument("--no-save-current", action="store_true",
                    help="不保存当前镜像（不推荐：写 A 槽后没有原厂镜像就回不去了）")
    args = ap.parse_args()

    flash, sources = load_tb(args.hyperos)
    plan = read_plan(args.plan, require_images=not args.verify_only)

    if args.verify_only:
        print(f"只读校验 {len(plan)} 个分区（不写入）：")
        for item in plan:
            print(f"  {item['partition']}")
    else:
        print(f"计划写 {len(plan)} 个分区：")
        for item in plan:
            size = item["image"].stat().st_size
            print(f"  {item['partition']:16} <- {item['image']} ({size / 2**20:.2f} MiB)")

    work = Path(os.environ.get("TMPDIR", "/tmp")) / f"edl-ipados-{time.strftime('%Y%m%d-%H%M%S')}"
    work.mkdir(parents=True, exist_ok=True)
    logdir = args.hyperos / "work" / "device"
    logdir.mkdir(parents=True, exist_ok=True)
    log = logdir / f"edl-{time.strftime('%Y%m%d-%H%M%S')}.log"

    loader = sources.find_loader(args.loader)
    print(f"9008 加载器 {loader}\n日志 {log}", flush=True)
    try:
        src = sources.EdlSource(loader, log)
    except sources.SourceError as error:
        print(f"\n没连上 9008：{error}", file=sys.stderr)
        print("平板需要进入 EDL（05c6:9008）后再运行本命令；只读校验同样要求连上设备。", file=sys.stderr)
        return 3

    if args.verify_only:
        return verify_only(flash, src, plan, args)

    writer = flash.Writer(src, str(work))

    # Validate everything before the first byte: target() does GPT/overlap/fit checks.
    resolved = []
    for item in plan:
        p = flash.target(src, item["partition"], item["image"].stat().st_size)
        resolved.append((item, p))
        print(f"  校验 {item['partition']}: LUN {p['lun']} 扇区 {p['start']} 容量 {p['bytes'] / 2**20:.1f} MiB")

    # abl carries the bootloader itself. Writing it while the rest of the plan
    # fails leaves an ABL that trusts only AOSP testkey paired with a stock
    # Lenovo-signed vbmeta, i.e. a device that boots neither. Say so, and make
    # the operator type something they cannot type by reflex.
    touches_abl = any(item["partition"].startswith("abl") for item in plan)

    if args.dry_run:
        if touches_abl:
            print("注意：本计划包含 abl 分区（bootloader 本体）。真写时确认词是 WRITE-ABL。")
        print("dry-run：全部校验通过，未写入。")
        return 0

    if touches_abl:
        print("\n" + "!" * 68)
        print("!! 这个计划会改写 ABL（bootloader 本体）。")
        print("!! 新 ABL 只信任 AOSP testkey；若其余分区没写完就断开，")
        print("!! 平板将无法启动 Android 也无法启动 iPadOS，只能重进 9008 重刷。")
        print("!! 回滚必须四件套一起写回：abl_a + boot_a + vendor_boot_a + vbmeta_a。")
        print("!" * 68)

    if not args.yes:
        word = "WRITE-ABL" if touches_abl else "WRITE"
        print(f"\n即将写入上面 {len(plan)} 个分区。确认请输入 {word}：", end=" ", flush=True)
        if input().strip() != word:
            print("已取消，未写入。")
            return 2

    # Rollback guard: read the partitions we are about to overwrite, before the
    # first write. Slot A is the boot slot, so these images are the only way back
    # to the stock boot chain unless a full 9008 backup is on hand.
    if not args.no_save_current:
        saved = args.save_current or (Path("logs") / f"edl-current-{time.strftime('%Y%m%d-%H%M%S')}")
        saved.mkdir(parents=True, exist_ok=True)
        record = {}
        for item, p in resolved:
            name = item["partition"]
            # Absolute path is required: sources.edl() runs edl with cwd=work/device,
            # so a relative "logs/..." resolves there and edl cannot create the file.
            path = (saved / f"{name}.img").resolve()
            if path.is_file():
                print(f"  已存在，跳过读取 {name}: {path}")
            else:
                print(f"  读出现有 {name}（{p['bytes'] / 2**20:.1f} MiB）-> {path} …", flush=True)
                src.read_partition(name, str(path))
            record[name] = {"bytes": path.stat().st_size, "sha256": flash.file_sha256(path)}
        (saved / "current-images.json").write_text(json.dumps(record, indent=2) + "\n")
        print(f"  现有镜像已存 {saved}（回滚就是把这些文件按同名分区写回）")

    for item, _p in resolved:
        path = item["image"]
        data = path.read_bytes()
        expect = {"bytes": len(data), "sha256": flash.file_sha256(path)}
        writer.write_file(item["partition"], str(path), expect)

    if not args.no_reset:
        try:
            src.reset()
            print("已让平板退出 9008 重启。")
        except sources.SourceError as e:
            print(f"复位失败（拔线长按电源键重启即可）：{e}")
    print("写入完成，全部读回一致。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
