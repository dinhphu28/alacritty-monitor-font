#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
id=alacritty-monitor-font
service=io.github.alacrittymonitorfont.Helper
data=${XDG_DATA_HOME:-"$HOME/.local/share"}
config=${XDG_CONFIG_HOME:-"$HOME/.config"}
homebin="$HOME/.local/bin"
app="$data/$id"
unit="$id.service"
unit_dir="$config/systemd/user"

binary=""
case ${1:-} in
  --alacritty)
    [[ $# == 2 ]] || { echo "Usage: $0 [--alacritty /absolute/path/to/alacritty]" >&2; exit 2; }
    binary=$2
    ;;
  "")
    [[ $# == 0 ]] || exit 2
    # Prefer the user's normal command, then Cargo's usual installation path.
    binary="$(command -v alacritty || true)"
    [[ -n "$binary" ]] || binary="$HOME/.cargo/bin/alacritty"
    ;;
  *) echo "Usage: $0 [--alacritty /absolute/path/to/alacritty]" >&2; exit 2 ;;
esac
if [[ "$binary" != /* || ! -f "$binary" || ! -x "$binary" ]]; then
  echo "Alacritty executable not found: $binary (use --alacritty /absolute/path)" >&2
  exit 1
fi

if (( EUID == 0 )); then echo "Run this as your desktop user, not root." >&2; exit 1; fi
if [[ ${XDG_SESSION_TYPE:-} != wayland ]]; then echo "Run from a Plasma Wayland session." >&2; exit 1; fi
for cmd in /usr/bin/python3 /usr/bin/gdbus kpackagetool6 kwriteconfig6 systemctl; do
  command -v "$cmd" >/dev/null || { echo "Missing $cmd; see README." >&2; exit 1; }
done
/usr/bin/python3 -c 'from gi.repository import Gio, GLib'
"$binary" --version
"$binary" msg get-config --help >/dev/null
"$binary" msg config --help >/dev/null
"$binary" msg create-window --help >/dev/null
gdbus call --session --dest org.kde.KWin --object-path /KWin --method org.freedesktop.DBus.Peer.Ping >/dev/null
systemctl --user show-environment >/dev/null
mkdir -p "$app" "$homebin" "$config/$id" "$data/applications" "$unit_dir"
# Refuse unrelated files at the launcher location.
link="$homebin/alacritty-monitor"
if [[ -e "$link" || -L "$link" ]]; then
  [[ -L "$link" && "$(readlink "$link")" == "$app/launcher.py" ]] || {
    echo "Refusing to overwrite unrelated $link" >&2; exit 1;
  }
fi
# Disable a previous version first, so it cannot reactivate the helper.
if [[ -d "$data/kwin/scripts/$id" ]]; then
  kwriteconfig6 --file kwinrc --group Plugins --key "${id}Enabled" false
  gdbus call --session --dest org.kde.KWin --object-path /KWin --method org.kde.KWin.reconfigure >/dev/null
fi
# Stop the managed service (if installed) and any legacy D-Bus-activated helper.
if [[ -f "$unit_dir/$unit" ]]; then
  systemctl --user stop "$unit"
fi
# Retire the old activation file. ReloadConfig is best effort, not a dependency.
rm -f -- "$data/dbus-1/services/$service.service"
gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
  --method org.freedesktop.DBus.ReloadConfig >/dev/null 2>&1 || true
# Stop a previous helper only if currently running; do not activate unnecessarily.
gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
  --method org.freedesktop.DBus.NameHasOwner "$service" | grep -q true && \
  gdbus call --session --dest "$service" --object-path /io/github/alacrittymonitorfont/Helper \
  --method "$service.Quit" >/dev/null || true
# Quit replies before the process exits. Wait briefly for name release on upgrades.
for _ in {1..50}; do
  if ! gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
      --method org.freedesktop.DBus.NameHasOwner "$service" | grep -q true; then break; fi
  sleep .1
done
if gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
    --method org.freedesktop.DBus.NameHasOwner "$service" | grep -q true; then
  echo "Previous helper still active; close managed windows and retry installation." >&2
  exit 1
fi
install -m 644 src/common.py "$app/common.py"
install -m 755 src/helper.py src/launcher.py "$app/"
ln -sfn "$app/launcher.py" "$link"
[[ -f "$config/$id/config.json" ]] || install -m 644 config.json "$config/$id/config.json"
/usr/bin/python3 - "$app" "$data" "$link" "$binary" "$unit_dir/$unit" <<'PY'
from pathlib import Path
import sys
import json
app, data, launcher = map(Path, sys.argv[1:4])
(app/"binary.json").write_text(json.dumps({"alacritty": sys.argv[4]})+"\n")
# Desktop Exec and systemd ExecStart use double quotes.
def quote(s):
    s = str(s)
    if any(c in s for c in '\n\r'):
        raise SystemExit("Unsupported newline in install path")
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'
# A user unit directly owns the session bus name; no activation-file lookup.
unit_path = Path(sys.argv[5])
unit_path.write_text(
    "[Unit]\nDescription=Alacritty Monitor Font helper\n"
    "After=dbus.socket\n"
    "[Service]\nType=dbus\nBusName=io.github.alacrittymonitorfont.Helper\n"
    "ExecStart=/usr/bin/python3 " + quote(str(app/"helper.py").replace("%", "%%").replace("$", "$$")) + "\n"
    "Restart=on-failure\nRestartSec=1s\nTimeoutStartSec=15s\n"
    "[Install]\nWantedBy=default.target\n")
(data/"applications/io.github.alacrittymonitorfont.desktop").write_text(
    "[Desktop Entry]\nType=Application\nName=Alacritty (Monitor Font)\n"
    "Comment=Alacritty with automatic per-monitor font sizing\n"
    "Exec=" + quote(launcher) + "\nIcon=Alacritty\nTerminal=false\n"
    "Categories=System;TerminalEmulator;\nStartupNotify=false\n")
PY
if [[ -d "$data/kwin/scripts/$id" ]]; then
  kpackagetool6 --type=KWin/Script --upgrade "$PWD/kwin-script"
else
  kpackagetool6 --type=KWin/Script --install "$PWD/kwin-script"
fi
# Explicitly start via the systemd user manager, independent of D-Bus service discovery.
systemctl --user daemon-reload
if ! systemctl --user enable --now "$unit"; then
  echo "Helper failed to start. Inspect: journalctl --user -u $unit -b" >&2
  exit 1
fi
# Verify bus ownership and responsiveness before enabling KWin.
gdbus call --session --dest "$service" --object-path /io/github/alacrittymonitorfont/Helper --method "$service.Ping"
kwriteconfig6 --file kwinrc --group Plugins --key "${id}Enabled" true
gdbus call --session --dest org.kde.KWin --object-path /KWin --method org.kde.KWin.reconfigure >/dev/null
echo "Alacritty executable: $binary"
echo "Installed. Open 'Alacritty (Monitor Font)' or run $link"
echo "Existing ordinary Alacritty windows are unchanged."
