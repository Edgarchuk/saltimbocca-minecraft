#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 2 ]]; then
  echo "Usage: bash $0 <bootstrapped Fabric server directory> <output JAR>" >&2
  exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
run=$(cd -- "$1" && pwd)
out=$2
java_bin=${JAVA_HOME:+$JAVA_HOME/bin/}
cp=$(find "$run/.fabric/remappedJars" "$run/.fabric/processedMods" "$run/libraries" -type f \( \
  -name 'server-intermediary.jar' -o -name 'fabric-loader-*.jar' -o -name 'fabric-api-base-*.jar' -o \
  -name 'fabric-content-registries-v0-*.jar' -o -name 'datafixerupper-*.jar' \) | paste -sd ':' -)
classes=$(mktemp -d)
trap 'rm -rf -- "$classes"' EXIT
cp -R "$here/resources/." "$classes/"
"${java_bin}javac" --release 21 -cp "$cp" -d "$classes" "$here/src/saltimbocca/chipped_materials/MaterialAddon.java"
"${java_bin}jar" --create --file "$out" --date=2026-01-01T00:00:00Z -C "$classes" .
