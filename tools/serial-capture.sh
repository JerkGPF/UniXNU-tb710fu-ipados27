#!/bin/sh
# TB710FU console capture.
#
# FACT (from UniXNU-tb710fu/README.md and package/Tb710fuUsbCdc/):
#   TB710FU has NO physical UART. The kernel console is a DWC3 USB CDC-ACM
#   virtual serial port that appears on the host once a CDC-enabled kernel is
#   running (the old project's "COM5"). Same USB-C cable as everything else.
#   EDL 9008 is a different USB identity (05c6:9008) on the same port.
#
# So "serial == USB" is effectively true: one cable, different enumeration.
#
# Usage:
#   tools/serial-capture.sh                    # auto-detect /dev/ttyACM* first
#   tools/serial-capture.sh /dev/ttyACM0
#   tools/serial-capture.sh /dev/ttyACM0 115200 logs/console.log
#
# Preconditions: the tablet is plugged into THIS host and has enumerated a tty
# node (CDC kernel running). If no tty node and no 05c6/CDC in lsusb, the tablet
# is not connected here or is not running a CDC kernel.

set -eu

PORT="${1:-}"
BAUD="${2:-115200}"
OUT="${3:-logs/serial-$(date +%Y%m%d-%H%M%S).log}"

detect() {
  for c in /dev/ttyACM0 /dev/ttyACM1 /dev/ttyUSB0 /dev/ttyUSB1; do
    [ -e "$c" ] && { echo "$c"; return; }
  done
}

[ -z "$PORT" ] && PORT="$(detect || true)"

if [ -z "$PORT" ] || [ ! -e "$PORT" ]; then
  echo "no CDC-ACM/USB serial device found." >&2
  echo "-- tty nodes:" >&2
  ls -l /dev/ttyACM* /dev/ttyUSB* 2>/dev/null >&2 || echo "   (none)" >&2
  echo "-- usb (looking for 05c6 = Qualcomm, or a CDC interface):" >&2
  lsusb 2>/dev/null | grep -iE '05c6|1209|cdc|acm|serial' >&2 || echo "   (none matched)" >&2
  cat >&2 <<'EOF'
=> Not connected here, or the kernel is not up yet.
   - CDC console appears only after a CDC-enabled kernel boots.
   - 05c6:9008 means the tablet is in EDL (flash mode), not a console.
EOF
  exit 1
fi

mkdir -p "$(dirname "$OUT")"
echo "capturing $PORT @ ${BAUD} -> $OUT (Ctrl-C to stop)"
stty -F "$PORT" "$BAUD" cs8 -cstopb -parenb -echo -icanon -opost raw 2>/dev/null || true
exec socat -u "FILE:$PORT,raw,echo=0,b${BAUD}" "CREATE:$OUT,append"
