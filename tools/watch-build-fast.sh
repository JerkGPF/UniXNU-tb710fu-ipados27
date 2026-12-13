#!/bin/bash
# Watch the attach-step-marker build, then fetch it fast with aria2c.
set -uo pipefail
RUN=${1:-48995908947}
REPO=JerkGPF/UniXNU-tb710fu-ipados27
CLEAN=/home/jerk/Projects/phoneProjects/TB710FU/repo/UniXNU-tb710fu-ipados27-clean
OUT=$CLEAN/out/kernel-memex
API="https://api.github.com/repos/$REPO"
RES="--resolve api.github.com:443:20.205.243.168"
set -a; source /home/jerk/.workbuddy/credentials/github.env; set +a
AUTH="Authorization: Bearer $GH_TOKEN"
mkdir -p "$OUT"
api() { curl -s --noproxy '*' $RES -m 30 -H "$AUTH" -H "Accept: application/vnd.github+json" "$@"; }

echo "[watch] run $RUN from $(date +%H:%M:%S)"
for i in $(seq 1 90); do
  st=$(api "$API/actions/runs/$RUN" | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('status'),d.get('conclusion'))" 2>/dev/null)
  echo "[$(date +%H:%M:%S)] $st"
  case "$st" in
    "completed success") echo BUILD_OK; break ;;
    "completed "*) echo "BUILD_FAILED ($st)"; exit 2 ;;
  esac
  sleep 40
done

AID=$(api "$API/actions/runs/$RUN/artifacts" | python3 -c "
import sys,json
for a in json.load(sys.stdin).get('artifacts',[]):
    if a['name'].startswith('tb710fu-ipados27-kernel-'): print(a['id']); break
" 2>/dev/null)
echo "[artifact] ${AID:-none}"
[ -z "${AID:-}" ] && exit 3

BLOB=$(curl -s -o /dev/null -w '%{redirect_url}' --noproxy '*' $RES -H "$AUTH" "$API/actions/artifacts/$AID/zip")
[ -z "$BLOB" ] && { echo NO_BLOB_URL; exit 4; }

cd "$OUT" && rm -f kernel.zip
aria2c -x 16 -s 16 -k 1M --allow-overwrite=true --auto-file-renaming=false \
       --no-proxy='*' --console-log-level=warn -o kernel.zip "$BLOB" 2>&1 | tail -4
unzip -tq kernel.zip >/dev/null 2>&1 && echo ZIP_OK || { echo ZIP_BAD; exit 5; }

rm -rf unpack && mkdir unpack && unzip -oq kernel.zip -d unpack && xz -dkf unpack/kernel.macho.xz 2>/dev/null
ls -la unpack/kernel.macho 2>/dev/null && echo STAGED
