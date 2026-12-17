// SPDX-License-Identifier: MIT
// All D-Bus arguments are strings, avoiding Qt integer-width conversion.
const service = "io.github.alacrittymonitorfont.Helper";
const path = "/io/github/alacrittymonitorfont/Helper";
const prefix = /^io\.github\.alacrittymonitorfont\.w([a-f0-9]{32})$/;
const tracked = new Map();

function send(method, ...args) {
    callDBus(service, path, service, method, ...args);
}
function refresh(window, entry, force) {
    const match = prefix.exec(String(window.resourceClass));
    const token = match ? match[1] : "";
    const pid = String(window.pid);
    const output = window.output ? String(window.output.name) : "";
    if (entry.token && (entry.token !== token || entry.pid !== pid)) {
        send("Forget", entry.token, entry.pid);
        entry.token = "";
        entry.output = "";
    }
    if (!token || !window.normalWindow || !output || Number(pid) <= 0) return;
    if (force || entry.token !== token || entry.output !== output) {
        entry.token = token;
        entry.pid = pid;
        entry.output = output;
        send("Observe", token, pid, output);
    }
}
function attach(window) {
    const key = String(window.internalId);
    if (tracked.has(key)) return;
    // Usually the app_id is available before windowAdded. Watch class changes
    // too, so late app_id assignment is handled.
    const entry = {window, token: "", pid: "", output: ""};
    tracked.set(key, entry);
    window.outputChanged.connect(() => refresh(window, entry, false));
    window.windowClassChanged.connect(() => refresh(window, entry, false));
    refresh(window, entry, true);
}
function detach(window) {
    const key = String(window.internalId);
    const entry = tracked.get(key);
    if (!entry) return;
    if (entry.token) send("Forget", entry.token, entry.pid);
    tracked.delete(key);
}
workspace.windowAdded.connect(attach);
workspace.windowRemoved.connect(detach);
workspace.screensChanged.connect(() => {
    tracked.forEach(entry => refresh(entry.window, entry, true));
});
// Resync after a helper restart on the next activation, no polling.
workspace.windowActivated.connect(window => {
    if (!window) return;
    const entry = tracked.get(String(window.internalId));
    if (entry) refresh(window, entry, true);
});
const existing = typeof workspace.windowList === "function"
    ? workspace.windowList() : workspace.stackingOrder;
for (let i = 0; i < existing.length; i++) attach(existing[i]);
print("alacritty-monitor-font: watcher ready");
