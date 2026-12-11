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
#   usb_device is character major 189, minor (busnum - 1) * 128 + (devnum - 1):
#   the first device on bus 1 is /dev/bus/usb/001/001 with minor 0.
#
# RUN IT AS ROOT, FROM YOUR OWN SHELL:
#   sudo bash tools/setup-usb-nodes.sh
#   sudo bash tools/setup-usb-nodes.sh --watch          # foreground, keeps in sync
#   sudo setsid bash tools/setup-usb-nodes.sh --watch >/tmp/usb-watch.log 2>&1 </dev/null &
#
# --watch matters because the tablet changes identity several times per cycle
# (Android 17ef:7f58 -> EDL 05c6:9008 -> kernel CDC console 1209:0001) and every
# identity gets a new devnum.
#
# NOTE: the agent cannot run this itself. Its process is NoNewPrivs=1 with
# CapEff=0, so sudo exits before it ever asks for a password.

# Deliberately no `set -e`: one failing device must not kill the watcher.
set -u

SELF=$(readlink -f "$0" 2>/dev/null || echo "$0")

if [ "$(id -u)" != 0 ]; then
  echo "需要 root：sudo bash $SELF" >&2
  exit 1
fi

create_nodes() {
  local bus dev dir node minor vid pid found=0

  if ! mkdir -p /dev/bus/usb 2>/dev/null; then
    echo "$(date +%H:%M:%S) 无法创建 /dev/bus/usb" >&2
    return 1
  fi

  for d in /sys/bus/usb/devices/*/; do
    [ -r "$d/idVendor" ] || continue
    vid=$(cat "$d/idVendor" 2>/dev/null) || continue
    pid=$(cat "$d/idProduct" 2>/dev/null) || continue
    bus=$(cat "$d/busnum" 2>/dev/null) || continue
    dev=$(cat "$d/devnum" 2>/dev/null) || continue
    [ -n "$bus" ] && [ -n "$dev" ] || continue

    dir=$(printf '/dev/bus/usb/%03d' "$bus")
    node=$(printf '%s/%03d' "$dir" "$dev")
    minor=$(( (bus - 1) * 128 + dev - 1 ))

    mkdir -p "$dir" 2>/dev/null
    if [ ! -e "$node" ]; then
      if ! mknod "$node" c 189 "$minor" 2>/dev/null; then
        echo "$(date +%H:%M:%S) mknod 失败: $node (c 189 $minor)" >&2
        continue
      fi
    fi
    chmod 666 "$node" 2>/dev/null

    case "$vid" in
      17ef) what='tablet(Android)' ;;
      05c6) what='Qualcomm EDL' ;;
      1209) what='CDC console' ;;
      *)    what='' ;;
    esac
    printf '%s %s  %s:%s %s\n' "$(date +%H:%M:%S)" "$node" "$vid" "$pid" "$what"
    found=$((found + 1))
  done
  printf '%s 同步完成: %d 个设备\n' "$(date +%H:%M:%S)" "$found"
  return 0
}

if [ "${1:-}" = "--watch" ]; then
  echo "watch 模式：每 2 秒同步一次 usb 节点（Ctrl-C 或 kill 停止）"
  while true; do
    create_nodes
    sleep 2
  done
fi

create_nodes
echo
cat <<'EOF'
下一步（任选）：
  - EDL 模式下只读校验： python3 tools/edl-flash-ipados.py --plan <plan> --verify-only
  - 内核起来后读日志：   python3 tools/cdc-console.py --log logs/console.log --idle-after 20
  - 整轮自动循环：       tools/auto-loop.sh --plan <plan> --rounds 1
EOF
