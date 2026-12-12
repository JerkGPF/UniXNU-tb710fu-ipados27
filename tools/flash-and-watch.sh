#!/bin/bash
# One command that takes the tablet from Android to "iPadOS 27 boot log captured".
#
# RUN THIS FROM YOUR OWN SHELL, NOT FROM THE AGENT.
#   bash tools/flash-and-watch.sh                       # dry-run only, writes nothing
#   bash tools/flash-and-watch.sh --write               # actually flashes
#   bash tools/flash-and-watch.sh --write --capture 180 # ... and records 3 min of console
#
# WHY IT CANNOT RUN FROM THE AGENT
#   The agent's process lives in a mount namespace whose /dev is a 32 MB tmpfs
#   overlaid on devtmpfs (mountinfo: 0:113 tmpfs size=32768k uid=1000). The real
#   devtmpfs (0:7) is in your namespace. Root in your namespace can mknod
#   /dev/bus/usb/001/008; the agent still sees no /dev/bus/usb at all, and with
#   CapEff=0 plus NoNewPrivs=1 it cannot nsenter into yours. So libusb - and with
#   it edl, pyusb and fastboot - only works from your side. On the real devtmpfs
#   the kernel creates those nodes itself, so nothing has to be prepared first.
#
# WHAT IT DOES, IN ORDER
#   1. preflight: flash plan, the three image files, the rollback trio, edl, loader
#   2. put the tablet in 9008 (adb reboot edl - verified to work on this unit)
#   3. edl - full validation of the plan against the real GPT, writing nothing
#   4. only with --write: the flash itself, after an explicit typed confirmation
#   5. reconnect and capture the CDC console, which is this kernel's only console
#
# ROLLBACK
#   The flasher reads the current contents of every partition it is about to
#   overwrite before the first byte (logs/edl-current-<time>/). The factory
#   images are also in .local/stock/:
#       abl_a.bin  vbmeta_a.bin  vendor_boot_a.bin
#   Writing all four back restores Android. Writing only the last two leaves a
#   testkey-only ABL paired with a Lenovo-signed vbmeta, and leaves Android
#   in boot - neither side boots.

set -u

HERE=$(cd "$(dirname "$0")/.." && pwd)
PLAN=""
WRITE=0
CAPTURE=120
WAIT_EDL=90
WAIT_CDC=180

while [ $# -gt 0 ]; do
  case "$1" in
    --plan) PLAN="$2"; shift 2;;
    --write) WRITE=1; shift;;
    --capture) CAPTURE="$2"; shift 2;;
    --wait-edl) WAIT_EDL="$2"; shift 2;;
    --wait-cdc) WAIT_CDC="$2"; shift 2;;
    -h|--help) sed -n '2,40p' "$0"; exit 0;;
    *) echo "未知参数: $1" >&2; exit 2;;
  esac
done

say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
warn() { printf '\033[33m   %s\033[0m\n' "$*"; }
die() { printf '\033[31m   %s\033[0m\n' "$*" >&2; exit 1; }

if [ -z "$PLAN" ]; then
  for candidate in "$HERE/out/tb710fu-ipados27/flash-plan.json" \
                   "$HERE/flash-plan.json" "$HERE/tools/flash-plan.example.json"; do
    [ -f "$candidate" ] && { PLAN="$candidate"; break; }
  done
fi

# ---------------------------------------------------------------- 1. preflight
say "1/5 前置检查"

[ -n "$PLAN" ] && [ -f "$PLAN" ] || die "找不到 flash-plan.json：先跑 tools/build-flashable.py"
echo "   计划: $PLAN"

python3 - "$PLAN" <<'PY' || exit 1
import json, sys, pathlib
plan = json.loads(pathlib.Path(sys.argv[1]).read_text())
images = [i for i in (plan.get('images') or []) if i.get('image')]
if not images:
    sys.exit('   计划里没有带 image 的条目（模板文件不能直接刷）')
print(f"   槽位: {plan.get('slot', '?')}   分区: {len(images)}")
missing = 0
for item in images:
    p = pathlib.Path(item['image'])
    if not p.is_absolute():
        p = (pathlib.Path(sys.argv[1]).parent / p).resolve()
    if p.is_file():
        print(f"   ok    {item['partition']:16} {p.stat().st_size/2**20:8.2f} MiB  {p}")
    else:
        print(f"   MISS  {item['partition']:16} {p}")
        missing += 1
if missing:
    sys.exit(f'\n   {missing} 个镜像不存在')
PY

for f in abl_a.bin vbmeta_a.bin vendor_boot_a.bin; do
  [ -f "$HERE/.local/stock/$f" ] || warn "缺少回滚材料 .local/stock/$f"
done
[ -f "$HERE/.local/stock/abl_a.bin" ] || die "没有 abl_a 回滚镜像，写 abl 风险不可接受"

# Prefer the fixed bkerler/edl from repo/edl. The pip-installed edlclient 3.62
# hangs forever in Sahara configure (bug: `tmp == b"" in rdata` is always False),
# seen 2026-12-12. The wrapper runs repo/edl/edl.py with the python that has the
# deps. Fall back to the pip edl only if the wrapper is absent.
NEW_EDL="$HERE/../tb710fu-hyperos/tools/edl-new"
if [ -x "$NEW_EDL" ]; then
  EDL="$NEW_EDL"
else
  EDL=$(command -v edl || echo "$HOME/.local/bin/edl")
fi
[ -x "$EDL" ] || die "找不到 edl（pip 装 edlclient 后应在 ~/.local/bin/edl）"
export EDL
echo "   edl: $EDL"

LOADER=$(find "$HERE/../tb710fu-hyperos/firmware" -name '*.melf' 2>/dev/null | head -1)
[ -n "$LOADER" ] || die "找不到 firehose loader（*.melf）"
echo "   loader: $(basename "$LOADER")"

# USB access check. devtmpfs in your namespace normally has the nodes already.
if [ -r /dev/bus/usb ] 2>/dev/null; then
  echo "   /dev/bus/usb 可读"
else
  warn "/dev/bus/usb 不可读。若 edl 报权限错误，先执行一次："
  warn "  sudo chmod -R a+rw /dev/bus/usb"
fi

# ---------------------------------------------------------------- 2. into EDL
say "2/5 让平板进入 9008"

state() {
  if lsusb 2>/dev/null | grep -qi '05c6:9008'; then echo edl; return; fi
  if lsusb 2>/dev/null | grep -qi '1209:0001'; then echo cdc; return; fi
  if timeout 8 adb get-state >/dev/null 2>&1; then echo android; return; fi
  echo none
}

ST=$(state)
echo "   当前状态: $ST"

if [ "$ST" = android ]; then
  timeout 20 adb reboot edl || die "adb reboot edl 失败（改用：关机后按住两个音量键再插线）"
  ST=none
fi

if [ "$ST" != edl ]; then
  i=0
  while [ "$i" -lt "$WAIT_EDL" ]; do
    sleep 2; i=$((i + 2))
    if [ "$(state)" = edl ]; then ST=edl; break; fi
  done
fi
[ "$ST" = edl ] || die "等了 ${WAIT_EDL}s 仍未进入 9008。手动方式：关机，按住两个音量键，插 USB"
echo "   9008 已就绪"

# ------------------------------------------------------- 3. validate (no write)
say "3/5 对着真实 GPT 校验计划（不写入）"
# NOTE: never call bare "$EDL" here - with no args edlclient drops into an
# interactive shell and hangs forever (seen 2026-12-12, held the USB node open
# and blocked the real validation). edl-flash-ipados.py opens the device itself.
python3 "$HERE/tools/edl-flash-ipados.py" --plan "$PLAN" \
  --hyperos "$HERE/../tb710fu-hyperos" --dry-run || die "校验失败，未写入任何东西"

if [ "$WRITE" != 1 ]; then
  say "dry-run 结束"
  echo "   校验全绿。确认无误后加 --write 真正刷入："
  echo "     bash tools/flash-and-watch.sh --write"
  exit 0
fi

# ---------------------------------------------------------------- 4. flash
say "4/5 写入（这是唯一会改设备的步骤）"
warn "A 槽四件套：abl_a -> boot_a -> vendor_boot_a -> vbmeta_a，必须一次写完再复位。"
warn "回滚：.local/stock/ 里的四个原厂镜像一起写回，缺一个都起不来。"
printf '\n   确认请输入 WRITE-ABL：' 
read -r answer
[ "$answer" = "WRITE-ABL" ] || { echo "   已取消，未写入。"; exit 2; }

python3 "$HERE/tools/edl-flash-ipados.py" --plan "$PLAN" \
  --hyperos "$HERE/../tb710fu-hyperos" --yes || die "刷写失败。看 logs/edl-*.log；必要时进 9008 写回 .local/stock 三个镜像"
echo "   写入完成，设备已复位"

# ---------------------------------------------------------------- 5. console
say "5/5 抓内核控制台（CDC-ACM，本板没有物理 UART）"
mkdir -p "$HERE/logs"
LOG="$HERE/logs/console-$(date +%Y%m%d-%H%M%S).log"
i=0
while [ "$i" -lt "$WAIT_CDC" ]; do
  if [ "$(state)" = cdc ]; then
    echo "   CDC 已枚举，开始记录（停止条件：空闲 $CAPTURE s 或 Ctrl-C）"
    python3 "$HERE/tools/cdc-console.py" --log "$LOG" --idle-after "$CAPTURE" || true
    echo "   日志: $LOG"
    exit 0
  fi
  # Still in Android means the kernel never took over - that is itself a result.
  if [ "$(state)" = android ]; then
    sleep 3; i=$((i + 3)); continue
  fi
  sleep 3; i=$((i + 3))
done

say "没有出现 CDC 控制台"
ST=$(state)
case "$ST" in
  android) echo "   平板回到了 Android：内核在挂根前就退出了，ABL 回落到 B 槽。"
           echo "   这正是“还没进入内核 main”的信号。下一步看 logs/edl-*.log 的写入校验。" ;;
  edl)     echo "   停在 9008：刷写后没有复位。执行 $EDL reset 释放。" ;;
  none)    echo "   USB 上什么都没有：内核可能在 CDC 初始化前就死了（本次移植最需要担心的那一种）。"
           echo "   只能手动：长按电源 15s 回到 Android，然后重跑本脚本。" ;;
  cdc)     echo "   CDC 在等待期间才出现，重跑一次本脚本的第 5 步即可。" ;;
esac
exit 1
