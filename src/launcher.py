#!/usr/bin/python3
"""Launch a managed window, or register its IPC identity from inside the PTY."""
import argparse
import os
from pathlib import Path
import pwd
import subprocess
import sys
import uuid

from common import (ALACRITTY, APP_PREFIX, SERVICE, OBJECT, runtime,
                    socket_path, valid_token, valid_window_id, proc_start)

HERE = Path(__file__).resolve()

def invoke_registration(token, socket):
    window_id = valid_window_id(os.environ["ALACRITTY_WINDOW_ID"])
    pid = os.getppid()  # Alacritty directly starts this command in its PTY.
    subprocess.run(
        ["/usr/bin/gdbus", "call", "--session", "--dest", SERVICE,
         "--object-path", OBJECT, "--method", SERVICE+".Register",
         token, str(pid), proc_start(pid), str(socket), window_id],
        check=True, timeout=5, stdout=subprocess.DEVNULL)

def child(args):
    token, socket, *command = args
    valid_token(token)
    socket = socket_path(socket)
    try:
        invoke_registration(token, socket)
    except Exception as exc:
        print(f"alacritty-monitor-font: registration failed: {exc}", file=sys.stderr)
    # A broken automation must never prevent the terminal from starting.
    os.environ["AMF_SOCKET"] = str(socket)
    os.environ["AMF_TOKEN"] = token
    os.environ["ALACRITTY_SOCKET"] = str(socket)
    os.execvpe(command[0], command, os.environ)

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "_child":
        child(sys.argv[2:])
        return
    p = argparse.ArgumentParser(description="Open an Alacritty window with monitor-specific font sizing.")
    p.add_argument("--reuse", action="store_true", help="create another window in the current managed Alacritty process")
    p.add_argument("--working-directory", "-d", default=os.getcwd())
    p.add_argument("--title", "-T")
    p.add_argument("--config-file", help="Alacritty config for a new process")
    p.add_argument("--shell", help="shell executable instead of the login account shell")
    p.add_argument("command", nargs=argparse.REMAINDER, help="optional command after --")
    args = p.parse_args()
    command = args.command
    if command[:1] == ["--"]:
        command = command[1:]
    if not command:
        command = [args.shell or os.environ.get("SHELL") or pwd.getpwuid(os.getuid()).pw_shell or "/bin/sh"]
    token = uuid.uuid4().hex
    if args.reuse:
        if args.config_file:
            p.error("--config-file is only valid for new processes")
        if not os.environ.get("AMF_SOCKET"):
            p.error("--reuse must be run inside a managed local terminal")
        sock = socket_path(os.environ["AMF_SOCKET"])
        base = [ALACRITTY, "msg", "--socket", str(sock), "create-window"]
    else:
        sock = runtime() / (token + ".sock")
        base = [ALACRITTY, "--socket", str(sock), "-o", "general.ipc_socket=true"]
        if args.config_file:
            base += ["--config-file", args.config_file]
    base += ["--class", APP_PREFIX+token, "--working-directory", args.working_directory]
    if args.title is not None:
        base += ["--title", args.title]
    base += ["-e", "/usr/bin/python3", str(HERE), "_child", token, str(sock), *command]
    env = os.environ.copy()
    # Alacritty itself sets the actual PTY window ID.
    env.pop("ALACRITTY_WINDOW_ID", None)
    env.pop("ALACRITTY_SOCKET", None)
    os.execve(ALACRITTY, base, env)

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(f"alacritty-monitor-font: {exc}")
