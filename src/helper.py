#!/usr/bin/python3
"""Systemd-managed session D-Bus helper. No polling; one-shot retries follow actual events."""
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from gi.repository import Gio, GLib
from common import (ALACRITTY, SERVICE, OBJECT, runtime, valid_token,
                    valid_window_id, socket_path, proc_start,
                    validate_socket, atomic_json, read_json, size_for)

LOG = logging.getLogger("alacritty-monitor-font")
XML = f"""<node><interface name="{SERVICE}">
  <method name="Observe"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/></method>
  <method name="Register"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="s" direction="in"/></method>
  <method name="Forget"><arg type="s" direction="in"/><arg type="s" direction="in"/></method>
  <method name="Ping"><arg type="s" direction="out"/></method>
  <method name="Quit"/>
</interface></node>"""

def ipc_apply(record, size):
    """Check the socket belongs to the compositor PID, then send targeted IPC."""
    socket = validate_socket(record["socket"], record["pid"], record["start"])
    wid = valid_window_id(record["wid"])
    base = [ALACRITTY, "msg", "--socket", str(socket)]
    # The config command can return before the GUI processes its event.
    subprocess.run(base + ["config", "--window-id", wid, f"font.size={size}"],
                   check=True, timeout=2, capture_output=True)
    result = subprocess.run(base + ["get-config", "--window-id", wid],
                            check=True, timeout=2, capture_output=True, text=True)
    effective = json.loads(result.stdout)["font"]["size"]
    if abs(float(effective) - size) > 0.01:
        raise ValueError(f"font verification expected {size}, received {effective}")

class Helper:
    def __init__(self, apply=ipc_apply):
        self.root = runtime()
        self.apply = apply
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.loop = GLib.MainLoop()
        self.timers = {}
        self.inflight = set()
        self.generation = {}
        self.last = {}
        self.attempts = {}

    def file(self, token):
        return self.root / (valid_token(token)+".json")

    def load(self, token):
        return read_json(self.file(token))

    def save(self, token, record):
        atomic_json(self.file(token), record)

    def observe(self, token, pid, output):
        valid_token(token)
        pid = int(pid)
        start = proc_start(pid)
        if not output or len(output) > 128:
            raise ValueError("invalid output name")
        record = self.load(token)
        if record and (record["pid"], record["start"]) != (pid, start):
            raise ValueError("token already belongs to another process")
        self.save(token, record | {"pid": pid, "start": start, "output": output})
        self.schedule(token)

    def register(self, token, pid, start, socket, wid):
        valid_token(token)
        pid = int(pid)
        if proc_start(pid) != start:
            raise ValueError("registration process has exited")
        socket = str(socket_path(socket))
        valid_window_id(wid)
        record = self.load(token)
        if record and (record["pid"], record["start"]) != (pid, start):
            raise ValueError("registration PID mismatch")
        if "wid" in record and (record["wid"], record["socket"]) != (wid, socket):
            raise ValueError("conflicting window registration")
        self.save(token, record | {"pid": pid, "start": start, "socket": socket, "wid": wid})
        self.schedule(token)

    def forget(self, token, pid):
        record = self.load(token)
        if not record or int(pid) != record["pid"]:
            return
        self.file(token).unlink(missing_ok=True)
        if token in self.timers:
            GLib.source_remove(self.timers.pop(token))
        self.last.pop(token, None)
        self.attempts.pop(token, None)
        self.generation.pop(token, None)

    def schedule(self, token):
        self.generation[token] = self.generation.get(token, 0) + 1
        self.attempts[token] = 0
        if token in self.timers:
            GLib.source_remove(self.timers.pop(token))
        if token not in self.inflight:
            self.arm(token, 80)

    def arm(self, token, delay):
        self.timers[token] = GLib.timeout_add(delay, self.dispatch, token)

    def dispatch(self, token):
        self.timers.pop(token, None)
        record = self.load(token)
        if not all(key in record for key in ("socket", "wid", "output")):
            return GLib.SOURCE_REMOVE  # wait for matching registration/observation
        try:
            size = size_for(record["output"])
        except Exception as exc:
            LOG.error("invalid configuration: %s", exc)
            return GLib.SOURCE_REMOVE
        target = (record["pid"], record["start"], record["socket"], record["wid"], size)
        if self.last.get(token) == target:
            return GLib.SOURCE_REMOVE
        generation = self.generation[token]
        self.inflight.add(token)
        future = self.pool.submit(self.apply, record, size)
        future.add_done_callback(lambda f: GLib.idle_add(
            self.finished, token, generation, target, record["output"], f))
        return GLib.SOURCE_REMOVE

    def finished(self, token, generation, target, output, future):
        self.inflight.discard(token)
        if token not in self.generation:
            return GLib.SOURCE_REMOVE
        exc = future.exception()
        if exc is None:
            self.last[token] = target
            LOG.info("window=%s id=%s output=%s font=%s", token[:8], target[3], output, target[4])
        else:
            # A failed verification leaves the state unknown, so don't retain
            # a prior success that might suppress the next update.
            self.last.pop(token, None)
        if self.generation[token] != generation:
            self.arm(token, 80)  # newer event arrived while IPC was in flight
        elif exc is not None:
            n = self.attempts[token]
            if n < 3:
                self.attempts[token] = n + 1
                self.arm(token, (150, 400, 1000)[n])
            else:
                LOG.warning("window=%s output=%s failed after bounded retries: %s",
                            token[:8], output, exc)
        return GLib.SOURCE_REMOVE

    def handle(self, connection, sender, object_path, interface, method, params, invocation):
        try:
            args = params.unpack()
            if method == "Observe":
                self.observe(*args)
            elif method == "Register":
                self.register(*args)
            elif method == "Forget":
                self.forget(*args)
            elif method == "Ping":
                invocation.return_value(GLib.Variant("(s)", ("ready",)))
                return
            elif method == "Quit":
                invocation.return_value(None)
                self.loop.quit()
                return
            else:
                raise ValueError("unknown method")
            invocation.return_value(None)
        except Exception as exc:
            LOG.warning("%s rejected: %s", method, exc)
            invocation.return_dbus_error(SERVICE+".Error", str(exc))

    def run(self):
        conn = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        node = Gio.DBusNodeInfo.new_for_xml(XML)
        registration = conn.register_object(OBJECT, node.interfaces[0], self.handle, None, None)
        reply = conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                               "org.freedesktop.DBus", "RequestName",
                               GLib.Variant("(su)", (SERVICE, 4)),
                               GLib.VariantType.new("(u)"), Gio.DBusCallFlags.NONE, 3000, None)
        if reply.unpack()[0] not in (1, 4):
            raise RuntimeError("helper bus name already owned")
        LOG.info("helper ready")
        try:
            self.loop.run()
        finally:
            self.pool.shutdown(wait=True, cancel_futures=True)
            conn.unregister_object(registration)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    Helper().run()
