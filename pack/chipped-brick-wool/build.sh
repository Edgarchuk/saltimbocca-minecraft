#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 3 ]]; then
  echo "Usage: bash $0 <bootstrapped Fabric server directory> <output JAR> <bootstrapped Fabric client directory>" >&2
  exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
run=$(cd -- "$1" && pwd)
out=$2
client=$(cd -- "$3" && pwd)
java_bin=${JAVA_HOME:+$JAVA_HOME/bin/}
cp=$(find "$run/.fabric/remappedJars" "$run/.fabric/processedMods" "$run/libraries" "$run/mods" -type f \( \
  -name 'server-intermediary.jar' -o -name 'fabric-loader-*.jar' -o -name 'fabric-api-base-*.jar' -o \
  -name 'fabric-content-registries-v0-*.jar' -o -name 'datafixerupper-*.jar' -o \
  -name 'sponge-mixin-*.jar' -o -name 'letsdo-hearth_and_timber-*.jar' \) | paste -sd ':' -)
classes=$(mktemp -d)
trap 'rm -rf -- "$classes"' EXIT
cp -R "$here/resources/." "$classes/"
python3 "$here/expand.py" "$classes"
src="$here/src/saltimbocca/chipped_materials"
"${java_bin}javac" -proc:none --release 21 -cp "$cp" -d "$classes" "$src/MaterialAddon.java" "$src/mixin/ThatchMixin.java"
client_cp=$(find "$client/.fabric" -type f \( -name 'client-intermediary.jar' -o -name 'fabric-blockrenderlayer-v1-*.jar' \) | paste -sd ':' -)
"${java_bin}javac" -proc:none --release 21 -cp "$client_cp:$cp:$classes" -d "$classes" "$src/MaterialClient.java"
"${java_bin}jar" --create --file "$out" --date=2026-01-01T00:00:00Z -C "$classes" .
