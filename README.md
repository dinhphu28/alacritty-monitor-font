# Alacritty Monitor Font

An opt-in, event-driven KWin script and user-session D-Bus helper for Fedora 45,
KDE Plasma 6 Wayland, and native Alacritty 0.17.x (Cargo or RPM).

| KWin output | Alacritty font size |
|---|---:|
| eDP-1 (1920 × 1200 laptop panel) | 11.0 pt |
| DP-3 (1920 × 1080 external monitor) | 9.0 pt |
| Other eDP-* outputs | 11.0 pt |
| Other external outputs | 9.0 pt |

Both displays retain their existing 100% scaling. No changes to KScreen,
desktop scaling, KWin rules, Alacritty TOML, system-wide services, or other apps.
The helper runs as an unprivileged systemd user service.
No root access is required to install the plugin.

## Important compatibility and scope

This package deliberately uses an opt-in launcher. Standard Alacritty does not
expose a public mapping from Wayland/KWin window UUIDs to Alacritty's per-window
IPC IDs. A PID alone cannot distinguish two windows within one Alacritty process.
Existing ordinary windows, windows created by the unmodified Alacritty launcher,
and windows created with its built-in CreateNewWindow action are **not managed**.
Do not try to use a guessed ID or the global IPC ID -1.

The managed launcher uses a distinct Wayland app_id for each window.
This can change Plasma taskbar grouping, icon association and rules matching
Alacritty's original application ID. Window titles and dynamic title changes
remain available. If your pinned original Alacritty icon is important, leave it
as-is and use a separate shortcut to launch the managed terminal.

This is source/API-checked and unit-tested, not certified on a real Fedora 45
Plasma graphical session. The included smoke test is required to validate your
installed KWin, Alacritty and D-Bus environment. The development execution
environment blocked AF_UNIX sockets, so local socket and D-Bus integration tests
could not be completed there. See TESTING.md for precise results.

## Install

From a terminal in your **logged-in KDE Plasma Wayland session**:

```bash
echo "$XDG_SESSION_TYPE"   # wayland
rpm -q kwin
"$HOME/.cargo/bin/alacritty" --version
"$HOME/.cargo/bin/alacritty" msg get-config --help

# Only if these dependencies are not already installed.
sudo dnf install python3-gobject glib2 kf6-kpackage kf6-kconfig

# Run without sudo, from the extracted directory.
bash install.sh --alacritty "$HOME/.cargo/bin/alacritty"
```

The installer checks the required executables, Python Gio/GLib and the current
KWin D-Bus service, installs the helper and a new application-menu entry, installs
the KWin package, starts the helper using systemctl --user, enables the plugin and asks
KWin to reload configuration. No compositor restart is intentionally performed.
If the script is not active immediately, enable **Alacritty Monitor Font** under
System Settings → Window Management → KWin Scripts, or log out and back in.

If a Fedora package is missing, use `dnf provides '*/kpackagetool6'` or
`dnf provides '*/kwriteconfig6'` to resolve its provider. The installed Alacritty
binary must be a native executable, not Flatpak. The installer supports any
absolute executable path. Your Cargo installation at
/home/dinhphu/.cargo/bin/alacritty works without installing the RPM.

The selected absolute path is stored in
$XDG_DATA_HOME/alacritty-monitor-font/binary.json (default
~/.local/share/alacritty-monitor-font/binary.json), and both the launcher
and D-Bus helper use it. This avoids relying on Cargo PATH initialization in
a systemd user service. Running install.sh without --alacritty detects
the executable on your current PATH, then tries ~/.cargo/bin/alacritty.
To change the executable, rerun install.sh with the new path. Cargo upgrades
at the same path require no configuration changes.

### Open a terminal

Search the application launcher for **Alacritty (Monitor Font)** or run:

```bash
~/.local/bin/alacritty-monitor
```

If ~/.local/bin is in PATH, simply run `alacritty-monitor`.

You use Zsh: the launcher uses your $SHELL (or the account's shell if unset).
It does not parse [terminal.shell] from Alacritty TOML because it must start a
registration wrapper first. Use --shell or an explicit command if you need a
different shell or shell arguments.

```bash
alacritty-monitor --shell /usr/bin/zsh
alacritty-monitor --working-directory ~/projects
alacritty-monitor --title Dev -- nvim
alacritty-monitor -- /usr/bin/zsh -l
```

The wrapper execs the requested executable after registration. If registration
fails, it prints a warning and still runs your shell or requested command.

### Multiple windows and processes

Each default launch starts a separate Alacritty process with a dedicated socket.
To create another managed window in the **same** process, run from a managed
local shell:

```bash
alacritty-monitor --reuse
# or:
alacritty-monitor --reuse --title Second -- /usr/bin/zsh
```

Both windows share the socket but have different IPC window IDs and app IDs.
The helper always targets one exact window. You can open one on each monitor,
move one of them, and verify that the other does not change.

Avoid inheriting AMF_SOCKET from an unrelated session (e.g. a long-lived tmux
server or SSH environment). --reuse uses the socket in your current shell.
If in doubt, launch a new process without --reuse.

### KDE keyboard shortcut

In System Settings → Keyboard → Shortcuts, add a command/application shortcut
for `/home/YOUR_USER/.local/bin/alacritty-monitor` (replace YOUR_USER).
Use this shortcut instead of the standard Alacritty application entry.

Optional Zsh convenience aliases:

```zsh
alias amf="$HOME/.local/bin/alacritty-monitor"
alias amfn="$HOME/.local/bin/alacritty-monitor --reuse"
```

Optional Alacritty binding to open a new managed *process* using a previously
unused key combination. Replace the absolute path and merge this into existing
[[keyboard.bindings]] rather than replacing your bindings:

```toml
[[keyboard.bindings]]
key = "N"
mods = "Control|Shift"
command = { program = "/home/YOUR_USER/.local/bin/alacritty-monitor" }
```

If a conflicting existing binding uses this key, remove/change that binding.
The installer does not modify your shell or Alacritty configuration.

## Configure monitor sizes

Edit ~/.config/alacritty-monitor-font/config.json (or $XDG_CONFIG_HOME):

```json
{
  "internal_font_size": 11.0,
  "external_font_size": 9.0,
  "internal_prefixes": ["eDP-"],
  "outputs": {
    "eDP-1": 11.0,
    "DP-3": 9.0
  }
}
```

Explicit output names take priority, then prefix matches, then external default.
Changes are evaluated on the next managed window activation or output event;
move the window or switch focus away and back. Font sizes are validated.
The original configuration file is retained on reinstallation.

KWin chooses the output according to the window's center. Moving a window
partially onto another monitor does not necessarily change its output.
Manual zoom shortcuts still work but the monitor policy is applied again after
a transition to a differently sized output. Alacritty may initially open using
its configured font size and update shortly after the window is mapped.

## Architecture and exact window mapping

```mermaid
flowchart TD
    Launch[Managed launcher generates UUID] --> A[Alacritty Wayland app_id contains UUID]
    Launch --> B[Child wrapper receives same UUID]
    A --> K[KWin reads app_id, PID and output]
    B --> R[Read ALACRITTY_WINDOW_ID, explicit socket and parent PID]
    K --> O[Observe D-Bus event]
    R --> G[Register D-Bus event]
    O --> H[Helper correlates UUID + PID + process start time]
    G --> H
    H --> V[Validate socket belongs to observed process]
    V --> I[Target exact socket and window ID]
    I --> F[Update font.size and verify runtime config]
    K --> |outputChanged| O
```

1. Launcher creates a random 128-bit UUID and assigns a Wayland app_id
   matching io.github.alacrittymonitorfont.w<UUID>.
2. The same token and explicit socket are passed to a child wrapper via
   Alacritty's -e command support.
3. The wrapper reads ALACRITTY_WINDOW_ID, registers the token, parent process
   PID, process start time, socket and exact numeric IPC ID, and execs the shell.
4. KWin watches windowAdded, windowRemoved, windowClassChanged, outputChanged,
   screensChanged and activation. It sends only events for matching managed
   window classes. Existing managed windows are enumerated when the script loads.
5. Helper matches the registration and observation by token and PID (also
   process start time to guard against PID reuse), in either arrival order.
6. Before updating, it verifies that the socket is a user-owned listening socket
   held by that same PID using /proc/net/unix and /proc/PID/fd. If the relationship
   cannot be established, it fails closed instead of applying a global change.
7. It executes the equivalent of:
   `alacritty msg --socket SOCKET config --window-id ID font.size=11.0`.
   It then reads targeted runtime config to check the requested size.
8. Rapid output changes are debounced for 80 ms. Each window has at most one
   IPC operation in flight, with the most recent event superseding queued work.
   A failed IPC operation triggers at most three one-shot delayed retries.
   There is no background monitor polling or sleep loop.
9. Session-local registration state survives helper restarts; the next
   compositor event can reapply policy. Window removal deletes the record.

The API takes only strings over D-Bus to avoid Qt/JavaScript floating-point
rounding of 64-bit Alacritty IDs. Runtime state is kept under
$XDG_RUNTIME_DIR/amf (mode 0700); there is no network listener. This is
cooperation between processes in the same logged-in user session, not a
security boundary against other programs running as that user.

## Diagnostics

Check the helper service (starts at user login and is restarted on failure):

```bash
systemctl --user status alacritty-monitor-font.service
journalctl --user -u alacritty-monitor-font.service -b
```

The service uses Type=dbus and BusName so systemd waits for it to acquire
the session bus name. It is enabled under the user default.target and
sleeps in the GLib event loop when idle. This does not depend on D-Bus
discovering a newly created .service file. Upgrading from 1.0.1 removes
the legacy activation file. No logout or restart of D-Bus is necessary.

Check the helper is reachable:

```bash
gdbus call --session \
  --dest io.github.alacrittymonitorfont.Helper \
  --object-path /io/github/alacrittymonitorfont/Helper \
  --method io.github.alacrittymonitorfont.Helper.Ping
# ('ready',)
```

In a managed terminal, check its identity and the applied configuration:

```bash
printf 'token=%s\nsocket=%s\nwindow=%s\n' "$AMF_TOKEN" "$AMF_SOCKET" "$ALACRITTY_WINDOW_ID"
alacritty msg --socket "$AMF_SOCKET" get-config --window-id "$ALACRITTY_WINDOW_ID" |
  jq '.font.size'
```

jq is optional; without it, the output is JSON. Avoid pasting a full get-config
result publicly; it may contain local environment configuration.

Inspect just the window's registration:

```bash
cat "$XDG_RUNTIME_DIR/amf/$AMF_TOKEN.json"
```

It should have pid, start, socket, wid and output. Missing output suggests KWin
has not observed the app_id; missing wid/socket suggests registration failed.

KWin and helper logs:

```bash
journalctl --user -u alacritty-monitor-font.service -b
journalctl --user -b | grep 'alacritty-monitor-font'
```

If installation stops with ServiceUnknown (name is not activatable) on an
older release, rerun the 1.0.2 installer and check the user service above.
Do not restart the session bus or KWin to resolve it.

Restart the helper if needed:

```bash
systemctl --user restart alacritty-monitor-font.service
```

For foreground debugging, stop the unit, then run the helper directly:

```bash
systemctl --user stop alacritty-monitor-font.service
/usr/bin/python3 "${XDG_DATA_HOME:-$HOME/.local/share}/alacritty-monitor-font/helper.py"
```

After exiting the foreground helper, restore normal operation:

```bash
systemctl --user start alacritty-monitor-font.service
```

If verification reports a mismatch but the visual size changed, inspect only
the font section returned by get-config. The helper assumes Alacritty 0.17's
JSON runtime config exposes font.size as a number or numeric string.

If the helper cannot validate /proc socket ownership, don't bypass this check:
confirm Alacritty is the configured native binary and KWin reports its PID.
A restrictive SELinux or procfs policy can prevent the helper's check.

## Uninstall

From the extracted directory, as your desktop user:

```bash
bash uninstall.sh
```

This disables/removes the KWin script, stops and disables the systemd user
service, removes the helper and separate
application entry. It does not touch currently running
terminal processes, their sockets, your Alacritty config, or display settings.
The existing windows retain their last runtime font size; close/reopen via
ordinary Alacritty to return to normal, or set your preferred size explicitly:

```bash
alacritty msg --socket "$AMF_SOCKET" config --window-id "$ALACRITTY_WINDOW_ID" font.size=9.0
```

Configuration is preserved for reinstall. After all managed windows are closed
and the helper is uninstalled, you may remove the utility's dedicated
~/.config/alacritty-monitor-font and $XDG_RUNTIME_DIR/amf directories.
Don't delete the socket directory while managed windows are still open.
Remove any optional alias or keyboard shortcut you manually created.

## Upstream references

- systemd service API: https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html
- Fedora KWin packages: https://packages.fedoraproject.org/pkgs/kwin/kwin/
- Fedora Alacritty: https://packages.fedoraproject.org/pkgs/rust-alacritty/alacritty/
- KWin API: https://develop.kde.org/docs/plasma/kwin/api/
- KWin packaging and enablement: https://develop.kde.org/docs/plasma/kwin/
- Alacritty CLI: https://alacritty.org/cmd-alacritty.html
- Alacritty IPC CLI: https://alacritty.org/cmd-alacritty-msg.html
- Alacritty configuration: https://alacritty.org/config-alacritty.html
- Alacritty event handling (upstream main branch): https://github.com/alacritty/alacritty/blob/master/alacritty/src/event.rs
- Alacritty window creation (upstream main branch): https://github.com/alacritty/alacritty/blob/master/alacritty/src/window_context.rs

Fedora 45 package listings consulted on 2026-12-17 identify Alacritty 0.17.0
and the Plasma 6.8 KWin series. Cargo may have installed a different Alacritty
version; the installer checks for the IPC subcommands, but runtime compatibility
is still subject to the acceptance tests.
