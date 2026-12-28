#!/usr/bin/env python3
"""shows what works for customers and engineers, about every second

usage: ./watch.py [SECONDS], or ctrl+c to stop
"""
import sys
import time

from lab import Problem, look

ROW = "{:>5}  {:<9} {:<9} {:<10} {:<16} {:<8} {}"


def main():
    limit = float(sys.argv[1]) if len(sys.argv) > 1 else float("inf")
    print(ROW.format("time", "internet", "911 call", "engineers", "seen by others", "filter", "core crashes"))
    began = time.monotonic()
    first = None
    while (now := time.monotonic()) - began < limit:
        seen = look()
        first = seen["crashes"] if first is None else first
        marks = ["ok" if seen[name] else "FAIL" for name in ("web", "phone", "engineers")]
        print(ROW.format(f"{now - began:.0f}s", *marks, "yes" if seen["visible"] else "GONE",
                         "on" if seen["filter"] else "DELETED", seen["crashes"] - first), flush=True)
        time.sleep(max(0, 1 - (time.monotonic() - now)))


if __name__ == "__main__":
    try:
        main()
    except Problem as problem:
        sys.exit(str(problem))
    except KeyboardInterrupt:
        pass
