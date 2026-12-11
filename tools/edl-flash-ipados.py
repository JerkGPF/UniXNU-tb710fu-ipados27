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


def read_plan(path: Path) -> list[dict]:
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
        if not part or not img:
            sys.exit(f"{path}: 条目缺少 partition/image: {entry}")
        p = Path(img)
        if not p.is_absolute():
            p = (path.parent / p).resolve()
        if not p.is_file():
            sys.exit(f"镜像不存在：{p}（分区 {part}）")
        out.append({"partition": part, "image": p})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="EDL 写入 iPadOS 启动链分区（读回校验）")
    ap.add_argument("--plan", type=Path, required=True, help="flash-plan.json")
    ap.add_argument("--hyperos", type=Path, default=DEFAULT_HYPEROS, help="tb710fu-hyperos 仓库根")
    ap.add_argument("--loader", help="9008 firehose 加载器（默认自动查找）")
    ap.add_argument("--dry-run", action="store_true", help="连上平板完整校验并打印计划，不写入")
    ap.add_argument("--yes", action="store_true", help="不交互确认（自动化循环用）")
    ap.add_argument("--no-reset", action="store_true", help="写完后留在 9008")
    ap.add_argument("--save-current", type=Path,
                    help="写之前把这些分区现在的镜像读出来存到这里（回滚用；默认 logs/edl-current-<时间>）")
    ap.add_argument("--no-save-current", action="store_true",
                    help="不保存当前镜像（不推荐：写 A 槽后没有原厂镜像就回不去了）")
    args = ap.parse_args()

    flash, sources = load_tb(args.hyperos)
    plan = read_plan(args.plan)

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
    src = sources.EdlSource(loader, log)

    writer = flash.Writer(src, str(work))

    # Validate everything before the first byte: target() does GPT/overlap/fit checks.
    resolved = []
    for item in plan:
        p = flash.target(src, item["partition"], item["image"].stat().st_size)
        resolved.append((item, p))
        print(f"  校验 {item['partition']}: LUN {p['lun']} 扇区 {p['start']} 容量 {p['bytes'] / 2**20:.1f} MiB")

    if args.dry_run:
        print("dry-run：全部校验通过，未写入。")
        return 0

    if not args.yes:
        word = "WRITE"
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
            path = saved / f"{name}.img"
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
