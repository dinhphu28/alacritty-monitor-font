"""Shared identity, paths and configuration; no GUI dependencies."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

SERVICE = "io.github.alacrittymonitorfont.Helper"
OBJECT = "/io/github/alacrittymonitorfont/Helper"
APP_PREFIX = "io.github.alacrittymonitorfont.w"
TOKEN = re.compile(r"[a-f0-9]{32}")
WINDOW_ID = re.compile(r"[0-9]{1,20}")
def alacritty_binary(settings=None):
    """Use the installer-persisted absolute binary path, not the D-Bus PATH."""
    settings = settings or Path(__file__).with_name("binary.json")
    if settings.exists():
        binary = json.loads(settings.read_text())["alacritty"]
        if not Path(binary).is_absolute():
            raise ValueError("configured Alacritty executable must be absolute")
        return binary
    # Source-tree use (tests/development); installed programs always have binary.json.
    cargo = Path.home()/".cargo/bin/alacritty"
    return shutil.which("alacritty") or (str(cargo) if cargo.is_file() else "/usr/bin/alacritty")

ALACRITTY = alacritty_binary()
DEFAULTS = {"internal_font_size": 11.0, "external_font_size": 9.0,
            "internal_prefixes": ["eDP-"], "outputs": {"eDP-1": 11.0, "DP-3": 9.0}}

def config_path():
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home()/".config")) / "alacritty-monitor-font/config.json"

def runtime():
    parent = Path(os.environ["XDG_RUNTIME_DIR"])
    root = parent / "amf"
    root.mkdir(mode=0o700, exist_ok=True)
    s = root.lstat()
    if not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
        raise ValueError("unsafe runtime directory: " + str(root))
    return root

def valid_token(token):
    if not TOKEN.fullmatch(token):
        raise ValueError("invalid window token")
    return token

def valid_window_id(wid):
    if not WINDOW_ID.fullmatch(wid) or int(wid) >= 2**64:
        raise ValueError("invalid IPC window ID")
    return wid

def socket_path(path):
    p = Path(path)
    if p.parent != runtime() or not re.fullmatch(r"[a-f0-9]{32}\.sock", p.name):
        raise ValueError("not a managed Alacritty socket")
    return p

def proc_start(pid):
    # /proc stat field 22, after final ')' (comm can contain spaces).
    pid = int(pid)
    if pid <= 0:
        raise ValueError("invalid PID")
    return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]

def validate_socket(path, pid, start):
    p = socket_path(path)
    if proc_start(pid) != start:
        raise ValueError("process no longer matches registration")
    s = p.lstat()
    if not stat.S_ISSOCK(s.st_mode) or s.st_uid != os.getuid():
        raise ValueError("invalid socket owner/type")
    # Correlate listening Unix socket's kernel inode with the compositor PID.
    # Filesystem inode of a Unix socket is not the kernel socket inode.
    inodes = set()
    for line in Path("/proc/net/unix").read_text().splitlines()[1:]:
        fields = line.split(maxsplit=7)
        if len(fields) == 8 and fields[7] == str(p) and fields[3] == "00010000":
            inodes.add("socket:[" + fields[6] + "]")
    for fd in Path(f"/proc/{pid}/fd").iterdir():
        try:
            if os.readlink(fd) in inodes:
                return p
        except FileNotFoundError:
            continue
    raise ValueError("socket is not a listening socket of the observed process")

def atomic_json(path, value):
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(value, f)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)

def read_json(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return {}

def size_for(output, path=None):
    config = DEFAULTS | read_json(path or config_path())
    size = config["outputs"].get(output)
    if size is None:
        internal = any(output.startswith(p) for p in config["internal_prefixes"])
        size = config["internal_font_size" if internal else "external_font_size"]
    if isinstance(size, bool) or not isinstance(size, (int, float)) or not math.isfinite(size) or not 4 <= size <= 72:
        raise ValueError("font size must be a finite number between 4 and 72")
    return float(size)
