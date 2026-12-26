#!/usr/bin/env python3
"""shows what the ISP and a user can see, updated every second

usage: ./watch.py [SECONDS], or ctrl+c to stop
"""
import json
import subprocess
import sys
import time

ISP = "clab-facebook-isp"
USER = "clab-facebook-user"
ROW = "{:>5}  {:<12} {:<11} {:<12} {:<10} {}"


def start(container, *command):
    return subprocess.Popen(["docker", "exec", container, *command], stdout=subprocess.PIPE, text=True)


def read(process):
    output = process.communicate()[0]
    if process.returncode != 0:
        sys.exit("Could not reach the lab. Is it running?")
    return json.loads(output)


def mark(ok):
    return "ok" if ok else "FAIL"


def main():
    limit = float(sys.argv[1]) if len(sys.argv) > 1 else float("inf")
    print(ROW.format("time", "dns route", "dns server", "name lookup", "web users", "as path"))
    began = time.monotonic()
    while (now := time.monotonic()) - began < limit:
        route = start(ISP, "vtysh", "-c", "show bgp ipv4 unicast 10.50.53.0/24 json")
        probe = start(USER, "python3", "/lab/probe.py")
        paths = read(route).get("paths", [])
        seen = read(probe)
        best = [p["aspath"]["string"] for p in paths if p.get("bestpath", {}).get("overall")]
        print(ROW.format(
            f"{now - began:.0f}s", f"{len(paths)} site(s)" if paths else "GONE",
            mark(seen["dns_server"]), mark(seen["name_lookup"]), "{}/{}".format(*seen["web_users"]),
            best[0] if best else "-"), flush=True)
        time.sleep(max(0, 1 - (time.monotonic() - now)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
