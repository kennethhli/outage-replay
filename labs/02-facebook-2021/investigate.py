#!/usr/bin/env python3
"""gives a local AI the logs and asks it what broke

usage: ./investigate.py              look at the lab and explain what happened
       ./investigate.py --evidence   just print what the AI would get to see
       ./investigate.py --hide-commands   leave out what people typed on the routers

needs Ollama running, start it with: ollama serve

the AI never touches the network. this script runs a fixed list of read-only
commands, hands over the results, and checks the answer that comes back
"""
import json
import re
import subprocess
import sys
import textwrap
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from change import TOPOLOGY, all_links

MODEL = "qwen3.5:9b"
OLLAMA = "http://127.0.0.1:11434/api/chat"
MINUTES = 5  # how far back to read the logs
SETTLE = 10  # seconds after starting up before the logs mean anything

LINKS = all_links(TOPOLOGY.read_text())
OTHER_END = {end: link[1 - i] for link in LINKS for i, end in enumerate(link)}
LOGGED = ["isp", "edge1", "edge2", "bb1", "bb2", "dc1", "dns1", "dns2"]
OSPF = ["edge1", "edge2", "bb1", "bb2", "dc1"]
EDGES = {"edge1": ("192.0.2.2", "dns1"), "edge2": ("192.0.2.6", "dns2")}
NAMES = {"10.50.0.0/16": "whole company", "10.50.53.0/24": "DNS", "10.50.80.0/24": "website"}

# asks a DNS site for the website's address from inside that same site
LOCAL_DNS = r"""
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(1)
q = b"\0\1\1\0\0\1\0\0\0\0\0\0\3www\6social\4test\0\0\1\0\1"
try:
    s.sendto(q, ("10.50.53.53", 53))
    print("yes" if socket.inet_aton("10.50.80.10") in s.recv(1500) else "no")
except OSError:
    print("no")
"""

# everything this script is able to run on the lab, none of it changes anything
READ_ONLY = {
    "ports": ["ip", "-j", "link"],
    "log": ["cat", "/tmp/frr.log"],
    "health": ["cat", "/tmp/health.log"],
    "clock": ["date", "+%Y/%m/%d %H:%M:%S"],
    "ospf": ["vtysh", "-c", "show ip ospf neighbor json"],
    "bgp": ["vtysh", "-c", "show bgp ipv4 unicast json"],
    "sessions": ["vtysh", "-c", "show bgp ipv4 unicast summary json"],
    "users": ["python3", "/lab/probe.py"],
    "local dns": ["python3", "-c", LOCAL_DNS],
    "local web": ["sh", "-c", "wget -q -T 1 -O /dev/null http://10.50.80.10/ && echo yes || echo no"],
}

CAUSES = {
    "ports_shut_down": "someone shut down ports on one or more routers",
    "cable_failure": "a link failed without anyone shutting it down",
    "routing_config_change": "someone changed a filter or routing setting, so a route is no longer passed on",
    "dns_server_failure": "the DNS server programs stopped answering, even locally",
    "web_server_failure": "the web server program stopped answering, even locally",
    "nothing_wrong": "everything works",
}

ANSWER = {
    "type": "object",
    "properties": {
        # it writes these in order, and it misread the evidence a lot when it explained first
        "abnormal": {"type": "array", "items": {"type": "string"}, "maxItems": 12},
        "explanation": {"type": "string"},
        "cause": {"type": "string", "enum": list(CAUSES)},
        "where": {"type": "array", "items": {"type": "string", "enum": sorted({e[0] for e in OTHER_END})}},
        "dns_routes": {
            "type": "object",
            "properties": {site: {"type": "string", "enum": ["announced", "withdrawn"]} for site in ("dns1", "dns2")},
            "required": ["dns1", "dns2"],
        },
        "evidence": {"type": "array", "items": {"type": "integer"}, "maxItems": 6},
        "fix": {"type": "string"},
    },
    "required": ["abnormal", "explanation", "cause", "where", "dns_routes", "evidence", "fix"],
}

INSTRUCTIONS = """You are a network engineer working out what is wrong with a small network.
Use only the numbered evidence. Do not assume it matches an outage you have heard of.

How the network is built:
{cables}
- isp is another company's router. Users reach the company through it, using BGP.
- edge1 and edge2 connect the company to the isp. bb1 and bb2 are the backbone.
- dc1 is the router in the data center. web is the web server, a separate machine plugged into dc1.
- edge, bb and dc1 routers use OSPF with each other.
- dns1 and dns2 announce the same DNS address with BGP. Each one tests the website every second. If the test keeps
  failing, the site withdraws its own DNS route on purpose, and announces it again when the website is back.
- The edges always announce 10.50.0.0/16, even when nothing behind them works.

Work backwards from what users see to the first thing that went wrong. Something that only reacted to an earlier
problem is not the cause. Timestamps show what came first.

Answer with:
- abnormal: go through the "now" lines first and copy each one that shows something not working
- explanation: 2 to 4 short sentences, from the first thing that broke to what users saw
- cause: one of these
{causes}
- where: only the devices where the original problem is, not the ones that reacted. Empty if nothing is wrong.
- dns_routes: for each DNS site, whether it is announcing its own DNS route right now
- evidence: the numbers of the 2 to 6 evidence lines that prove it best
- fix: one sentence"""


LOG_LINE = re.compile(r"(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d(?:\.\d+)?) (\w+): (?:\[[\w-]+\])?(?:\[EC \d+\])? ?(.*)")
OPENS_SECTION = re.compile(r"(interface|router|address-family|route-map) ")


class Problem(Exception):
    pass


class BadAnswer(Problem):
    """the AI is there but didn't give a usable answer"""


def look(node, what):
    try:
        result = subprocess.run(["docker", "exec", f"clab-facebook-{node}", *READ_ONLY[what]],
                                capture_output=True, text=True, timeout=10)
    except FileNotFoundError:
        raise Problem("can't find the docker command") from None
    except subprocess.TimeoutExpired:
        raise Problem(f"{node} is not answering") from None
    if result.returncode != 0:
        raise Problem(f"could not read {what} from {node}, is the lab running?")
    return result.stdout


def seconds(stamp):
    return time.mktime(time.strptime(stamp[:19], "%Y/%m/%d %H:%M:%S")) + float("0" + stamp[19:])


def read_log(router, text, since, show_commands=True):
    """turn a router log into (time, line) pairs without the noise"""
    events = []
    typing = {}  # where each session is, like [interface eth1]
    last = {}
    for line in text.splitlines():
        match = LOG_LINE.match(line)
        if not match:
            continue
        when, program, message = seconds(match[1]), match[2], match[3]
        # docker's kernel doesn't support something zebra asks for, it complains about it nonstop
        if when < since or "netlink" in message or "Extended Error" in message:
            continue
        typed = re.match(r"vty\[(\d+)\]@(?:\(([\w-]+)\))?[#>] ?(.*)", message)
        if typed:
            command = typed[3].strip()
            if not show_commands or not typed[2] or command in ("exit", "end", ""):
                continue
            # config-router-af is one level deeper than config-router, and so on
            session = typing.setdefault((program, typed[1]), [])
            session[typed[2].count("-"):] = [command]
            if OPENS_SECTION.match(command):
                continue
            command = " > ".join(session)
            # every program on the router logs the same command, once is enough
            if when - last.get(command, 0) < 0.05:
                continue
            last[command] = when
            message = f"command typed: {command}"
        events.append((when, f"{router}: {message}"))
    return events


def started(text):
    """when the router last finished loading its config"""
    times = [seconds(m[1]) for m in map(LOG_LINE.match, text.splitlines()) if m and "Configuration Read in" in m[3]]
    return max(times, default=0)


def read_health(site, text, today, since):
    events = []
    for line in text.splitlines():
        clock, _, message = line.partition(" ")
        when = seconds(f"{today} {clock}")
        if when >= since:
            events.append((when, f"{site} health check: {message}"))
    return events


def describe_ports(ports):
    """only mention ports that aren't working"""
    lines = []
    for (node, port), (far, _) in sorted(OTHER_END.items()):
        flags = ports[node].get(port, [])
        if "UP" not in flags:
            lines.append(f"{node} {port} (to {far}) is shut down on {node}")
        elif "LOWER_UP" not in flags:
            lines.append(f"{node} {port} (to {far}) is turned on but has no signal from {far}")
    working = len(OTHER_END) - len(lines)
    return lines + [f"{working} of {len(OTHER_END)} ports are up and have a signal"]


def collect(show_commands=True, since=None):
    """read everything at once, returns the evidence as a list of lines"""
    wanted = [(n, "ports") for n in sorted({e[0] for e in OTHER_END})]
    wanted += [(n, "log") for n in LOGGED] + [(n, "ospf") for n in OSPF]
    wanted += [(n, "bgp") for n in ("isp", *EDGES, "dns1", "dns2")]
    wanted += [("isp", "sessions"), ("isp", "clock"), ("user", "users"), ("web", "local web")]
    wanted += [(n, what) for n in ("dns1", "dns2") for what in ("health", "local dns")]
    with ThreadPoolExecutor(12) as pool:
        seen = dict(zip(wanted, pool.map(lambda w: look(*w), wanted)))

    now = seen["isp", "clock"].strip()
    if since is None:
        since = seconds(now) - MINUTES * 60
    since = max(since, *(started(seen[router, "log"]) + SETTLE for router in LOGGED))

    users = json.loads(seen["user", "users"])
    state = [
        "users loading the website by its address: {} of {} worked".format(*users["web_users"]),
        f"user asking the company's DNS servers: {'works' if users['dns_server'] else 'no answer'}",
        f"user looking up the name through their own resolver (keeps answers for 10 seconds): "
        f"{'works' if users['name_lookup'] else 'fails'}",
        f"website tested from the web server itself: {'works' if seen['web', 'local web'].strip() == 'yes' else 'no answer'}",
    ]
    for site in ("dns1", "dns2"):
        state.append(f"DNS tested from {site} itself: {'works' if seen[site, 'local dns'].strip() == 'yes' else 'no answer'}")
    state += describe_ports({n: {p["ifname"]: p["flags"] for p in json.loads(seen[n, "ports"])}
                             for n, what in wanted if what == "ports"})
    for router in OSPF:
        found = json.loads(seen[router, "ospf"]).get("neighbors", {})
        full = sum(n.get("nbrState", "").startswith("Full") for group in found.values() for n in group)
        expected = sum(1 for (node, _), (far, _) in OTHER_END.items() if node == router and far in OSPF)
        state.append(f"{router} has {full} of {expected} OSPF neighbors")

    peers = json.loads(seen["isp", "sessions"]).get("peers", {})
    heard = json.loads(seen["isp", "bgp"]).get("routes", {})
    for edge, (address, site) in EDGES.items():
        state.append(f"BGP session between isp and {edge}: {peers.get(address, {}).get('state', 'missing')}")
        dns_route = json.loads(seen[edge, "bgp"]).get("routes", {}).get("10.50.53.0/24")
        state.append(f"{edge} {'has' if dns_route else 'does not have'} the DNS route 10.50.53.0/24 from {site}")
    for site in ("dns1", "dns2"):
        own_route = json.loads(seen[site, "bgp"]).get("routes", {}).get("10.50.53.0/24")
        state.append(f"{site} {'is' if own_route else 'is not'} announcing its DNS route")
    for prefix, name in NAMES.items():
        paths = {p["peerId"]: p["path"] for p in heard.get(prefix, [])}
        parts = [f"from {edge} with AS path {paths[ip]}" if ip in paths else f"not from {edge}"
                 for edge, (ip, _) in EDGES.items()]
        state.append(f"isp hears the {name} route {prefix}: {', '.join(parts)}")

    events = []
    for router in LOGGED:
        events += read_log(router, seen[router, "log"], since, show_commands)
    for site in ("dns1", "dns2"):
        events += read_health(site, seen[site, "health"], now.split()[0], since)
    history = [time.strftime("%H:%M:%S", time.localtime(when)) + f".{int(when % 1 * 1000):03d} {text}"
               for when, text in sorted(events)]
    return [f"now: {line}" for line in state] + [f"log: {line}" for line in history]


def number(evidence):
    return "\n".join(f"{i}. {line}" for i, line in enumerate(evidence, 1))


def answer_format(evidence):
    """abnormal lines have to be exact copies, it started arguing with itself in there once and never stopped"""
    lines = [line for line in evidence if line.startswith("now: ")]
    abnormal = {**ANSWER["properties"]["abnormal"], "items": {"type": "string", "enum": lines}}
    return {**ANSWER, "properties": {**ANSWER["properties"], "abnormal": abnormal}}


def ask(evidence):
    cables = "\n".join(f"- {a[0]} {a[1]} is connected to {b[0]} {b[1]}" for a, b in LINKS)
    causes = "\n".join(f"  {name}: {meaning}" for name, meaning in CAUSES.items())
    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": INSTRUCTIONS.format(cables=cables, causes=causes)},
            {"role": "user", "content": "Evidence:\n" + number(evidence)},
        ],
        "format": answer_format(evidence),
        "think": False,
        "stream": False,
        "options": {"temperature": 0, "seed": 1, "num_ctx": 16384, "num_predict": 2000},
    }
    request = urllib.request.Request(OLLAMA, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=300) as reply:
            return json.loads(json.load(reply)["message"]["content"])
    except urllib.error.HTTPError as error:
        raise Problem(f"Ollama said no: {error.read().decode()[:200]}") from None
    except TimeoutError:
        raise BadAnswer("the AI took more than 5 minutes, giving up") from None
    except OSError:
        raise Problem("can't reach Ollama, start it with: ollama serve") from None
    except ValueError:
        raise BadAnswer("the AI's answer was cut off or not valid JSON") from None


def bad_citations(answer, evidence):
    """the AI can only point at evidence that exists"""
    return [n for n in answer["evidence"] if not 1 <= n <= len(evidence)]


def main():
    args = sys.argv[1:]
    if set(args) - {"--evidence", "--hide-commands"}:
        sys.exit(__doc__)
    try:
        evidence = collect(show_commands="--hide-commands" not in args)
        if "--evidence" in args:
            print(number(evidence))
            return
        print(f"asking {MODEL} about {len(evidence)} lines of evidence...\n", flush=True)
        began = time.monotonic()
        answer = ask(evidence)
    except Problem as problem:
        sys.exit(str(problem))

    print(textwrap.fill(answer["explanation"], 90) + "\n")
    print(f"cause:      {CAUSES[answer['cause']]}")
    print(f"where:      {', '.join(answer['where']) or '-'}")
    print("DNS routes: " + ", ".join(f"{site} {state}" for site, state in answer["dns_routes"].items()))
    print("fix:        " + textwrap.fill(answer["fix"], 78, subsequent_indent=" " * 12))
    print("\nevidence it used:")
    for n in answer["evidence"]:
        if 1 <= n <= len(evidence):
            print(f"  {n:>3}. {evidence[n - 1]}")
    missing = bad_citations(answer, evidence)
    if missing:
        print(f"\ncareful, it also pointed at evidence that doesn't exist: {missing}")
    print(f"\ntook {time.monotonic() - began:.0f}s. this is a suggestion, check it before changing anything")


if __name__ == "__main__":
    main()
