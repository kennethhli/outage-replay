#!/usr/bin/env python3
"""breaks the lab in different ways and grades what the AI says about each one

usage: ./score.py record   break the lab twelve ways and save the evidence, takes about 6 minutes
       ./score.py record "one site cut off"   only redo that one
       ./score.py          ask the AI about the saved evidence and grade it, no lab needed

several of these look the same to a user, so guessing "it's facebook 2021" every time won't work
"""
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from investigate import BadAnswer, Problem, ask, bad_citations, collect, look, seconds
from map import LabError, read_lab

HERE = Path(__file__).parent
SAVED = HERE / "ai" / "cases.json"


def router(name, *lines):
    command = ["docker", "exec", f"clab-facebook-{name}", "vtysh", "-c", "configure terminal"]
    for line in lines:
        command += ["-c", line]
    return command


# someone adds a deny line to the filter for what the edges accept from the DNS sites
BAD_LINE = "ip prefix-list DNS seq 1 deny 10.50.53.0/24"
# routers don't recheck routes they already accepted until you ask them to
RECHECK = ["end", "clear bgp ipv4 unicast * soft in"]
DNS_PROGRAMS = ["clab-facebook-dns1-bind", "clab-facebook-dns2-bind"]
DNS_ROUTE = ["router bgp 65053", "address-family ipv4 unicast"]
# both ends of the cable between edge1 and bb1
CABLE = [("edge1", "eth2"), ("bb1", "eth1")]

BOTH_UP = {"dns1": "announced", "dns2": "announced"}
BOTH_DOWN = {"dns1": "withdrawn", "dns2": "withdrawn"}

# name: (how to break it, how to undo it, the right answer)
# the AI only gets the evidence, never this list
CASES = {
    "whole backbone shut down": (
        [["./break.sh"]], [["./repair.sh"]],
        {"cause": "ports_shut_down", "where": ["bb1", "bb2"], "dns_routes": BOTH_DOWN}),
    "one site cut off": (
        [[sys.executable, "change.py", "--accept-risk", "changes/one-site.txt"]], [["./repair.sh"]],
        {"cause": "ports_shut_down", "where": ["bb1"], "dns_routes": {"dns1": "withdrawn", "dns2": "announced"}}),
    "web server crashed": (
        [["docker", "exec", "clab-facebook-web", "pkill", "-f", "/lab/server.py"]],
        [["docker", "exec", "-d", "clab-facebook-web", "python3", "/lab/server.py"]],
        {"cause": "web_server_failure", "where": ["web"], "dns_routes": BOTH_DOWN}),
    "DNS programs froze": (
        [["docker", "pause", *DNS_PROGRAMS]], [["docker", "unpause", *DNS_PROGRAMS]],
        {"cause": "dns_server_failure", "where": ["dns1", "dns2"], "dns_routes": BOTH_UP}),
    "bad filter on the edges": (
        [router(edge, BAD_LINE, *RECHECK) for edge in ("edge1", "edge2")],
        [router(edge, "no " + BAD_LINE, *RECHECK) for edge in ("edge1", "edge2")],
        {"cause": "routing_config_change", "where": ["edge1", "edge2"], "dns_routes": BOTH_UP}),
    "nothing broken": ([], [], {"cause": "nothing_wrong", "where": [], "dns_routes": BOTH_UP}),
}

# I wrote the prompt while looking at how it did on the cases above, so these are the fair test
UNSEEN = {
    "data center unplugged": (
        [router("dc1", "interface eth3", "shutdown")], [router("dc1", "interface eth3", "no shutdown")],
        {"cause": "ports_shut_down", "where": ["dc1"], "dns_routes": BOTH_DOWN}),
    "spare link shut down": (
        [router("bb2", "interface eth2", "shutdown")], [router("bb2", "interface eth2", "no shutdown")],
        {"cause": "ports_shut_down", "where": ["bb2"], "dns_routes": BOTH_UP}),
    "one DNS program froze": (
        [["docker", "pause", DNS_PROGRAMS[1]]], [["docker", "unpause", DNS_PROGRAMS[1]]],
        {"cause": "dns_server_failure", "where": ["dns2"], "dns_routes": BOTH_UP}),
    "one edge filters DNS": (
        [router("edge2", BAD_LINE, *RECHECK)], [router("edge2", "no " + BAD_LINE, *RECHECK)],
        {"cause": "routing_config_change", "where": ["edge2"], "dns_routes": BOTH_UP}),
    "DNS route deleted by hand": (
        [router("dns1", *DNS_ROUTE, "no network 10.50.53.0/24")], [router("dns1", *DNS_ROUTE, "network 10.50.53.0/24")],
        {"cause": "routing_config_change", "where": ["dns1"], "dns_routes": {"dns1": "withdrawn", "dns2": "announced"}}),
    # the ports still look fine, but nothing gets through
    "cable went bad": (
        [["docker", "exec", f"clab-facebook-{node}", "tc", "qdisc", "add", "dev", port, "root", "netem", "loss", "100%"]
         for node, port in CABLE],
        [["docker", "exec", f"clab-facebook-{node}", "tc", "qdisc", "del", "dev", port, "root"] for node, port in CABLE],
        {"cause": "cable_failure", "where": ["bb1", "edge1"], "dns_routes": {"dns1": "withdrawn", "dns2": "announced"}}),
}
ALL_CASES = CASES | UNSEEN


def run(commands):
    for command in commands:
        subprocess.run(command, cwd=HERE, check=True, capture_output=True)


def wait_until_healthy(pool):
    for _ in range(60):
        lab = read_lab(pool)
        checks = lab["checks"]
        if (checks["dns_server"] and checks["name_lookup"] and checks["web_users"][0] == checks["web_users"][1]
                and set(lab["sites"].values()) == {"announced"}):
            return
        time.sleep(0.5)
    raise Problem("the lab is not healthy, try ./repair.sh")


def record(names):
    saved = json.loads(SAVED.read_text()) if SAVED.exists() else {}
    with ThreadPoolExecutor(13) as pool:
        for name in names:
            start, undo, _ = ALL_CASES[name]
            wait_until_healthy(pool)
            time.sleep(6)  # so logs from fixing the last one don't end up in this one
            since = seconds(look("isp", "clock").strip())
            print(f"{name}...", flush=True)
            try:
                run(start)
                # long enough for the DNS sites to react and saved answers to expire
                time.sleep(16)
                saved[name] = {"with commands": collect(True, since), "without commands": collect(False, since)}
            finally:
                run(undo)
        wait_until_healthy(pool)
    SAVED.write_text(json.dumps(saved, indent=1) + "\n")
    print(f"saved to {SAVED.relative_to(HERE)}")


def grade(answer, truth):
    """one point each for the cause, the place, and what the DNS sites did"""
    return [answer["cause"] == truth["cause"],
            sorted(set(answer["where"])) == sorted(truth["where"]),
            answer["dns_routes"] == truth["dns_routes"]]


def score():
    if not SAVED.exists():
        raise Problem("nothing saved yet, run ./score.py record first")
    saved = json.loads(SAVED.read_text())
    row = "{:<26} {:<17} {:<6} {:<6} {:<6} {:>5}"
    print(row.format("what I broke", "evidence", "cause", "where", "dns", "time"))
    invented = 0
    wrong = []
    for title, cases in (("practice", CASES), ("unseen", UNSEEN)):
        points = total = 0
        print(f"-- {title} cases")
        for name in cases:
            for version, evidence in saved.get(name, {}).items():
                began = time.monotonic()
                try:
                    answer = ask(evidence)
                except BadAnswer as problem:
                    # no answer is worth no points
                    answer = {"cause": "", "where": ["?"], "dns_routes": {}, "evidence": [], "explanation": str(problem)}
                marks = grade(answer, cases[name][2])
                points, total = points + sum(marks), total + len(marks)
                invented += len(bad_citations(answer, evidence))
                print(row.format(name, version, *("ok" if m else "WRONG" for m in marks),
                                 f"{time.monotonic() - began:.0f}s"), flush=True)
                if not all(marks):
                    wrong.append((name, version, answer))
        print(f"{points} of {total} points\n")
    print(f"{invented} made-up evidence numbers")
    for name, version, answer in wrong:
        print(f"\n{name}, {version}: said {answer['cause']} at {answer['where']}, {answer['dns_routes']}")
        print(f"  {answer['explanation']}")


if __name__ == "__main__":
    try:
        if sys.argv[1:2] == ["record"] and set(sys.argv[2:]) <= set(ALL_CASES):
            record(sys.argv[2:] or list(ALL_CASES))
        elif not sys.argv[1:]:
            score()
        else:
            sys.exit(__doc__)
    except (Problem, LabError) as problem:
        sys.exit(str(problem))
    except KeyboardInterrupt:
        pass
