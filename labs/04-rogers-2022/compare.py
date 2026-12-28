#!/usr/bin/env python3
"""replays the outage once per fix, with an engineer trying to repair it each time

usage: ./compare.py            all of them, takes about 4 minutes
       ./compare.py limit ...  only these
"""
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from engineer import give_login, repair
from fix import FIXES, turn_off, turn_on
from lab import Problem, look

HERE = Path(__file__).parent
LONGEST = 60  # seconds to wait before calling it
CALM = 8  # good seconds in a row before it counts as over
ROW = "{:<11} {:<14} {:<14} {:<13} {}"


def script(name):
    result = subprocess.run([HERE / name], capture_output=True, text=True)
    if result.returncode != 0:
        raise Problem(result.stdout + result.stderr)


def healthy(seen):
    return seen["web"] and seen["phone"] and seen["engineers"] and seen["visible"]


def wait_until_normal():
    good = 0
    for _ in range(90):
        seen = look()
        good = good + 1 if healthy(seen) and seen["cores"] else 0
        if good == 3:
            return
        time.sleep(0.5)
    raise Problem("the lab didn't go back to normal, try deploying it again")


def add_up(rows, finished):
    """turn (time, what worked) rows into seconds each thing was down"""
    ends = [when for when, _ in rows[1:]] + [finished]
    down = {"web": 0, "phone": 0}
    for (when, seen), end in zip(rows, ends):
        for name in down:
            down[name] += 0 if seen[name] else end - when
    return down


def replay(name, pool):
    if name != "nothing":
        turn_on(name)
    wait_until_normal()
    before = look()["crashes"]
    script("break.sh")
    began = time.monotonic()
    # with the limit on nothing goes down, so nobody has to rush in
    engineer = None if name == "limit" else pool.submit(repair, LONGEST)
    rows, calm = [], 0
    while (now := time.monotonic()) - began < LONGEST:
        seen = look()
        rows.append((now - began, seen))
        # with the limit on it can stay calm even though the filter is still gone
        calm = calm + 1 if healthy(seen) and (seen["filter"] or name == "limit") else 0
        if calm == CALM and now - began > 20:
            break
        time.sleep(max(0, 1 - (time.monotonic() - now)))
    down = add_up(rows, time.monotonic() - began)
    over = calm >= CALM
    if engineer:
        engineer.result()
    crashed = rows[-1][1]["crashes"] - before
    print(ROW.format(name, f"{down['web']:.0f}s", f"{down['phone']:.0f}s", crashed,
                     "never went down" if not any(down.values()) else "recovered" if over else "still down after 60s"),
          flush=True)


def main():
    names = sys.argv[1:] or ["nothing", *FIXES]
    if set(names) - {"nothing", *FIXES}:
        sys.exit(__doc__)
    script("repair.sh")
    wait_until_normal()
    turn_off()
    give_login()
    print(ROW.format("fix", "internet down", "911 down", "core crashes", "result"))
    with ThreadPoolExecutor(1) as pool:
        for name in names:
            try:
                replay(name, pool)
            finally:
                script("repair.sh")
                # the core has to be up before its settings can be changed back
                wait_until_normal()
                turn_off()
    wait_until_normal()


if __name__ == "__main__":
    try:
        main()
    except Problem as problem:
        sys.exit(str(problem))
    except KeyboardInterrupt:
        pass
