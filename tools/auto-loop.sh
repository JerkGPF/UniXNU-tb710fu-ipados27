#!/bin/sh
# TB710FU iPadOS 27 automated bring-up loop.
#
#   CDC console  --"edl"-->  9008 (EDL)  --flash-->  reset  -->  boot
#        ^                                                        |
#        +---------------- read log <--- CDC enumerates <---------+
#
# The console is reached through libusb (tools/cdc-console.py), NOT through
# /dev/ttyACM: this host's user is uid 1000 with no dialout membership and
# cdc_acm is not loaded, so the tty node is not available to automation. The CDC
# device identifies as 1209:0001 serial TB710FUCDC001, with the kernel log on
# bulk IN 0x81 and commands on bulk OUT 0x01 (see CdcAcmProtocol.c).
#
# Why the loop can run unattended:
#   - cdc_edl_reset() turns the verb "edl" into PSCI SYSTEM_RESET2(0x80000000,1)
#     and the tablet re-enumerates as 05c6:9008; the panic path keeps serving
#     "edl"/"reboot" too, so even a panicked kernel can be pushed back to EDL.
#   - In EDL the flasher validates GPT/overlap/fit, writes, and reads every
#     partition back before allowing a reset.
#   - The kernel buffers console output in a ring before the transport starts,
#     so a late connect still captures the boot log from the beginning.
#
# The ONE case nothing can automate: if the kernel dies before the CDC device
# enumerates, there is no software path back to EDL - the tablet must be plugged
# in with Vol+ held. The loop reports that state explicitly instead of guessing.
#
# Usage:
#   tools/auto-loop.sh --plan <flash-plan.json> --rounds 3 [--flash]
#
#   --plan FILE     flash-plan.json: [{partition, image}, ...] (tools/build-flashable.py)
#   --rounds N      max loop iterations (default 1)
#   --flash         actually write (default: read-only; never writes without this)
#   --logdir DIR    per-round logs (default logs/auto)
#   --wait N        seconds to wait for a state transition (default 120)
#   --listen N      seconds to listen after a round's log goes quiet (default 20)
#
# SAFETY: without --flash nothing is written. With --flash the flasher's
# --dry-run runs first and the write aborts unless it passes.

set -eu

PLAN=""; ROUNDS=1; FLASH=0; LOGDIR="logs/auto"; WAIT_STATE=120; LISTEN=20
while [ $# -gt 0 ]; do
  case "$1" in
    --plan) PLAN="$2"; shift 2;;
    --rounds) ROUNDS="$2"; shift 2;;
    --flash) FLASH=1; shift;;
    --logdir) LOGDIR="$2"; shift 2;;
    --wait) WAIT_STATE="$2"; shift 2;;
    --listen) LISTEN="$2"; shift 2;;
    -h|--help) sed -n '2,40p' "$0"; exit 0;;
    *) echo "unknown arg: $1" >&2; exit 2;;
  esac
done

HERE=$(cd "$(dirname "$0")/.." && pwd)
FLASHER="$HERE/tools/edl-flash-ipados.py"
CONSOLE="$HERE/tools/cdc-console.py"
mkdir -p "$LOGDIR"

say() { printf '[auto-loop %s] %s\n' "$(date +%H:%M:%S)" "$*"; }

# --- state detection (sysfs only: no lsusb, no tty, no root) ---------------
usb_present() { # $1=vid(hex,lower) $2=pid(hex,lower)
  for d in /sys/bus/usb/devices/*/; do
    [ -r "$d/idVendor" ] || continue
    [ "$(cat "$d/idVendor" 2>/dev/null)" = "$1" ] || continue
    [ "$(cat "$d/idProduct" 2>/dev/null)" = "$2" ] && return 0
  done
  return 1
}

state() {
  if usb_present 05c6 9008; then echo EDL; return; fi
  if usb_present 05c6 900e; then echo EDL_ERROR; return; fi
  if usb_present 1209 0001; then echo CDC; return; fi
  echo NONE
}

usb_summary() {
  for d in /sys/bus/usb/devices/*/; do
    [ -r "$d/idVendor" ] || continue
    printf '%s:%s ' "$(cat "$d/idVendor" 2>/dev/null)" "$(cat "$d/idProduct" 2>/dev/null)"
  done
}

# --- actions ---------------------------------------------------------------
read_cdc_log() { # $1=outfile
  say "listening on the CDC console -> $1"
  # --idle-after stops once the kernel goes quiet; the outer timeout is a hard
  # cap so a chatty kernel cannot hold the loop forever.
  timeout $((LISTEN * 4)) python3 "$CONSOLE" --quiet --log "$1" \
      --idle-after "$LISTEN" 2>>"$1.stderr" || true
  say "captured $(wc -c < "$1" 2>/dev/null || echo 0) bytes"
}

send_edl() {
  say "asking the kernel to re-enter EDL (verb 'edl')"
  python3 "$CONSOLE" --send edl 2>&1 | sed 's/^/    /' || say "WARN: could not send 'edl'"
}

flash_plan() {
  [ -n "$PLAN" ] || { say "ERROR: --plan not given, cannot flash"; return 1; }
  [ -f "$FLASHER" ] || { say "ERROR: flasher not found: $FLASHER"; return 1; }
  if [ "$FLASH" != 1 ]; then
    say "DRY-RUN: validating $PLAN (pass --flash to write)"
    python3 "$FLASHER" --plan "$PLAN" --dry-run 2>&1 | tail -25 || true
    return 0
  fi
  say "dry-run first"
  if ! python3 "$FLASHER" --plan "$PLAN" --dry-run; then
    say "ERROR: dry-run failed; refusing to write"; return 1
  fi
  say "writing $PLAN"
  python3 "$FLASHER" --plan "$PLAN" --yes
}

wait_for() { # $1=state $2=seconds
  i=0
  while [ "$i" -lt "$2" ]; do
    [ "$(state)" = "$1" ] && return 0
    sleep 2; i=$((i+2))
  done
  return 1
}

# --- main loop -------------------------------------------------------------
say "plan=${PLAN:-<none>} rounds=$ROUNDS flash=$FLASH listen=${LISTEN}s"
say "initial state: $(state)   usb: $(usb_summary)"

round=1
while [ "$round" -le "$ROUNDS" ]; do
  R="$LOGDIR/round-$round"
  mkdir -p "$R"
  S=$(state)
  say "round $round: state=$S"

  case "$S" in
    CDC)
      read_cdc_log "$R/console.log"
      # Keep the lines that matter for the next iteration, not the whole dump.
      grep -nE 'panic|Panic|SIGSEGV|EXC_|stop point|assert|TIMEOUT|disk[0-9]: device is not ready|TB710FU CDC' \
        "$R/console.log" 2>/dev/null | tail -40 > "$R/stop-points.txt" || true
      say "stop points: $(wc -l < "$R/stop-points.txt" 2>/dev/null || echo 0) lines -> $R/stop-points.txt"
      if [ "$FLASH" = 1 ] && [ -n "$PLAN" ]; then
        send_edl
        if wait_for EDL "$WAIT_STATE"; then
          say "console handed over to EDL"
          flash_plan || say "flash failed"
          if wait_for CDC "$WAIT_STATE"; then say "CDC console is back"; else
            say "no CDC within ${WAIT_STATE}s after flash (state=$(state))"
          fi
        else
          say "ERROR: still not in EDL after 'edl' (state=$(state))"
        fi
      else
        say "read-only round: pass --flash --plan to cycle"
      fi
      ;;
    EDL)
      say "already in EDL"
      flash_plan || say "flash failed"
      if wait_for CDC "$WAIT_STATE"; then say "CDC console is up"; else
        say "no CDC within ${WAIT_STATE}s after flash (state=$(state))"
      fi
      ;;
    EDL_ERROR)
      say "ERROR: 05c6:900e (EDL error state). Not retrying writes; inspect the tablet."
      ;;
    NONE)
      say "no tablet on the bus."
      say "  - if it is booting, wait: the console appears only after the kernel"
      say "    starts the DWC3 transport (1209:0001)."
      say "  - if it is dead, this needs the one manual step: hold Vol+ while"
      say "    plugging USB-C to land in 9008."
      ;;
  esac

  round=$((round+1))
done

say "done."
