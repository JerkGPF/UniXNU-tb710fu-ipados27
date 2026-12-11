#!/bin/sh
# TB710FU console capture.
#
# FACT (from package/Tb710fuUsbCdc/ and CdcAcmProtocol.c):
#   TB710FU has NO physical UART. The kernel console is a DWC3 USB CDC-ACM
#   function that enumerates as 1209:0001 serial TB710FUCDC001 only once a
#   CDC-enabled kernel runs the transport ("COM5" in the old project). Same
#   USB-C cable as everything else; EDL 9008 (05c6:9008) is a different identity
#   on the same port.
#
# This wrapper exists so old muscle memory keeps working; the real work is done
# by tools/cdc-console.py over libusb. That matters here: this host has no
# /dev/ttyACM node, cdc_acm is not loaded, and the user is not in dialout, so
# stty/socat on a tty would never have worked.
#
# Usage:
#   tools/serial-capture.sh                       # capture to logs/console-<ts>.log
#   tools/serial-capture.sh logs/my.log
#   tools/serial-capture.sh logs/my.log 30        # stop after 30s of silence
#   tools/serial-capture.sh --send edl            # push the kernel into EDL
#
# A leading /dev/ttyACM* argument from habit is ignored with a note.

set -eu

HERE=$(cd "$(dirname "$0")/.." && pwd)
CONSOLE="$HERE/tools/cdc-console.py"
IDLE=""

case "${1:-}" in
  --send)
    shift
    exec python3 "$CONSOLE" --send "$@"
    ;;
  /dev/tty*)
    echo "note: ignoring $1 - the console is reached over libusb, not a tty node" >&2
    shift
    ;;
esac

OUT="${1:-logs/console-$(date +%Y%m%d-%H%M%S).log}"
[ $# -ge 2 ] && IDLE="$2"

mkdir -p "$(dirname "$OUT")"
echo "capturing the CDC console -> $OUT (Ctrl-C to stop)"
if [ -n "$IDLE" ]; then
  exec python3 "$CONSOLE" --log "$OUT" --idle-after "$IDLE"
fi
exec python3 "$CONSOLE" --log "$OUT"
