#!/usr/bin/env bash
set -euo pipefail
id=alacritty-monitor-font
service=io.github.alacrittymonitorfont.Helper
data=${XDG_DATA_HOME:-"$HOME/.local/share"}
link="$HOME/.local/bin/alacritty-monitor"
app="$data/$id"
config=${XDG_CONFIG_HOME:-"$HOME/.config"}
unit="$id.service"
if (( EUID == 0 )); then echo "Run as your desktop user, not root." >&2; exit 1; fi
kwriteconfig6 --file kwinrc --group Plugins --key "${id}Enabled" false
gdbus call --session --dest org.kde.KWin --object-path /KWin --method org.kde.KWin.reconfigure >/dev/null
if [[ -d "$data/kwin/scripts/$id" ]]; then
  kpackagetool6 --type=KWin/Script --remove "$id"
fi
if [[ -f "$config/systemd/user/$unit" ]]; then
  systemctl --user disable --now "$unit"
  rm -f -- "$config/systemd/user/$unit"
  systemctl --user daemon-reload
fi
rm -f -- "$data/dbus-1/services/$service.service" "$data/applications/io.github.alacrittymonitorfont.desktop"
gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
  --method org.freedesktop.DBus.ReloadConfig >/dev/null 2>&1 || true
if gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
    --method org.freedesktop.DBus.NameHasOwner "$service" | grep -q true; then
  gdbus call --session --dest "$service" --object-path /io/github/alacrittymonitorfont/Helper --method "$service.Quit" >/dev/null || true
fi
if [[ -L "$link" && "$(readlink "$link")" == "$app/launcher.py" ]]; then rm -- "$link"; fi
rm -f -- "$app/launcher.py" "$app/helper.py" "$app/common.py" "$app/binary.json"
# Leave running Alacritty processes and their sockets alone.
echo "Uninstalled. Config and runtime socket directory are retained."
echo "Existing terminal windows keep their last size until closed or manually changed."
