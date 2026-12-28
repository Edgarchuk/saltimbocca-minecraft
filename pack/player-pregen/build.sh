#!/usr/bin/env bash
set -euo pipefail
if [[ $# != 2 ]]; then echo "Usage: $0 <bootstrapped Fabric server directory> <output.jar>" >&2; exit 2; fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
run=$(cd -- "$1" && pwd)
out=$2
java_bin=${JAVA_HOME:+$JAVA_HOME/bin/}
cp=$(find "$run/.fabric/remappedJars" "$run/.fabric/processedMods" "$run/libraries" "$run/mods" -type f \( -name 'server-intermediary.jar' -o -name 'fabric-loader-0.20.1.jar' -o -name 'fabric-api-base-*.jar' -o -name 'fabric-lifecycle-events-v1-*.jar' -o -name 'Chunky-Fabric-1.4.23.jar' -o -name 'slf4j-api-*.jar' -o -name 'datafixerupper-*.jar' \) | paste -sd ':' -)
classes=$(mktemp -d)
trap 'rm -rf -- "$classes"' EXIT
"${java_bin}javac" --release 21 -cp "$cp" -d "$classes" "$here"/src/saltimbocca/pregen/*.java
cp "$here/fabric.mod.json" "$classes/"
"${java_bin}jar" --create --file "$out" --date=2026-01-01T00:00:00Z -C "$classes" .
"${java_bin}javac" --release 21 -cp "$classes" -d "$classes" "$here/test/TilesTest.java"
"${java_bin}java" -ea -cp "$classes" saltimbocca.pregen.TilesTest
