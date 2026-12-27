#!/usr/bin/env python3
"""replays the leak once per fix and shows which ones would have stopped it

usage: ./compare.py            all of them, takes about a minute and a half
       ./compare.py rpki ...   only these
"""
import subprocess
import sys
import time
from pathlib import Path

from fix import FIXES, turn_off, turn_on
from lab import Problem, look, session

HERE = Path(__file__).parent
ROUNDS = 3  # 20 users each
ROW = "{:<11} {:<14} {:<10} {:<8} {:<8} {}"


def script(name):
    result = subprocess.run([HERE / name], capture_output=True, text=True)
    if result.returncode != 0:
        raise Problem(result.stdout + result.stderr)


def wait_until_normal():
    for _ in range(40):
        seen = look()
        if seen["verizon"] == seen["att"] == 20 and seen["accepted"] == 1:
            return
        time.sleep(0.5)
    raise Problem("the lab didn't go back to normal, try deploying it again")


def verdict(verizon_worked, total):
    if verizon_worked == total:
        return "stopped it"
    return "didn't help" if verizon_worked < total / 2 else "helped a bit"


def replay(name):
    if name != "nothing":
        turn_on(name)
    wait_until_normal()
    script("break.sh")
    time.sleep(4)  # enough for the routes to spread and the small link to fill up
    seen = [look() for _ in range(ROUNDS)]
    total = 20 * ROUNDS
    verizon, att = (sum(s[who] for s in seen) for who in ("verizon", "att"))
    state, _ = session()
    print(ROW.format(name, f"{verizon} of {total}", f"{att} of {total}", seen[-1]["accepted"],
                     "up" if state == "Established" else "CLOSED", verdict(verizon, total)), flush=True)


def main():
    names = sys.argv[1:] or ["nothing", *FIXES]
    if set(names) - {"nothing", *FIXES}:
        sys.exit(__doc__)
    script("repair.sh")
    turn_off()
    print(ROW.format("fix", "verizon users", "att users", "routes", "session", "result"))
    for name in names:
        try:
            replay(name)
        finally:
            script("repair.sh")
            turn_off()
    wait_until_normal()


if __name__ == "__main__":
    try:
        main()
    except Problem as problem:
        sys.exit(str(problem))
    except KeyboardInterrupt:
        pass
