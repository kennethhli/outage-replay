"""health check that runs on both DNS sites

tries to reach the web server in the data center every second
3 fails in a row = unhealthy, 2 good ones in a row = healthy again

when a site is unhealthy:
  safeguard off: pull the DNS route, same as facebook in 2021
  safeguard on:  keep the route but make the AS_PATH longer, so it's only used as a last resort
"""
import os
import socket
import subprocess
import time

DATA_CENTER = ("10.50.80.10", 80)
SAFEGUARD_FILE = "/tmp/safeguard-on"

ANNOUNCE = ["router bgp 65053", "address-family ipv4 unicast", "network 10.50.53.0/24"]
WITHDRAW = ["router bgp 65053", "address-family ipv4 unicast", "no network 10.50.53.0/24"]
NORMAL_PATH = ["route-map TO-EDGE permit 10", "no set as-path prepend"]
LONGER_PATH = ["route-map TO-EDGE permit 10", "set as-path prepend 65053 65053 65053"]

ACTIONS = {
    "normal": [NORMAL_PATH, ANNOUNCE],
    "withdrawn": [WITHDRAW],
    "last resort": [LONGER_PATH, ANNOUNCE],
}


def data_center_reachable():
    try:
        socket.create_connection(DATA_CENTER, timeout=1).close()
        return True
    except OSError:
        return False


def configure(lines):
    command = ["vtysh", "-c", "configure terminal"]
    for line in lines:
        command += ["-c", line]
    return subprocess.run(command, stdout=subprocess.DEVNULL).returncode == 0


def main():
    healthy = True
    streak = 0  # how many checks in a row disagree with healthy
    state = "normal"
    while True:
        reachable = data_center_reachable()
        streak = 0 if reachable == healthy else streak + 1
        if streak >= (3 if healthy else 2):
            healthy = reachable
            streak = 0

        if healthy:
            wanted = "normal"
        elif os.path.exists(SAFEGUARD_FILE):
            wanted = "last resort"
        else:
            wanted = "withdrawn"

        if wanted != state and all([configure(step) for step in ACTIONS[wanted]]):
            state = wanted
            print(time.strftime("%H:%M:%S"), "DNS route:", state, flush=True)
        time.sleep(1)


if __name__ == "__main__":
    main()
