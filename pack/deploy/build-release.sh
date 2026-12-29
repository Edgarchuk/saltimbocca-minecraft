#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/../.."
if [[ $# != 1 ]]; then echo 'Usage: build-release.sh <new absolute work directory>' >&2; exit 2; fi
work=$1
mkdir -- "$work"
python3 pack/build.py
version=$(python3 -c 'import json; print(json.load(open("pack/lock.json"))["version"])')
unzip -q "dist/saltimbocca-$version-server.zip" -d "$work/package"
python3 "$work/package/install.py" "$work/run"
boot() {
  local run=$1 log=$2 i
  printf 'eula=true\n' > "$run/eula.txt"
  printf 'server-ip=127.0.0.1\nserver-port=25568\nonline-mode=true\nlevel-type=minecraft:flat\nview-distance=3\nsimulation-distance=3\n' > "$run/server.properties"
  mkdir -p "$run/config"
  touch "$run/config/saltimbocca-idle-pregen.pause"
  MIN_RAM=768M MAX_RAM=3G bash "$run/start.sh" > "$log" 2>&1 &
  pid=$!
  trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
  for ((i=0; i<180; i++)); do
    if ! kill -0 "$pid" 2>/dev/null; then break; fi
    if grep -Fq 'For help, type "help"' "$log"; then return; fi
    sleep 2
  done
  tail -150 "$log"
  exit 1
}

stop() {
  kill "$pid"
  wait "$pid" || [[ $? == 143 ]]
  trap - EXIT
}

boot "$work/run" "$work/boot.log"
bash pack/player-pregen/build.sh "$work/run" "$work/pregen.jar"
stop
python3 pack/build.py --pregen-jar "$work/pregen.jar"

# Exercise the final publishable archive with the host-side parser and installer,
# not the scripts shipped inside it. Boot with the same mods and launcher as prod.
python3 - "$version" "$work/final-package" <<'PY'
from pathlib import Path
import shutil
import sys

sys.path.insert(0, 'pack/deploy')
from update import unpack

version, dest = sys.argv[1], Path(sys.argv[2])
unpack(Path(f'dist/saltimbocca-{version}-server.zip'), dest, f'v{version}')
for name in ('install.py', 'start.sh'):
    shutil.copyfile(Path('pack/server') / name, dest / name)
PY
python3 "$work/final-package/install.py" "$work/final-run"
boot "$work/final-run" "$work/final-boot.log"
stop
