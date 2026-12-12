#!/bin/bash
# Watch kernel build 48991671084 (registry-lock fix), download and unpack it.
set -uo pipefail
RUN=48991671084
REPO=JerkGPF/UniXNU-tb710fu-ipados27
CLEAN=/home/jerk/Projects/phoneProjects/TB710FU/repo/UniXNU-tb710fu-ipados27-clean
OUT=$CLEAN/out/kernel-lockfix
API="https://api.github.com/repos/$REPO"
RES="--resolve api.github.com:443:20.205.243.168"
set -a; source /home/jerk/.workbuddy/credentials/github.env; set +a
AUTH="Authorization: Bearer $GH_TOKEN"
mkdir -p "$OUT"

api() { curl -s --noproxy '*' $RES -m 30 -H "$AUTH" -H "Accept: application/vnd.github+json" "$@"; }

echo "[watch] run $RUN start $(date +%H:%M:%S)"
for i in $(seq 1 100); do
  st=$(api "$API/actions/runs/$RUN" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('status'),d.get('conclusion'))" 2>/dev/null)
  echo "[$(date +%H:%M:%S)] $st"
  case "$st" in
    "completed success") echo BUILD_OK; break ;;
    "completed "*) echo "BUILD_FAILED ($st)"; exit 2 ;;
  esac
  sleep 45
done

AID=$(api "$API/actions/runs/$RUN/artifacts" | python3 -c "
import sys,json
for a in json.load(sys.stdin).get('artifacts',[]):
    if a['name'].startswith('tb710fu-ipados27-kernel-'): print(a['id']); break
" 2>/dev/null)
echo "[artifact] id=${AID:-none}"
[ -z "${AID:-}" ] && { echo NO_ARTIFACT; exit 3; }

URL="$API/actions/artifacts/$AID/zip"
for i in $(seq 1 30); do
  curl -sL --noproxy '*' $RES -H "$AUTH" -C - -o "$OUT/kernel.zip" "$URL" 2>/dev/null
  sz=$(stat -c%s "$OUT/kernel.zip" 2>/dev/null || echo 0)
  echo "[$(date +%H:%M:%S)] dl $i size=$sz"
  if unzip -tq "$OUT/kernel.zip" >/dev/null 2>&1; then echo ZIP_OK; break; fi
  sleep 12
done
cd "$OUT" && rm -rf unpack && mkdir unpack && unzip -oq kernel.zip -d unpack && \
  ls -la unpack/kernel.macho.xz 2>/dev/null && xz -dkf unpack/kernel.macho.xz 2>/dev/null
ls -la "$OUT/unpack/kernel.macho" 2>/dev/null && echo STAGED
