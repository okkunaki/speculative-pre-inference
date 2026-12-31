"""Drive an interactive session with the probe mod. Usage: drive.py abort|done|agent"""

import fcntl
import os
import pty
import re
import select
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = str(Path(__file__).resolve().parents[3])
LOG = os.path.join(tempfile.gettempdir(), "spi-probe-log.txt")
ANSI = re.compile(r"\x1b\[[0-9;?<>]*[a-zA-Z]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[=>()][A-Z0-9]?")

pid, fd = pty.fork()
if pid == 0:
    os.chdir(REPO)
    os.environ["CLAUDE_CODE_PLUGIN_DIRS"] = ""
    os.environ["PROBE_LOG"] = LOG
    os.execvp(
        "claude",
        [
            "claude",
            "--plugin-dir",
            os.path.join(HERE, "probe-mod"),
            "--setting-sources",
            "project,local",
            "--model",
            "haiku",
        ],
    )
fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 160, 0, 0))
screen = bytearray()


def wait(sec):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        r, _, _ = select.select([fd], [], [], 0.05)
        if r:
            try:
                screen.extend(os.read(fd, 65536))
            except OSError:
                return


def typing(text):
    for ch in text:
        os.write(fd, ch.encode())
        wait(0.03)


def children():
    out = subprocess.run(
        ["ps", "-ax", "-o", "pid=,ppid=,command="], check=False, capture_output=True, text=True
    ).stdout
    return [
        l.split()[0]
        for l in out.splitlines()
        if "--no-session-persistence" in l and l.split()[1] == str(pid)
    ]


def tail(n=25):
    text = ANSI.sub("", screen.decode(errors="replace"))
    return "\n".join([l for l in re.split(r"[\r\n]+", text) if l.strip()][-n:])


if os.path.exists(LOG):
    os.remove(LOG)
wait(8)
scenario = sys.argv[1]
if scenario in ("abort", "done"):
    typing("添付の合言葉を 1 語だけ答えて。ツールは使わないで。")
    wait(4 if scenario == "abort" else 25)
    print("children before submit:", children())
    os.write(fd, b"\r")
    wait(1.5)
    print("children 1.5s after submit:", children())
    wait(20)
else:
    typing("/probe agent")
    wait(1)
    os.write(fd, b"\r")
    wait(45)
print(tail())
print("--- log")
print(Path(LOG).read_text() if os.path.exists(LOG) else "(none)")
os.kill(pid, signal.SIGKILL)
wait(1)
