import os
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
from gi.repository import GLib
from common import runtime, size_for, atomic_json, validate_socket, proc_start, valid_window_id, alacritty_binary
from helper import Helper, ipc_apply
import json
import subprocess

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.tmp.name,
                                           "XDG_CONFIG_HOME": self.tmp.name})
        self.env.start()
        self.calls = []
        self.helper = Helper(lambda record, size: self.calls.append((record["wid"], size)))
        self.pid = str(os.getpid())
        self.start = proc_start(self.pid)
        self.socket = str(runtime()/("a"*32+".sock"))

    def tearDown(self):
        for token in list(self.helper.generation):
            self.helper.forget(token, self.pid)
        self.helper.pool.shutdown(wait=True)
        self.env.stop()
        self.tmp.cleanup()

    def wait(self, count):
        ctx = GLib.MainContext.default()
        deadline = time.monotonic()+2
        while time.monotonic() < deadline:
            while ctx.pending(): ctx.iteration(False)
            if len(self.calls) >= count and not self.helper.inflight: return
            time.sleep(.005)
        self.fail(f"calls: {self.calls}")

    def reg(self, token, wid):
        self.helper.register(token, self.pid, self.start, self.socket, wid)

    def obs(self, token, output):
        self.helper.observe(token, self.pid, output)

    def test_two_windows_same_process_and_reverse_order(self):
        a, b = "a"*32, "b"*32
        self.reg(a, "101")
        self.obs(a, "eDP-1")
        self.obs(b, "DP-3")
        self.reg(b, "202")
        self.wait(2)
        self.assertCountEqual(self.calls, [("101",11.0),("202",9.0)])
        self.obs(a, "DP-3")
        self.wait(3)
        self.assertEqual(self.calls[-1], ("101",9.0))
        self.obs(b, "eDP-1")
        self.wait(4)
        self.assertEqual(self.calls[-1], ("202",11.0))

    def test_rapid_movement_coalesces(self):
        a = "c"*32
        self.reg(a, "303")
        for output in ["DP-3","eDP-1","DP-3","eDP-1"]:
            self.obs(a, output)
        self.wait(1)
        self.assertEqual(self.calls, [("303",11.0)])

    def test_registration_conflicts_fail_closed(self):
        a = "d"*32
        self.reg(a, "1")
        with self.assertRaises(ValueError): self.reg(a, "2")
        with self.assertRaises(ValueError): self.reg("e"*32, "-1")
        self.assertEqual(self.calls, [])

    def test_forget_cancels_pending_and_removes_record(self):
        a = "e"*32
        self.reg(a, "1")
        self.obs(a, "eDP-1")
        self.helper.forget(a, self.pid)
        self.assertFalse(self.helper.file(a).exists())
        self.assertEqual(self.calls, [])
        self.assertFalse(self.helper.timers)

    def test_custom_binary_path(self):
        settings = Path(self.tmp.name)/"binary.json"
        atomic_json(settings, {"alacritty":"/home/dinhphu/.cargo/bin/alacritty"})
        with patch.dict(os.environ, {"PATH":"/usr/bin"}):
            self.assertEqual(alacritty_binary(settings), "/home/dinhphu/.cargo/bin/alacritty")
        atomic_json(settings, {"alacritty":"alacritty"})
        with self.assertRaises(ValueError):
            alacritty_binary(settings)

    def test_config(self):
        self.assertEqual(size_for("eDP-7"), 11.0)
        self.assertEqual(size_for("HDMI-A-1"), 9.0)
        config = Path(self.tmp.name)/"custom.json"
        atomic_json(config, {"outputs":{"DP-3":13.0}})
        self.assertEqual(size_for("DP-3", config), 13.0)
    def test_socket_validation(self):
        try:
            listener = socket.socket(socket.AF_UNIX)
        except PermissionError:
            self.skipTest("execution environment prohibits Unix sockets")
        with listener:
            listener.bind(self.socket)
            listener.listen()
            self.assertEqual(str(validate_socket(self.socket, self.pid, self.start)), self.socket)
            with self.assertRaises(ValueError): validate_socket(self.socket, self.pid, "0")

    def test_ipc_exact_args(self):
        rec = {"pid":int(self.pid),"start":self.start,"socket":self.socket,"wid":"18446744073709551615"}
        response = subprocess.CompletedProcess([],0,stdout=json.dumps({"font":{"size":11.0}}))
        with patch("helper.validate_socket", return_value=Path(self.socket)), patch("helper.subprocess.run",return_value=response) as run:
            ipc_apply(rec, 11.0)
            args = [c.args[0] for c in run.call_args_list]
            self.assertEqual(args[0][-4:], ["config","--window-id",rec["wid"],"font.size=11.0"])
            self.assertEqual(args[1][-3:], ["get-config","--window-id",rec["wid"]])
            self.assertNotIn("-1", args[0])

if __name__ == "__main__":
    unittest.main()
