"""shared bits for talking to the lab"""
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

WEBSITE = "10.20.0.10"
ALLEGHENY = "192.0.2.22"  # allegheny's address on its link to verizon


class Problem(Exception):
    pass


def run(node, *command, check=True):
    result = subprocess.run(["docker", "exec", f"clab-verizon-{node}", *command], capture_output=True, text=True)
    if check and result.returncode != 0:
        details = (result.stdout + result.stderr).strip()
        raise Problem(f"{node} didn't like that, is the lab running?\n{details}")
    return result.stdout


def vtysh(node, *commands, check=True):
    return run(node, "vtysh", *(part for command in commands for part in ("-c", command)), check=check)


def show(node, command):
    return json.loads(vtysh(node, f"show {command} json"))


def path_to_website(node):
    """the AS path this network is using right now, and the block it matched"""
    route = show(node, f"bgp ipv4 unicast {WEBSITE}")
    for path in route.get("paths", []):
        if path.get("bestpath", {}).get("overall"):
            return path["aspath"]["string"], route["prefix"]
    return "-", "-"


def session():
    """is verizon still talking to allegheny, and how many routes did it accept"""
    peer = show("verizon", "bgp ipv4 unicast summary")["peers"][ALLEGHENY]
    return peer["state"], peer.get("pfxRcd", 0)


def users(network, subnet):
    return int(run(f"{network}-user", "python3", "/lab/probe.py", subnet))


def look():
    """everything at once, so one row is one moment"""
    with ThreadPoolExecutor(4) as pool:
        path = pool.submit(path_to_website, "verizon")
        peer = pool.submit(session)
        verizon = pool.submit(users, "vz", "10.7.0")
        att = pool.submit(users, "att", "10.70.0")
        return {"path": path.result()[0], "block": path.result()[1], "session": peer.result()[0],
                "accepted": peer.result()[1], "verizon": verizon.result(), "att": att.result()}
