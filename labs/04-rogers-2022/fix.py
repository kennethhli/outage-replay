#!/usr/bin/env python3
"""turns on one fix at a time, do this before breaking the lab

usage: ./fix.py          list the fixes
       ./fix.py NAME     turn that one on and any other one off
       ./fix.py off      back to how it was in 2022
"""
import sys
import time

from lab import CORES, Problem, run, vtysh

DISTS = ["10.0.0.1", "10.0.0.2"]
MANAGEMENT_PORTS = [("ops", "eth3"), ("ops", "eth4"), ("dist1", "eth4"), ("dist2", "eth4")]


def wait_for(core):
    """the core might be in the middle of a reboot"""
    for _ in range(60):
        if "router identifier" in vtysh(core, "show bgp ipv4 unicast summary", check=False):
            return
        time.sleep(0.5)
    raise Problem(f"{core} isn't running, is the lab up?")


def limit(on):
    """normal is about 2,000"""
    for core in CORES:
        wait_for(core)
        vtysh(core, "configure terminal", "router bgp 812", "address-family ipv4 unicast",
              *(f"{'' if on else 'no '}neighbor {dist} maximum-prefix 5000" for dist in DISTS))
        # so it's still there after a crash
        vtysh(core, "write memory")
        if not on and "Idle (PfxCt)" in vtysh(core, "show bgp ipv4 unicast summary"):
            # a session closed by the limit stays closed until someone resets it
            vtysh(core, "clear bgp ipv4 unicast *")


def management(on):
    for node, port in MANAGEMENT_PORTS:
        run(node, "ip", "link", "set", port, "up" if on else "down")


def undo(on):
    run("dist1", *(["touch"] if on else ["rm", "-f"]), "/tmp/auto-undo")


FIXES = {
    "limit": ("the core routers refuse more than 5,000 routes from anyone", limit),
    "management": ("the engineers get their own network that doesn't use the core", management),
    "undo": ("a change undoes itself after 15 seconds unless someone confirms it", undo),
}


def turn_off():
    management(False)
    undo(False)
    limit(False)


def turn_on(name):
    turn_off()
    FIXES[name][1](True)


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in (*FIXES, "off"):
        print(__doc__)
        for name, (what, _) in FIXES.items():
            print(f"  {name:<11} {what}")
        sys.exit(len(sys.argv) > 1)
    if sys.argv[1] == "off":
        turn_off()
        print("all fixes are off")
    else:
        turn_on(sys.argv[1])
        print(f"on: {FIXES[sys.argv[1]][0]}")


if __name__ == "__main__":
    try:
        main()
    except Problem as problem:
        sys.exit(str(problem))
