#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
snapshot=$(cd "${1:?pass read-only bootstrapped server snapshot run directory}" && pwd)
: "${JAVA_HOME:?set JAVA_HOME to JDK 21}"
python3 "$here/check-inputs.py" "$snapshot" > "$here/verified-jars.tsv"
work=$(mktemp -d "${TMPDIR:-/tmp}/chipped-coverage.XXXXXXXX")
trap 'rm -rf "$work"' EXIT
for name in .fabric libraries versions config world fabric-server.jar eula.txt server.properties mods; do
  cp -cR "$snapshot/$name" "$work/" 2>/dev/null || { rm -rf "$work/$name"; cp -R "$snapshot/$name" "$work/"; }
done
rm -f "$work/mods/saltimbocca-compat-probe.jar"
cp "$root/pack/packwiz/mods/saltimbocca-chipped-brick-wool.jar" "$work/mods/"
cd "$work"
perl -pi -e 's/^server-ip=.*/server-ip=127.0.0.1/; s/^server-port=.*/server-port=0/; s/^enable-(query|rcon)=.*/enable-$1=false/' server.properties
mkdir classes
cp=$(find "$work/.fabric" "$work/libraries" "$work/mods" -name '*.jar' -print | paste -sd : -)
"$JAVA_HOME/bin/javac" -proc:none -cp "$cp" -d classes "$here/CoverageProbe.java"
printf '%s\n' '{"schemaVersion":1,"id":"chipped_coverage_probe","version":"1","environment":"server","entrypoints":{"server":["CoverageProbe"]}}' > classes/fabric.mod.json
"$JAVA_HOME/bin/jar" cf mods/chipped-coverage-probe.jar -C classes .
filter=$(<"$here/probe-filter.txt")
"$JAVA_HOME/bin/java" -Xmx4G "-Dcoverage.ids=$filter" -jar fabric-server.jar nogui </dev/null > probe.log 2>&1 &
pid=$!
for ((i=0; i<150; i++)); do
  if ! kill -0 "$pid" 2>/dev/null; then break; fi
  sleep 1
done
if kill -0 "$pid" 2>/dev/null; then kill -TERM "$pid"; fi
wait "$pid" || true
if ! grep -q 'COVERAGE-DONE$' probe.log; then tail -100 probe.log >&2; exit 1; fi
perl -ne 'print "$1\n" if /(?:^|\[STDOUT\]: )(COVERAGE-.*)$/;' probe.log > "$here/runtime.log"
