#!/bin/bash
# Watch the 0024-capable kernel build, then fetch and stage it. Runs unattended.
set -uo pipefail
RUN=48983328081
REPO=JerkGPF/UniXNU-tb710fu-ipados27
CLEAN=/home/jerk/Projects/phoneProjects/TB710FU/repo/UniXNU-tb710fu-ipados27-clean
OUT=$CLEAN/out/kernel-0024
API_RESOLVE="--resolve api.github.com:443:20.205.243.168"
set -a; source /home/jerk/.workbuddy/credentials/github.env; set +a
AUTH="Authorization: Bearer $GH_TOKEN"
mkdir -p "$OUT"

api() { curl -s --noproxy '*' $API_RESOLVE -m 30 -H "$AUTH" -H "Accept: application/vnd.github+json" "$@"; }

echo "=== watching run $RUN ==="
for i in $(seq 1 90); do
  line=$(api "https://api.github.com/repos/$REPO/actions/runs/$RUN" \
    | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('status'),d.get('conclusion'))" 2>/dev/null)
  echo "[$(date +%H:%M:%S)] $line"
  case "$line" in
    "completed success") echo "BUILD_OK"; break ;;
    "completed "*)       echo "BUILD_FAILED $line"; exit 2 ;;
  esac
  sleep 60
done

echo "=== artifacts ==="
api "https://api.github.com/repos/$REPO/actions/runs/$RUN/artifacts" > "$OUT/artifacts.json"
python3 - "$OUT/artifacts.json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
for a in d.get('artifacts',[]):
    print(f"  {a['id']}  {a['name']}  {a['size_in_bytes']}")
PY

AID=$(python3 - "$OUT/artifacts.json" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
for a in d.get('artifacts',[]):
    if a['name'].startswith('tb710fu-ipados27-kernel-'):
        print(a['id']); break
PY
)
[ -z "${AID:-}" ] && { echo "NO_KERNEL_ARTIFACT"; exit 3; }
echo "kernel artifact id=$AID"

# The signed URL is an Azure blob; the proxy cannot carry it, so resume in a loop.
for attempt in $(seq 1 40); do
  url=$(api "https://api.github.com/repos/$REPO/actions/artifacts/$AID/zip" \
        | python3 -c "import sys,json;print(json.load(sys.stdin).get('archive_download_url',''))" 2>/dev/null)
  [ -z "$url" ] && { echo "no download url"; sleep 10; continue; }
  curl -sL --noproxy '*' $API_RESOLVE -H "$AUTH" -C - -o "$OUT/kernel.zip" "$url"
  sz=$(stat -c%s "$OUT/kernel.zip" 2>/dev/null || echo 0)
  echo "[$(date +%H:%M:%S)] attempt $attempt size=$sz"
  if unzip -tq "$OUT/kernel.zip" >/dev/null 2>&1; then echo "ZIP_OK"; break; fi
  sleep 90
done

cd "$OUT" && rm -rf unpack && mkdir unpack && unzip -oq kernel.zip -d unpack && find unpack -type f -printf '%s %p\n' | head -10
echo "=== done ==="
