"""tests for how the map follows traffic, doesn't need the lab running

usage: python3 test_map.py
"""
import unittest

from map import LINKS, NODES, next_ports, trace

BIG_BLOCK = {"type": "blackhole", "dst": "10.50.0.0/16", "flags": []}


def route(dst, *ports):
    return {"dst": dst, "nexthops": [{"dev": port, "flags": []} for port in ports]}


def everything_up():
    up = {node: set() for node in NODES}
    for link in LINKS:
        for node, port in link:
            up[node].add(port)
    return up


def web_tables():
    tables = {node: [] for node in NODES}
    tables["user"] = [route("default", "eth1")]
    tables["isp"] = [route("10.50.0.0/16", "eth2", "eth3"), route("10.50.80.0/24", "eth2", "eth3")]
    tables["edge1"] = tables["edge2"] = [BIG_BLOCK, route("10.50.80.0/24", "eth2")]
    tables["bb1"] = tables["bb2"] = [route("10.50.80.0/24", "eth3")]
    tables["dc1"] = [route("10.50.80.0/24", "eth3")]
    return tables


class Map(unittest.TestCase):
    def test_most_specific_route_wins(self):
        self.assertEqual(next_ports([route("default", "eth1"), BIG_BLOCK, route("10.50.80.0/24", "eth2")]), ["eth2"])
        self.assertEqual(next_ports([route("default", "eth1"), BIG_BLOCK]), [])
        self.assertEqual(next_ports([]), [])

    def test_healthy_uses_both_edges(self):
        paths = trace(web_tables(), everything_up(), {"web"})
        self.assertEqual([p["nodes"] for p in paths], [
            ["user", "isp", "edge1", "bb1", "dc1", "web"],
            ["user", "isp", "edge2", "bb2", "dc1", "web"]])
        self.assertTrue(all(p["arrives"] for p in paths))

    def test_edge_without_the_route_drops_traffic(self):
        tables = web_tables()
        tables["edge1"] = [BIG_BLOCK]
        self.assertIn({"nodes": ["user", "isp", "edge1"], "arrives": False}, trace(tables, everything_up(), {"web"}))

    def test_link_that_is_down_stops_traffic(self):
        up = everything_up()
        up["bb1"].discard("eth1")
        self.assertIn({"nodes": ["user", "isp", "edge1"], "arrives": False}, trace(web_tables(), up, {"web"}))

    def test_loop_ends(self):
        tables = web_tables()
        tables["edge1"] = [route("10.50.80.0/24", "eth1")]
        self.assertIn({"nodes": ["user", "isp", "edge1"], "arrives": False}, trace(tables, everything_up(), {"web"}))


if __name__ == "__main__":
    unittest.main()
