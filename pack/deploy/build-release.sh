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
printf 'eula=true\n' > "$work/run/eula.txt"
printf 'server-ip=127.0.0.1\nserver-port=25568\nonline-mode=true\nlevel-type=minecraft:flat\nview-distance=3\nsimulation-distance=3\n' > "$work/run/server.properties"
touch "$work/run/config/saltimbocca-idle-pregen.pause"
MIN_RAM=768M MAX_RAM=3G bash "$work/run/start.sh" > "$work/boot.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
for ((i=0; i<180; i++)); do
  if grep -Fq 'For help, type "help"' "$work/boot.log"; then break; fi
  if ! kill -0 "$pid" 2>/dev/null || [[ $i == 179 ]]; then tail -150 "$work/boot.log"; exit 1; fi
  sleep 2
done
bash pack/player-pregen/build.sh "$work/run" "$work/pregen.jar"
kill "$pid"
wait "$pid" || [[ $? == 143 ]]
trap - EXIT
python3 pack/build.py --pregen-jar "$work/pregen.jar"
