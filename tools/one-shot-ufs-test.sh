#!/bin/bash
# One EDL session: reset the boot_a slot bit, flash the three images, write the
# unixnu volume, then reboot. Designed so a failed boot costs exactly one manual
# 9008 re-entry instead of several.
#
# Order matters:
#   1. GPT first. A failed boot leaves boot_a at 0xF7 (bit7 = unbootable) and ABL
#      then refuses to read the partition at all, so flashing anything after a
#      failure is useless until the bit is cleared.
#   2. boot/vendor_boot/vbmeta through edl-flash-ipados.py, which backs up the
#      current partitions, writes, and reads every byte back.
#   3. unixnu last: it is a plain FAT volume the firmware mounts, not an Android
#      partition with an AVB footer, so it goes through raw sector writes.
set -euo pipefail

CLEAN=${CLEAN:-/home/jerk/Projects/phoneProjects/TB710FU/repo/UniXNU-tb710fu-ipados27-clean}
HYPEROS=${HYPEROS:-/home/jerk/Projects/phoneProjects/TB710FU/repo/tb710fu-hyperos}
EDL=${EDL:-$HYPEROS/tools/edl-new}
LOADER=${LOADER:-$HYPEROS/firmware/lenovo-zuxos-495/xbl_s_devprg_ns.melf}
LUN4_SECTORS=${LUN4_SECTORS:-1048576}
UNIXNU_START=${UNIXNU_START:-7202216}
BATCH=${1:-}

say() { printf '\n== %s\n' "$*"; }
need() { [ -e "$1" ] || { echo "missing: $1" >&2; exit 1; }; }

need "$EDL"; need "$LOADER"

say "步骤 1/4：读 LUN4 GPT 并复位 boot_a 的 bit7"
python3 "$CLEAN/tools/reset-slot-bit.py" --edl "$EDL" --loader "$LOADER" \
        --lun 4 --partition boot_a --value 0x77 --primary-sectors 6 \
        --backup-lba $((LUN4_SECTORS - 5)) --backup-sectors 5 --base-lba $((LUN4_SECTORS - 5))

say "步骤 2/4：刷 boot_a / vendor_boot_a / vbmeta_a（--no-reset：还要写 unixnu）"
cd "$CLEAN"
if [ "${SKIP_FLASH:-0}" = "1" ]; then
  echo "  SKIP_FLASH=1：三件套已在设备上，跳过"
else
  EDL="$EDL" python3 tools/edl-flash-ipados.py --plan "$BATCH" --hyperos "$HYPEROS" --yes --no-reset
fi

say "步骤 3/4：把 unixnu FAT 卷写进 LUN0 的 unixnu 分区"
IMG="$CLEAN/out/unixnu-volume/unixnu-macos.img"
need "$IMG"
SECTORS=$(( $(stat -c%s "$IMG") / 4096 ))
echo "  镜像 $(stat -c%s "$IMG") B = $SECTORS 个 4096B 扇区，写到 LUN0 LBA $UNIXNU_START"
"$EDL" ws "$UNIXNU_START" "$IMG" --lun=0 --loader="$LOADER" --memory=ufs 2>&1 | tail -3
"$EDL" rs "$UNIXNU_START" "$SECTORS" "$CLEAN/out/unixnu-volume/readback.img" --lun=0 --loader="$LOADER" --memory=ufs 2>&1 | tail -2
A=$(sha256sum "$IMG" | cut -d' ' -f1)
B=$(sha256sum "$CLEAN/out/unixnu-volume/readback.img" | cut -d' ' -f1)
[ "$A" = "$B" ] && echo "  回读一致 $(echo "$A" | cut -c1-16)…" || { echo "  回读不一致！" >&2; exit 1; }

say "步骤 4/4：重启（此时三件套与 unixnu 都已就位）"
"$EDL" reset --loader="$LOADER" 2>&1 | tail -2
echo "已发出重启。10 秒后开始判读：出现 18d1:d00d = 掉 fastboot（失败）；无 USB 枚举 = 固件在跑。"
