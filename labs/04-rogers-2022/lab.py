"""shared bits for talking to the lab"""
import subprocess
from concurrent.futures import ThreadPoolExecutor

WEBSITE = ("203.0.113.80", "80")
PHONE = ("10.0.0.91", "911")
# two ways for the engineers to reach dist1, the first only works with the separate management network
DIST1 = ["10.99.0.2", "10.0.0.1"]
CORES = ["core1", "core2"]
FILTER = "match ip address prefix-list CORE-ROUTES"
CONFIG = ["configure terminal", "route-map TO-CORE permit 10"]


class Problem(Exception):
    pass


def run(node, *command, check=True):
    result = subprocess.run(["docker", "exec", f"clab-rogers-{node}", *command], capture_output=True, text=True)
    if check and result.returncode != 0:
        details = (result.stdout + result.stderr).strip()
        raise Problem(f"{node} didn't like that, is the lab running?\n{details}")
    return result.stdout


def vtysh(node, *commands, check=True):
    return run(node, "vtysh", *(part for command in commands for part in ("-c", command)), check=check)


def reach(node, address, port):
    return run(node, "python3", "/lab/probe.py", address, port).strip() == "yes"


def crashes():
    return sum(run(core, "cat", "/tmp/crash.log").count("out of memory") for core in CORES)


def filter_is_on():
    return FILTER in vtysh("dist1", "show running-config")


def visible():
    """can the rest of the internet still see rogers"""
    return "10.8.0.0/24" in run("internet", "ip", "route", "show", "proto", "bgp", "10.8.0.0/24")


def cores_ready():
    """both core routers are up and know the way to the internet"""
    return all("default" in run(core, "ip", "route", "show", "default", "proto", "bgp") for core in CORES)


def look():
    """everything at once, so one row is one moment"""
    checks = {
        "web": lambda: reach("user", *WEBSITE),
        "phone": lambda: reach("user", *PHONE),
        "engineers": lambda: any([reach("ops", address, "22") for address in DIST1[::-1]]),
        "visible": visible,
        "filter": filter_is_on,
        "crashes": crashes,
        "cores": cores_ready,
    }
    with ThreadPoolExecutor(len(checks)) as pool:
        waiting = {name: pool.submit(check) for name, check in checks.items()}
        return {name: check.result() for name, check in waiting.items()}
