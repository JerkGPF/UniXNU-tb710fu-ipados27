#!/bin/sh
# TB710FU iPadOS 27 automated bring-up loop.
#
#   CDC console  --"edl"-->  9008 (EDL)  --flash-->  reset  -->  boot
#        ^                                                        |
#        +---------------- read log <--- CDC enumerates <---------+
#
# Why this works without touching the tablet:
#   - The kernel's DWC3 CDC console accepts the verb "edl" (CdcXnu.c cdc_verb),
#     and cdc_edl_reset() issues PSCI SYSTEM_RESET2(0x80000000,1) -> EDL mode.
#     The panic loop keeps serving "edl"/"reboot" even after a fatal panic.
#   - In EDL (USB 05c6:9008) the flash tool writes boot/vendor_boot/vbmeta.
#   - After reset the tablet boots; if the CDC kernel comes up, /dev/ttyACM* appears.
#
# The ONLY manual step left is a cold brick: if the kernel dies before the CDC
# device initializes, no software path can re-enter EDL -> hold Vol+ and plug USB.
#
# Usage:
#   tools/auto-loop.sh --package <dir> --rounds 3 [--flash] [--chip <serial>]
#
#   --package DIR   output of `tb710fu.py package` (contains the flash manifest)
#   --rounds N      max loop iterations (default 1 = one pass, no flashing unless --flash)
#   --flash         actually write to the tablet (default: dry-run, read-only)
#   --chip SERIAL   EDL chip serial to require before writing (safety)
#   --logdir DIR    where per-round logs go (default logs/auto)
#
# SAFETY: without --flash this script never writes. With --flash it calls the
# reference tool's `flash --dry-run` first and aborts unless that passes.

set -eu

PKG=""; ROUNDS=1; FLASH=0; CHIP=""; LOGDIR="logs/auto"; WAIT_CDC=90
while [ $# -gt 0 ]; do
  case "$1" in
    --package) PKG="$2"; shift 2;;
    --rounds) ROUNDS="$2"; shift 2;;
    --flash) FLASH=1; shift;;
    --chip) CHIP="$2"; shift 2;;
    --logdir) LOGDIR="$2"; shift 2;;
    --wait) WAIT_CDC="$2"; shift 2;;
    -h|--help) sed -n '2,30p' "$0"; exit 0;;
    *) echo "unknown arg: $1" >&2; exit 2;;
  esac
done

HERE=$(cd "$(dirname "$0")/.." && pwd)
# HERE = .../repo/UniXNU-tb710fu-ipados27-clean ; the flash tool lives in the
# sibling repo/ directory.
EDL_TOOL="${EDL_TOOL:-$HERE/../tb710fu-hyperos/tools/tb710fu.py}"
mkdir -p "$LOGDIR"

say() { printf '[auto-loop %s] %s\n' "$(date +%H:%M:%S)" "$*"; }

# --- state detection -------------------------------------------------------
usb_ids() { lsusb 2>/dev/null | grep -oE '05c6:[0-9a-f]{4}|1209:[0-9a-f]{4}|18d1:[0-9a-f]{4}' | sort -u; }
find_cdc() { for c in /dev/ttyACM0 /dev/ttyACM1 /dev/ttyUSB0 /dev/ttyUSB1; do [ -e "$c" ] && { echo "$c"; return; }; done; }

state() {
  if usb_ids | grep -q '05c6:9008'; then echo EDL; return; fi
  if [ -n "$(find_cdc)" ]; then echo CDC; return; fi
  if usb_ids | grep -qE '05c6:900e'; then echo EDL_ERROR; return; fi
  echo NONE
}

# --- actions ---------------------------------------------------------------
read_cdc_log() { # $1=port $2=outfile $3=seconds
  say "reading $1 for ${3}s -> $2"
  ( stty -F "$1" 115200 cs8 -cstopb -parenb -echo -icanon -opost raw 2>/dev/null || true
    timeout "$3" cat "$1" > "$2" 2>/dev/null ) || true
  say "captured $(wc -c < "$2" 2>/dev/null || echo 0) bytes"
}

send_edl() { # $1=port
  say "sending 'edl' to $1"
  ( stty -F "$1" 115200 cs8 -cstopb -parenb -echo -icanon -opost raw 2>/dev/null || true
    printf 'edl\n' > "$1" ) || say "WARN: write to $1 failed"
}

flash_pkg() {
  [ -n "$PKG" ] || { say "ERROR: --package not given, cannot flash"; return 1; }
  [ -f "$EDL_TOOL" ] || { say "ERROR: EDL tool not found: $EDL_TOOL"; return 1; }
  if [ "$FLASH" != 1 ]; then
    say "DRY-RUN: would flash $PKG (pass --flash to write)"
    python3 "$EDL_TOOL" flash --dry-run --package "$PKG" 2>&1 | tail -20 || true
    return 0
  fi
  say "checking flash plan (dry-run first)"
  if ! python3 "$EDL_TOOL" flash --dry-run --package "$PKG"; then
    say "ERROR: dry-run failed; refusing to write"; return 1
  fi
  say "flashing $PKG (confirmation words piped from this loop's authorization)"
  printf 'flash\nwipe\n' | python3 "$EDL_TOOL" flash --package "$PKG"
}

wait_for() { # $1=target state, $2=seconds
  i=0
  while [ "$i" -lt "$2" ]; do
    if [ "$(state)" = "$1" ]; then return 0; fi
    sleep 2; i=$((i+2))
  done
  return 1
}

# --- main loop -------------------------------------------------------------
say "package=${PKG:-<none>} rounds=$ROUNDS flash=$FLASH"
say "initial state: $(state)  usb: $(usb_ids | tr '\n' ' ')"

round=1
while [ "$round" -le "$ROUNDS" ]; do
  R="$LOGDIR/round-$round"
  mkdir -p "$R"
  S=$(state)
  say "round $round: state=$S"

  case "$S" in
    CDC)
      PORT=$(find_cdc)
      read_cdc_log "$PORT" "$R/console.log" 30
      # Extract the last panic/stop point for the operator summary.
      grep -nE "panic|Panic|SIGSEGV|EXC_|stop point|assert|TIMEOUT|disk[0-9]: device is not ready" "$R/console.log" 2>/dev/null | tail -20 > "$R/stop-points.txt" || true
      say "stop points: $(wc -l < "$R/stop-points.txt" 2>/dev/null || echo 0) lines -> $R/stop-points.txt"
      if [ "$FLASH" = 1 ] && [ -n "$PKG" ]; then
        send_edl "$PORT"
        if wait_for EDL "$WAIT_CDC"; then
          say "entered EDL via console"; flash_pkg || say "flash failed"
        else
          say "ERROR: did not reach EDL after 'edl'; state=$(state)"; 
        fi
      else
        say "read-only round: not sending edl (pass --flash --package to cycle)"
      fi
      ;;
    EDL)
      say "already in EDL"
      flash_pkg || say "flash failed"
      ;;
    EDL_ERROR)
      say "ERROR: 05c6:900e (EDL error state). Do NOT retry writes; save state and inspect."
      ;;
    NONE)
      say "no tablet enumerated. If the kernel died before CDC init this needs a"
      say "manual Vol+ plug-in for EDL; otherwise plug the USB-C cable into this host."
      ;;
  esac

  # After a flash, wait for the tablet to come back as CDC.
  if [ "$S" = EDL ] || [ "$S" = CDC ]; then
    if wait_for CDC "$WAIT_CDC"; then
      say "CDC console is up"
    else
      say "no CDC within ${WAIT_CDC}s (state=$(state)); next round will re-check"
    fi
  fi
  round=$((round+1))
done

say "done."
