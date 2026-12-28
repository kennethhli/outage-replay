#!/usr/bin/env python3
"""tries to repair dist1 from the engineers' computer, over SSH like a real person would

usage: ./engineer.py [SECONDS]   gives up after a minute by default

finding the problem takes 20 seconds of steady connection. if it drops, start over
"""
import sys
import time

from lab import CONFIG, DIST1, FILTER, Problem, reach, run

# the core stays up 8 to 14 seconds between crashes, so this has to be clearly longer
STEADY = 20
KEY = "/root/.ssh/lab"


def give_login():
    """the key is made here every time so there isn't one sitting in the repo"""
    run("ops", "sh", "-c", f"test -f {KEY} || ssh-keygen -q -t ed25519 -N '' -f {KEY}")
    public = run("ops", "cat", f"{KEY}.pub").strip()
    run("dist1", "sh", "-c", 'grep -qxF "$1" /root/.ssh/authorized_keys || echo "$1" >> /root/.ssh/authorized_keys',
        "sh", public)


def put_filter_back(address):
    command = "vtysh " + " ".join(f"-c '{line}'" for line in [*CONFIG, FILTER])
    run("ops", "ssh", "-i", KEY, "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null",
        "-o", "ConnectTimeout=2", "-o", "BatchMode=yes", f"root@{address}", command)


def repair(limit, say=lambda text: None):
    """returns how many seconds it took, or None if it never worked"""
    began = time.monotonic()
    steady = dict.fromkeys(DIST1, 0)
    while time.monotonic() - began < limit:
        started = time.monotonic()
        for address in DIST1:
            if not reach("ops", address, "22"):
                if steady[address]:
                    say(f"lost the connection after {steady[address]}s, starting over")
                steady[address] = 0
                continue
            if not any(steady.values()):
                say(f"connected to dist1 at {address}, looking for the problem")
            steady[address] += 1
            if steady[address] >= STEADY:
                try:
                    put_filter_back(address)
                    return time.monotonic() - began
                except Problem:
                    steady[address] = 0
            break
        time.sleep(max(0, 1 - (time.monotonic() - started)))
    return None


def main():
    limit = float(sys.argv[1]) if len(sys.argv) > 1 else 60
    began = time.monotonic()
    give_login()
    took = repair(limit, lambda text: print(f"{time.monotonic() - began:>4.0f}s  {text}", flush=True))
    print(f"put the filter back after {took:.0f}s" if took else "couldn't stay connected long enough to fix it")


if __name__ == "__main__":
    try:
        main()
    except Problem as problem:
        sys.exit(str(problem))
    except KeyboardInterrupt:
        pass
