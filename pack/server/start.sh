#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
java_bin=${JAVA:-java}
heap=${MAX_RAM:-6G}
initial=${MIN_RAM:-2G}
if ! "$java_bin" -version 2>&1 | grep -Eq 'version "21([."-]|$)'; then
  echo 'Java 21 is required. Set JAVA to the full path of a Java 21 executable.' >&2
  exit 1
fi
exec "$java_bin" "-Xms$initial" "-Xmx$heap" -jar fabric-server.jar nogui
