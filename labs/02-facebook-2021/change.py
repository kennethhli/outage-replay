#!/usr/bin/env python3
"""safer way to make a change, checks it first and refuses if it would take DNS down

usage: ./change.py changes/FILE           check it, then apply it if it's safe
       ./change.py --check changes/FILE   only check it
       ./change.py --accept-risk changes/FILE   apply it even if there's a warning

each line in the file is one step, like: bb1 eth2 down

  every DNS site loses the data center = blocked
  only one of them does = warning, needs --accept-risk
"""
import json
import re
import subprocess
import sys
from pathlib import Path

TOPOLOGY = Path(__file__).with_name("topology.clab.yml")
DATA_CENTER = "dc1"
DNS_SITES = ["dns1", "dns2"]
# the edges don't carry company traffic through the ISP, so it can't count as a backup path
OUTSIDE = {"isp", "user"}


class ChangeError(Exception):
    pass


def load_links(text):
    """get the company's links out of the topology file"""
    pattern = r'endpoints: \["(\w+):(\w+)", "(\w+):(\w+)"\]'
    links = [((a, a_port), (b, b_port)) for a, a_port, b, b_port in re.findall(pattern, text)]
    return [link for link in links if not OUTSIDE & {link[0][0], link[1][0]}]


def load_steps(text, links):
    """read the change file, anything we don't understand gets refused"""
    known = {end for link in links for end in link}
    steps = []
    for number, line in enumerate(text.splitlines(), 1):
        words = line.split("#")[0].split()
        if not words:
            continue
        if len(words) != 3 or words[2] not in ("up", "down"):
            raise ChangeError(f"line {number} should look like: bb1 eth2 down")
        router, port, action = words
        if (router, port) not in known:
            raise ChangeError(f"line {number}: {router} {port} is not a company link this check knows about")
        steps.append((router, port, action))
    if not steps:
        raise ChangeError("the change file is empty")
    return steps


def connected_sites(links, down):
    """which DNS sites can still get to the data center if these ports are down"""
    reached = {DATA_CENTER}
    todo = [DATA_CENTER]
    while todo:
        here = todo.pop()
        for a, b in links:
            if a in down or b in down or here not in (a[0], b[0]):
                continue
            other = b[0] if here == a[0] else a[0]
            if other not in reached:
                reached.add(other)
                todo.append(other)
    return {site for site in DNS_SITES if site in reached}


def check(links, down, steps):
    """play the steps on paper, returns (safe, sites that get cut off)

    looks at the network after every step and not just at the end, since
    taking DNS down for a minute in the middle is still an outage
    """
    down = set(down)
    connected = connected_sites(links, down)
    cut_off = set()
    for router, port, action in steps:
        if action == "down":
            down.add((router, port))
        else:
            down.discard((router, port))
        after = connected_sites(links, down)
        cut_off |= connected - after
        connected = after
        if action == "down" and not after:
            return False, cut_off
    return True, cut_off


def ports_down_now(links):
    """ask the real routers which ports are already shut down"""
    ports = {}
    for link in links:
        for router, port in link:
            ports.setdefault(router, []).append(port)
    down = set()
    for router, names in ports.items():
        result = subprocess.run(
            ["docker", "exec", f"clab-facebook-{router}", "ip", "-j", "link"],
            capture_output=True, text=True)
        if result.returncode != 0:
            raise ChangeError(f"could not check {router}, is the lab running?")
        is_up = {p["ifname"]: "UP" in p["flags"] for p in json.loads(result.stdout)}
        down |= {(router, name) for name in names if not is_up.get(name)}
    return down


def apply(steps):
    for router, port, action in steps:
        command = "shutdown" if action == "down" else "no shutdown"
        result = subprocess.run(
            ["docker", "exec", f"clab-facebook-{router}", "vtysh", "-c", "configure terminal",
             "-c", f"interface {port}", "-c", command], capture_output=True, text=True)
        if result.returncode != 0:
            raise ChangeError(f"{router} {port} {action} failed, stopping here: {result.stderr.strip()}")
        print(f"  {router} {port} {action}")


def main():
    args = sys.argv[1:]
    check_only = "--check" in args
    accept_risk = "--accept-risk" in args
    files = [a for a in args if a not in ("--check", "--accept-risk")]
    if len(files) != 1 or files[0].startswith("-"):
        sys.exit(__doc__)
    try:
        links = load_links(TOPOLOGY.read_text())
        steps = load_steps(Path(files[0]).read_text(), links)
        down = ports_down_now(links)
        for router, port in sorted(down):
            print(f"note: {router} {port} is already down")

        safe, cut_off = check(links, down, steps)
        if not safe:
            print("BLOCKED: every DNS site would lose the data center")
            print("nothing was changed")
            return 1
        if cut_off:
            print(f"WARNING: {' and '.join(sorted(cut_off))} would lose the data center")
            # the edges always announce the /16, so the ISP keeps sending some users to the cut off side
            print("some users could lose the website too")
            if not check_only and not accept_risk:
                print("nothing was changed, add --accept-risk to do it anyway")
                return 1
        else:
            print("SAFE: this doesn't cut off any DNS site")
        if not check_only:
            apply(steps)
            print("change applied")
        return 0
    except (ChangeError, OSError) as error:
        print(f"REFUSED: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
