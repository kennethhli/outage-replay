"""makes running out of memory act like it would on a real router

the memory limit is real, and so is the crash: the routes don't fit and Linux
kills the biggest program. but Linux would keep forwarding packets after that,
and a crashed router doesn't, so this takes the ports down while it "reboots"
"""
import os
import signal
import subprocess
import time
from pathlib import Path

EVENTS = Path("/sys/fs/cgroup/memory.events")
PROGRAMS = ["bgpd", "ospfd", "zebra", "staticd", "mgmtd"]
PORTS = [f"eth{n}" for n in range(1, 6)]
REBOOT = 8  # seconds, a real one takes minutes


def kills():
    return int(dict(line.split() for line in EVENTS.read_text().splitlines())["oom_kill"])


def signal_all(name, what):
    for pid in subprocess.run(["pidof", name], capture_output=True, text=True).stdout.split():
        os.kill(int(pid), what)


def ports(state):
    for port in PORTS:
        subprocess.run(["ip", "link", "set", port, state])


# this script plays the hardware, so it can't be what gets killed when memory runs out
Path("/proc/self/oom_score_adj").write_text("-1000")
# without this it would quietly use the disk as extra memory
Path("/sys/fs/cgroup/memory.swap.max").write_text("0")
seen = kills()
while True:
    time.sleep(0.2)
    if kills() == seen:
        continue
    print(time.strftime("%H:%M:%S"), "out of memory, rebooting", flush=True)
    ports("down")
    # nothing should start again until the ports are back, a router that's off does nothing
    signal_all("watchfrr", signal.SIGSTOP)
    for program in PROGRAMS:
        signal_all(program, signal.SIGKILL)
    time.sleep(REBOOT)
    seen = kills()
    ports("up")
    # this notices the programs are gone and starts them in a second or two
    signal_all("watchfrr", signal.SIGCONT)
    print(time.strftime("%H:%M:%S"), "back up", flush=True)
