#!/bin/bash
# Create /dev/bus/usb nodes for the USB devices currently on the bus.
#
# WHY THIS EXISTS
#   This container's /dev is a 32 MB tmpfs with only null/zero/tty/urandom/
#   random/full. There is no devtmpfs populating /dev/bus/usb, and modern Linux
#   has no "usbfs" filesystem type to mount (mount -t usbfs fails with
#   "unknown filesystem type"), so libusb - and therefore edl/pyusb/fastboot -
#   cannot open any device. adb works only because its server runs outside this
#   container.
#
#   The nodes are ordinary character devices: usb_device major 189, minor
#   (bus - 1) * 128 + devnum. They only need creating once per enumeration.
#
# RUN IT AS ROOT, FROM YOUR OWN SHELL:
#   sudo bash tools/setup-usb-nodes.sh
#
# The agent's process runs with NoNewPrivs=1 and CapEff=0, so it cannot do this
# itself even with a password: sudo exits before it ever asks.
#
# RE-RUN when the tablet re-enumerates (any replug, or switching between the
# Android identity 17ef:7f58, EDL 05c6:9008 and the kernel console 1209:0001),
# because devnum changes. Nodes for stale devices are harmless; they simply
# point at nothing.

set -eu

SELF=$(readlink -f "$0")

if [ "$(id -u)" != 0 ]; then
  echo "需要 root：sudo bash $0" >&2
  exit 1
fi

if [ "${1:-}" = "--watch" ]; then
  # Keep the nodes in step with enumeration. The tablet changes identity several
  # times per cycle (Android 17ef:7f58 -> EDL 05c6:9008 -> CDC console ->
  # possibly back), and each identity has a different devnum, so a one-shot run
  # goes stale. Leave this running in the background and every phase has nodes.
  echo "watch 模式：每 2 秒同步一次 usb 节点（Ctrl-C 或 kill 停止）"
  while true; do
    "$SELF" >/dev/null 2>&1 || true
    sleep 2
  done
fi

mkdir -p /dev/bus/usb
found=0

for d in /sys/bus/usb/devices/*/; do
  [ -r "$d/idVendor" ] || continue
  vid=$(cat "$d/idVendor" 2>/dev/null) || continue
  pid=$(cat "$d/idProduct" 2>/dev/null) || continue
  bus=$(cat "$d/busnum" 2>/dev/null) || continue
  dev=$(cat "$d/devnum" 2>/dev/null) || continue
  [ -n "$bus" ] && [ -n "$dev" ] || continue

  dir=$(printf '/dev/bus/usb/%03d' "$bus")
  node=$(printf '%s/%03d' "$dir" "$dev")
  # usb_device major 189, minor (busnum - 1) * 128 + (devnum - 1): the first
  # device on bus 1 is /dev/bus/usb/001/001 with minor 0, not 1.
  minor=$(( (bus - 1) * 128 + dev - 1 ))

  mkdir -p "$dir"
  if [ ! -e "$node" ]; then
    mknod "$node" c 189 "$minor"
  fi
  chmod 666 "$node"

  case "$vid" in
    17ef) what='tablet (Android)' ;;
    05c6) what='Qualcomm EDL' ;;
    1209) what='CDC console' ;;
    *)    what='' ;;
  esac
  printf '  %s  %s:%s  %s\n' "$node" "$vid" "$pid" "$what"
  found=$((found + 1))
done

echo "创建/刷新了 $found 个节点"

# Quick proof that a non-root process can now open them.
if [ "$found" -gt 0 ]; then
  echo "--- 非 root 访问验证 ---"
  for n in /dev/bus/usb/*/*; do
    [ -e "$n" ] || continue
    if command -v setpriv >/dev/null 2>&1; then
      setpriv --reuid=nobody --regid=nogroup --clear-groups \
        dd if="$n" bs=1 count=0 2>/dev/null && echo "  OK   $n 可读" || echo "  FAIL $n"
    fi
  done
fi

cat <<'EOF'

下一步（任选）：
  - EDL 模式下试只读：   python3 tools/edl-flash-ipados.py --plan <plan> --verify-only
  - 内核起来后读日志：   python3 tools/cdc-console.py --log logs/console.log --idle-after 20
  - 整轮自动循环：       tools/auto-loop.sh --plan <plan> --rounds 1
EOF
