#!/usr/bin/env python3
"""turns on one fix at a time

usage: ./fix.py          list the fixes
       ./fix.py NAME     turn that one on and any other one off
       ./fix.py off      back to how it was in 2019
"""
import sys
import time

from lab import ALLEGHENY, Problem, vtysh

BGP = ["router bgp 701", "address-family ipv4 unicast"]
DROP = "route-map FROM-ALLEGHENY deny 5"


def rpki(port):
    cache = f"rpki cache tcp 127.0.0.1 {port} preference 1"
    return (["rpki", "rpki retry_interval 1", cache, "exit", DROP, "match rpki invalid"],
            [f"no {DROP}", "rpki", f"no {cache}", "no rpki retry_interval"])


# name: (what it does, which router, how to turn it on, how to turn it off)
FIXES = {
    "limit": ("Verizon hangs up if Allegheny sends more than 5 routes", "verizon",
              [*BGP, f"neighbor {ALLEGHENY} maximum-prefix 5"], [*BGP, f"no neighbor {ALLEGHENY} maximum-prefix 5"]),
    "filter": ("Verizon only accepts the addresses Allegheny owns", "verizon",
               ["ip prefix-list ALLEGHENY permit 10.39.0.0/24", "route-map FROM-ALLEGHENY permit 10",
                "match ip address prefix-list ALLEGHENY"],
               ["route-map FROM-ALLEGHENY permit 10", "no match ip address prefix-list ALLEGHENY", "exit",
                "no ip prefix-list ALLEGHENY"]),
    "as-path": ("Verizon refuses customer routes that go through another big network", "verizon",
                ["bgp as-path access-list BIG-NETWORKS permit _(3356|7018)_", DROP, "match as-path BIG-NETWORKS"],
                [f"no {DROP}", "no bgp as-path access-list BIG-NETWORKS"]),
    "rpki": ("Verizon drops RPKI invalid routes, using Cloudflare's real /20 limit", "verizon", *rpki(8282)),
    "rpki-loose": ("same, but if Cloudflare had allowed anything down to a /24", "verizon", *rpki(8283)),
    "no-export": ("DQE tags its optimizer routes so Allegheny keeps them to itself", "dqe",
                  ["route-map TO-ALLEGHENY permit 10", "set community no-export additive"],
                  ["route-map TO-ALLEGHENY permit 10", "no set community"]),
}


def turn_off():
    for _, router, _, off in FIXES.values():
        # most of these aren't on, so complaints about nothing to remove are fine
        vtysh(router, "configure terminal", *off, check=False)
    recheck()


def turn_on(name):
    turn_off()
    _, router, on, _ = FIXES[name]
    vtysh(router, "configure terminal", *on)
    if name.startswith("rpki"):
        wait_for_rpki()
    recheck()


def wait_for_rpki():
    for _ in range(40):
        # comes back empty for a moment while the router is still connecting
        if "Number of IPv4 Prefixes: 10" in vtysh("verizon", "show rpki prefix-table", check=False):
            return
        time.sleep(0.25)
    raise Problem("verizon never got the RPKI rules")


def recheck():
    """routers don't look at routes they already have again until you ask"""
    time.sleep(1.5)  # route-map changes wait a second before they count
    vtysh("dqe", "clear bgp ipv4 unicast * soft out")
    # a session closed by the limit stays closed until someone resets it
    if "Idle (PfxCt)" in vtysh("verizon", "show bgp ipv4 unicast summary"):
        vtysh("verizon", f"clear bgp ipv4 unicast {ALLEGHENY}")
    else:
        vtysh("verizon", f"clear bgp ipv4 unicast {ALLEGHENY} soft in")


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in (*FIXES, "off"):
        print(__doc__)
        for name, (what, *_) in FIXES.items():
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
