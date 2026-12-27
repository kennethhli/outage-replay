"""a tiny version of the "BGP optimizer" DQE was running

usage: python3 optimizer.py on|off

routers always pick the smallest matching block, so an optimizer cuts other
people's routes in half and makes its own network follow the halves. that's
fine as long as the halves never leave the network
"""
import json
import subprocess
import sys

LEVEL3 = "192.0.2.13"


def vtysh(*commands):
    args = [part for command in commands for part in ("-c", command)]
    result = subprocess.run(["vtysh", *args], capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(result.stdout + result.stderr)
    return result.stdout


def halves(prefix):
    """10.20.0.0/20 becomes 10.20.0.0/21 and 10.20.8.0/21"""
    address, length = prefix.split("/")
    a, b, c, d = map(int, address.split("."))
    length = int(length) + 1
    start = a << 24 | b << 16 | c << 8 | d
    for n in (start, start + (1 << 32 - length)):
        yield f"{n >> 24}.{n >> 16 & 255}.{n >> 8 & 255}.{n & 255}/{length}"


def main(mode):
    off = "no " if mode == "off" else ""
    if off and "OPTIMIZER-" not in vtysh("show running-config"):
        print("optimizer was already off")
        return
    routes = json.loads(vtysh("show bgp ipv4 unicast json"))["routes"]
    big = {prefix: paths[0]["path"] for prefix, paths in routes.items() if prefix.endswith("/20")}
    if not big:
        sys.exit("no routes from level3 yet, try again in a few seconds")

    static, network, maps = [], [], []
    for path in sorted(set(big.values())):
        name = "OPTIMIZER-" + path.replace(" ", "-")
        if off:
            maps.append(f"no route-map {name}")
        else:
            # keep the real path, so it still looks like the owner announced it
            maps += [f"route-map {name} permit 10", "set community 33154:3", f"set as-path prepend {path}", "exit"]
    for prefix, path in big.items():
        for half in halves(prefix):
            static.append(f"{off}ip route {half} {LEVEL3}")
            network.append(f"{off}network {half}" + ("" if off else f" route-map OPTIMIZER-{path.replace(' ', '-')}"))
    bgp = ["router bgp 33154", "address-family ipv4 unicast", *network, "exit", "exit"]
    vtysh("configure terminal", *(bgp + static + maps if off else maps + static + bgp))
    print(f"optimizer {mode}, {len(big)} routes cut into {len(network)}")


if __name__ == "__main__":
    if sys.argv[1:] not in (["on"], ["off"]):
        sys.exit(__doc__)
    main(sys.argv[1])
