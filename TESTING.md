# Validation

## Tests included

From the source directory:

```bash
/usr/bin/python3 -m unittest discover -s tests -v
node tests/test_kwin.js
bash tests/test_dbus.sh
bash -n install.sh uninstall.sh
node --check kwin-script/contents/code/main.js
```

Python tests exercise arrival order, distinct windows in one process, rapid
output events, conflicting registrations, rejection of the broadcast ID -1,
configuration precedence, custom executable paths independent of PATH, cleanup, targeted IPC command construction, and
real Unix socket ownership when supported. Node tests exercise the KWin script
against a mock of its signal/property API. Node is a test-only dependency.
D-Bus tests use a disposable session bus and a temporary runtime directory.

## Results in the development environment

- Python: 7 passed; 1 skipped (Unix socket creation denied by the execution environment).
- KWin JavaScript mock tests: passed.
- Bash and JavaScript syntax checks: passed.
- Python compile checks: passed.
- Disposable D-Bus session could not start: Unix sockets were forbidden by
  the execution environment. The D-Bus test is included to run on Fedora.
- Native KWin graphical session, systemd user service startup and real Alacritty GUI were unavailable.

These results are not proof of actual GUI compatibility. No installation
was performed on the user's laptop.

## Manual Fedora 45 acceptance checklist

| Test | Procedure | Expected |
|---|---|---|
| Dependencies | Run rpm -q kwin and ~/.cargo/bin/alacritty --version, then the installer | Plugin enabled, systemd user service active and helper Ping ready |
| First managed window | Run alacritty-monitor and move it onto eDP-1 | Font 11.0; runtime config reports 11 |
| External screen | Move that window onto DP-3 | Font 9.0 |
| Return | Move window back to eDP-1 | Font 11.0 |
| Other external | Connect another external output and move there | Font 9.0 |
| Independent processes | Start two alacritty-monitor processes, one per monitor | Independent sizes; distinct sockets |
| Same process | From a managed shell run alacritty-monitor --reuse | Same socket, distinct IDs/tokens |
| Target isolation | Put those two windows on different displays, move only one | Only moved window changes |
| Dynamic title | Open Neovim or change title; move window | Still matches and updates |
| Hot unplug | Unplug external monitor while a managed terminal is there | KWin relocation triggers 11.0 |
| Unmanaged windows | Open ordinary Alacritty and Firefox; move them | No change to their configuration |
| Scale | Run kscreen-doctor -o | Both Scales still 1 |
| Rapid drag | Drag back and forth several times, finish on DP-3 | Final font 9.0 |
| Restart helper | systemctl --user restart alacritty-monitor-font.service, then activate or move a managed window | Service owns bus name and applies policy |
| Uninstall | Run uninstall.sh while shell is open | Shell remains; no further automatic font changes |

To verify exact settings inside each managed terminal:
```bash
echo "$AMF_SOCKET $ALACRITTY_WINDOW_ID $AMF_TOKEN"
alacritty msg --socket "$AMF_SOCKET" get-config --window-id "$ALACRITTY_WINDOW_ID" |
    jq '.font.size'
```

Report the relevant log entries, KWin and Alacritty versions, the registration
fields and test outcome if any step fails. Do not share full configuration
dumps containing environment variables.
