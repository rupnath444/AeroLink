"""Copy the firmware to the ESP32 and reset it.

Usage:  python tools/deploy.py COM5 (Windows)
        python3 tools/deploy.py /dev/ttyUSB0 (macOS/Linux)

  src/main.py        -> /main.py        (runs on boot)
  src/<pkg>/*.py     -> /<pkg>/*.py     (future modules: radio, queue, mesh, ...)
  lib/*.py           -> /lib/*.py

Needs MicroPython already flashed (tools/flash.md) and `pip install mpremote`.
"""
import os
import subprocess
import sys

if len(sys.argv) != 2:
    sys.exit(
        "usage: python tools/deploy.py COM5 (Windows) or "
        "python3 tools/deploy.py /dev/ttyUSB0 (macOS/Linux)"
    )

port = sys.argv[1]
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
base = [sys.executable, "-m", "mpremote", "connect", port]


def run(args, check=True):
    return subprocess.run(base + args, check=check)


# (local path, remote path) pairs
files = []
for folder, prefix in (("src", ""), ("lib", "lib/")):
    top = os.path.join(root, folder)
    for dirpath, _dirs, names in os.walk(top):
        for name in names:
            if name.endswith(".py"):
                local = os.path.join(dirpath, name)
                rel = os.path.relpath(local, top).replace(os.sep, "/")
                files.append((local, prefix + rel))

if not any(remote == "main.py" for _l, remote in files):
    sys.exit("src/main.py not found")

made = set()
for _local, remote in files:
    parts = remote.split("/")[:-1]
    for i in range(1, len(parts) + 1):
        d = "/".join(parts[:i])
        if d not in made:
            run(["fs", "mkdir", ":" + d], check=False)   # ok if it already exists
            made.add(d)

for local, remote in files:
    print("copy", remote)
    run(["fs", "cp", local, ":" + remote])

run(["reset"])
print("Deployed. Open the console with:  %s -m mpremote connect %s repl"
      % (sys.executable, port))
