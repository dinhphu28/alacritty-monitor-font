#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
export XDG_RUNTIME_DIR="$(mktemp -d)"
trap 'rm -rf -- "$XDG_RUNTIME_DIR"' EXIT
dbus-run-session -- bash -eu -c '
service=io.github.alacrittymonitorfont.Helper
path=/io/github/alacrittymonitorfont/Helper
/usr/bin/python3 src/helper.py &
pid=$!
trap "kill $pid 2>/dev/null || true" EXIT
# Tests only: wait for the bus name to be acquired.
for i in {1..50}; do
  if gdbus call --session --dest "$service" --object-path "$path" --method "$service.Ping" 2>/dev/null; then break; fi
  sleep .05
done
token=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
gdbus call --session --dest "$service" --object-path "$path" --method "$service.Observe" "$token" "$$" eDP-1
test -f "$XDG_RUNTIME_DIR/amf/$token.json"
gdbus call --session --dest "$service" --object-path "$path" --method "$service.Forget" "$token" "$$"
test ! -e "$XDG_RUNTIME_DIR/amf/$token.json"
gdbus call --session --dest "$service" --object-path "$path" --method "$service.Quit"
wait "$pid"
'
