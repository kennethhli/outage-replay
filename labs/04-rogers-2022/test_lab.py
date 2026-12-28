"""tests for the parts that don't need the lab running

usage: python3 test_lab.py
"""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "feed"))

import feed
from compare import add_up, healthy


class Feed(unittest.TestCase):
    def test_every_route_is_different(self):
        routes = list(feed.prefixes())
        self.assertEqual(len(set(routes)), 200_000)
        self.assertEqual(routes[0], bytes([24, 20, 0, 0]))
        self.assertEqual(routes[257], bytes([24, 20, 1, 1]))

    def test_messages_are_valid_and_carry_everything(self):
        routes = 0
        for update in feed.updates():
            length, kind = struct.unpack("!HB", update[16:19])
            self.assertEqual((length, kind), (len(update), feed.UPDATE))
            self.assertLessEqual(length, 4096)
            attributes = struct.unpack("!H", update[21:23])[0]
            routes += (length - 23 - attributes) // 4
        self.assertEqual(routes, 200_000)


class Compare(unittest.TestCase):
    def test_adds_up_the_time_things_were_down(self):
        up, down = {"web": True, "phone": True}, {"web": False, "phone": True}
        self.assertEqual(add_up([(0, up), (1, down), (3, down), (4, up)], 6), {"web": 3, "phone": 0})

    def test_still_down_at_the_end_counts(self):
        self.assertEqual(add_up([(0, {"web": False, "phone": False})], 5), {"web": 5, "phone": 5})

    def test_healthy_means_everything_works(self):
        good = {"web": True, "phone": True, "engineers": True, "visible": True}
        self.assertTrue(healthy(good))
        for name in good:
            self.assertFalse(healthy({**good, name: False}))


if __name__ == "__main__":
    unittest.main()
