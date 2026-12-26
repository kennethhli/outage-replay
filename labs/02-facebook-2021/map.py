#!/usr/bin/env python3
"""live map of the lab in your browser, with buttons to break and repair it

usage: ./map.py [PORT], then open the link it prints

everything on the map is read from the running routers about once a second
"""
import json
import subprocess
import sys
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from change import TOPOLOGY, all_links

HERE = Path(__file__).parent
PAGE = HERE / "map" / "index.html"
LINKS = all_links(TOPOLOGY.read_text())
NODES = sorted({end[0] for link in LINKS for end in link})

# where each kind of traffic is trying to go, and which containers count as getting there
FLOWS = {
    "dns": ("10.50.53.53", {"dns1", "dns2"}),
    "web": ("10.50.80.10", {"web"}),
}
EDGES = {"192.0.2.2": "edge1", "192.0.2.6": "edge2"}
SITES = {"edge1": "dns1", "edge2": "dns2"}
PREFIXES = ["10.50.0.0/16", "10.50.53.0/24", "10.50.80.0/24"]

# the only things the buttons are allowed to run
ACTIONS = {
    "break": ["./break.sh"],
    "repair": ["./repair.sh"],
    "safeguard-on": ["./safeguard.sh", "on"],
    "safeguard-off": ["./safeguard.sh", "off"],
    "pre-check": [sys.executable, "change.py", "changes/whole-backbone.txt"],
    "one-site": [sys.executable, "change.py", "--accept-risk", "changes/one-site.txt"],
}

LOOK = "ip -j link; " + "; ".join(f"ip -j route show match {ip}" for ip, _ in FLOWS.values())


class LabError(Exception):
    pass


def docker(node, *command):
    try:
        result = subprocess.run(["docker", "exec", f"clab-facebook-{node}", *command],
                                capture_output=True, text=True, timeout=8)
    except FileNotFoundError:
        raise LabError("can't find the docker command") from None
    except subprocess.TimeoutExpired:
        raise LabError(f"{node} is not answering") from None
    if result.returncode != 0:
        raise LabError("the lab is not running")
    return result.stdout


def look_at(node):
    """which ports are up, and where this router would send each kind of traffic"""
    links, *routes = [json.loads(line) for line in docker(node, "sh", "-c", LOOK).splitlines() if line]
    up = {p["ifname"] for p in links if "UP" in p["flags"]}
    return up, dict(zip(FLOWS, routes))


def next_ports(routes):
    """most specific route wins, no ports means the packet gets dropped"""
    if not routes:
        return []
    best = max(routes, key=lambda r: 0 if r["dst"] == "default" else int(r["dst"].partition("/")[2] or 32))
    if best.get("type") == "blackhole":
        return []
    hops = best.get("nexthops", [best])
    return [h["dev"] for h in hops if not {"dead", "linkdown"} & set(h.get("flags", []))]


def trace(tables, ports_up, goal, links=LINKS):
    """follow the routing tables from the user, returns every path the traffic could take"""
    other_end = {}
    for a, b in links:
        if a[1] in ports_up[a[0]] and b[1] in ports_up[b[0]]:
            other_end[a], other_end[b] = b[0], a[0]
    finished = []
    todo = [["user"]]
    while todo:
        path = todo.pop()
        here = path[-1]
        if here in goal:
            finished.append({"nodes": path, "arrives": True})
            continue
        ahead = [other_end.get((here, port)) for port in next_ports(tables[here])]
        ahead = [node for node in ahead if node and node not in path]
        if ahead:
            todo += [path + [node] for node in ahead]
        else:
            finished.append({"nodes": path, "arrives": False})
    return sorted(finished, key=lambda p: p["nodes"])


def read_lab(pool):
    """one full look at the lab, everything is asked at the same time"""
    looks = {node: pool.submit(look_at, node) for node in NODES}
    table = pool.submit(docker, "isp", "vtysh", "-c", "show bgp ipv4 unicast json")
    probe = pool.submit(docker, "user", "python3", "/lab/probe.py")
    safeguard = pool.submit(docker, "dns1", "sh", "-c", "test -e /tmp/safeguard-on && echo on || echo off")

    seen = {node: look.result() for node, look in looks.items()}
    ports_up = {node: up for node, (up, _) in seen.items()}
    bgp = json.loads(table.result()).get("routes", {})
    routes = {prefix: {EDGES[p["peerId"]]: p["path"] for p in bgp.get(prefix, []) if p["peerId"] in EDGES}
              for prefix in PREFIXES}

    sites = {}
    for edge, site in SITES.items():
        path = routes["10.50.53.0/24"].get(edge)
        # the site adds itself to the path a few extra times when it's a last resort
        sites[site] = "withdrawn" if path is None else "last resort" if path.count("65053") > 1 else "announced"

    return {
        "links": [{"ends": [a[0], b[0]], "up": a[1] in ports_up[a[0]] and b[1] in ports_up[b[0]]}
                  for a, b in LINKS],
        "flows": {name: trace({n: tables[name] for n, (_, tables) in seen.items()}, ports_up, goal)
                  for name, (_, goal) in FLOWS.items()},
        "routes": routes,
        "sites": sites,
        "safeguard": safeguard.result().strip() == "on",
        "checks": json.loads(probe.result()),
    }


def what_changed(old, new):
    """compare two looks and describe the difference, for the event log"""
    events = []
    for before, after in zip(old["links"], new["links"]):
        if before["up"] != after["up"]:
            events.append(("good" if after["up"] else "bad",
                           "link {} to {} {}".format(*after["ends"], "is back up" if after["up"] else "went down")))
    words = {"announced": ("good", "is announcing its DNS route normally"),
             "withdrawn": ("bad", "withdrew its DNS route"),
             "last resort": ("warn", "kept its DNS route as a last resort")}
    for site, state in new["sites"].items():
        if old["sites"][site] != state:
            level, text = words[state]
            events.append((level, f"{site} {text}"))
    for name, text in (("dns_server", "the DNS servers"), ("name_lookup", "looking up www.social.test")):
        if old["checks"][name] != new["checks"][name]:
            ok = new["checks"][name]
            verb = "can be reached" if name == "dns_server" else "works"
            broken = "can't be reached" if name == "dns_server" else "fails"
            events.append(("good" if ok else "bad", f"{text} {verb if ok else broken}"))
    if old["checks"]["web_users"] != new["checks"]["web_users"]:
        working, total = new["checks"]["web_users"]
        level = "good" if working == total else "bad" if working == 0 else "warn"
        events.append((level, f"{working} of {total} users can load the website"))
    return events


class Watcher:
    """keeps the latest look at the lab in memory so the page can ask for it anytime"""

    def __init__(self):
        self.lock = threading.Lock()
        self.busy = threading.Lock()
        self.lab = None
        self.problem = "looking for the lab"
        self.history = deque(maxlen=240)
        self.events = deque(maxlen=60)

    def log(self, level, text):
        with self.lock:
            self.events.appendleft({"time": time.time(), "level": level, "text": text})

    def run(self):
        with ThreadPoolExecutor(len(NODES) + 3) as pool:
            while True:
                began = time.time()
                try:
                    lab, problem = read_lab(pool), None
                except (LabError, ValueError, KeyError) as error:
                    lab, problem = None, str(error) if isinstance(error, LabError) else "the lab is still starting"
                changes = what_changed(self.lab, lab) if self.lab and lab else []
                with self.lock:
                    self.lab, self.problem = lab, problem
                    if lab:
                        route = bool(lab["routes"]["10.50.53.0/24"])
                        self.history.append({"time": began, "dns_route": route, **lab["checks"]})
                for level, text in changes:
                    self.log(level, text)
                time.sleep(max(0.1, 1 - (time.time() - began)))

    def state(self):
        with self.lock:
            return {"now": time.time(), "problem": self.problem, "lab": self.lab,
                    "history": list(self.history), "events": list(self.events)}

    def act(self, name):
        """run one of the buttons, returns False if another one is still going"""
        if not self.busy.acquire(blocking=False):
            return False
        try:
            result = subprocess.run(ACTIONS[name], cwd=HERE, capture_output=True, text=True, timeout=30)
            lines = (result.stdout + result.stderr).strip().splitlines()
            # the pre-check says no by exiting with 1, that's still a normal answer
            self.log("action" if result.returncode == 0 else "bad", " · ".join(l.strip() for l in lines))
        except (OSError, subprocess.TimeoutExpired) as error:
            self.log("bad", f"{name} did not finish: {error}")
        finally:
            self.busy.release()
        return True


def make_handler(watcher, port):
    # other websites open in the same browser shouldn't be able to press the buttons
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body, kind="application/json"):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in hosts and (
                origin is None or origin.removeprefix("http://") in hosts)

        def do_GET(self):
            if not self.allowed():
                self.reply(403, b"{}")
            elif self.path == "/":
                self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self.reply(200, json.dumps(watcher.state()).encode())
            else:
                self.reply(404, b"{}")

        def do_POST(self):
            name = self.path.removeprefix("/api/do/")
            # browsers can't send this header from another site without asking first
            if not self.allowed() or self.headers.get("X-Outage-Map") != "1":
                self.reply(403, b"{}")
            elif name not in ACTIONS:
                self.reply(404, b"{}")
            else:
                self.reply(200 if watcher.act(name) else 409, b"{}")

        def log_message(self, *args):
            pass

    return Handler


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    watcher = Watcher()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(watcher, port))
    except OSError:
        sys.exit(f"port {port} is already taken, try another one: ./map.py {port + 1}")
    server.daemon_threads = True
    threading.Thread(target=watcher.run, daemon=True).start()
    print(f"open http://localhost:{port} (ctrl+c to stop)", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
