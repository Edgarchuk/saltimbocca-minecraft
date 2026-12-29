#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
source_run=$(cd "${1:?pass the bootstrapped Every Compat snapshot run directory}" && pwd)
java_home=${JAVA_HOME:?set JAVA_HOME to JDK 21}
work=$(mktemp -d "${TMPDIR:-/tmp}/hearth-stone.XXXXXXXX")
echo "Isolated probe directory: $work" >&2
trap 'rm -rf "$work"' EXIT
for name in .fabric libraries versions config world fabric-server.jar eula.txt server.properties; do
  cp -R "$source_run/$name" "$work/"
done
mkdir "$work/mods" "$work/classes"
for jar in "$source_run"/mods/*.jar; do
  case ${jar##*/} in saltimbocca-compat-probe.jar) continue;; esac
  cp "$jar" "$work/mods/"
done
approved="$here/../../../pack/packwiz/mods/saltimbocca-chipped-brick-wool.jar"
if [[ -f $approved ]]; then cp "$approved" "$work/mods/"; fi
cd "$work"
# Do not listen outside loopback, and do not use a fixed port.
perl -pi -e 's/^server-ip=.*/server-ip=127.0.0.1/; s/^server-port=.*/server-port=0/; s/^enable-(query|rcon)=.*/enable-$1=false/' server.properties
voice=config/voicechat/voicechat-server.properties
if [[ -f $voice ]]; then
  perl -pi -e 's/^port=.*/port=0/; s/^bind_address=.*/bind_address=127.0.0.1/' "$voice"
fi
cp=$(find "$work/.fabric" "$work/libraries" "$work/mods" -name '*.jar' -print | paste -sd : -)
"$java_home/bin/javac" -proc:none -cp "$cp" -d classes "$here/StoneProbe.java"
printf '%s\n' '{"schemaVersion":1,"id":"hearth_stone_probe","version":"1.0.0","environment":"server","entrypoints":{"server":["StoneProbe"]}}' > classes/fabric.mod.json
"$java_home/bin/jar" cf mods/hearth-stone-probe.jar -C classes .
"$java_home/bin/java" -Xmx4G -jar fabric-server.jar nogui </dev/null > probe.log 2>&1 &
pid=$!
for ((i=0; i<180; i++)); do
  if grep -q 'STONE-DONE$' probe.log || ! kill -0 "$pid" 2>/dev/null; then break; fi
  sleep 1
done
# Give the disposable world a chance to finish shutdown before cleaning up.
for ((i=0; i<20; i++)); do
  if ! kill -0 "$pid" 2>/dev/null; then break; fi
  sleep 1
done
if kill -0 "$pid" 2>/dev/null; then kill -KILL "$pid"; fi
wait "$pid" 2>/dev/null || true
if ! grep -q 'STONE-DONE$' probe.log; then
  tail -100 probe.log >&2
  exit 1
fi
perl -ne 'print "$1\n" if /(?:^|\[STDOUT\]: )(STONE-.*)$/;' probe.log
