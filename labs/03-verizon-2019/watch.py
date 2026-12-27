#!/usr/bin/env python3
"""shows which way Verizon sends Cloudflare's traffic and who can load the site, every second

usage: ./watch.py [SECONDS], or ctrl+c to stop
"""
import sys
import time

from lab import Problem, look

ROW = "{:>5}  {:<13} {:<10} {:<14} {:<12} {}"


def main():
    limit = float(sys.argv[1]) if len(sys.argv) > 1 else float("inf")
    print(ROW.format("time", "verizon users", "att users", "from allegheny", "session", "verizon's path to cloudflare"))
    began = time.monotonic()
    while (now := time.monotonic()) - began < limit:
        seen = look()
        print(ROW.format(f"{now - began:.0f}s", f"{seen['verizon']}/20", f"{seen['att']}/20",
                         f"{seen['accepted']} route" + "s" * (seen["accepted"] != 1),
                         "up" if seen["session"] == "Established" else "CLOSED", seen["path"]), flush=True)
        time.sleep(max(0, 1 - (time.monotonic() - now)))


if __name__ == "__main__":
    try:
        main()
    except Problem as problem:
        sys.exit(str(problem))
    except KeyboardInterrupt:
        pass
