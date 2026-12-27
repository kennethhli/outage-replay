"""tests for the parts that don't need the lab running

usage: python3 test_lab.py
"""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "dqe"))

from compare import verdict
from fix import FIXES
from optimizer import halves
from rpki import BLOCKS, ERROR, RESET_QUERY, SERIAL_QUERY, answer


def split(data):
    """cut a reply back into (version, kind, whole message)"""
    messages = []
    while data:
        version, kind, _, length = struct.unpack("!BBHI", data[:8])
        messages.append((version, kind, data[:length]))
        data = data[length:]
    return messages


class Optimizer(unittest.TestCase):
    def test_cuts_a_block_in_half(self):
        self.assertEqual(list(halves("10.20.0.0/20")), ["10.20.0.0/21", "10.20.8.0/21"])
        self.assertEqual(list(halves("10.20.144.0/20")), ["10.20.144.0/21", "10.20.152.0/21"])


class Rpki(unittest.TestCase):
    def test_sends_every_rule_with_the_size_limit(self):
        reply = split(answer(1, RESET_QUERY, b"", 20))
        self.assertEqual([kind for _, kind, _ in reply], [3] + [4] * len(BLOCKS) + [7])
        add, length, longest, _, address, owner = struct.unpack("!BBBB4sI", reply[1][2][8:])
        self.assertEqual((add, length, longest, address, owner), (1, 20, 20, bytes([10, 20, 0, 0]), 13335))

    def test_nothing_new_the_second_time(self):
        self.assertEqual([kind for _, kind, _ in split(answer(1, SERIAL_QUERY, b"", 20))], [3, 7])

    def test_old_version_gets_the_short_ending(self):
        self.assertEqual(len(split(answer(0, RESET_QUERY, b"", 20))[-1][2]), 12)
        self.assertEqual(len(split(answer(1, RESET_QUERY, b"", 20))[-1][2]), 24)

    def test_asks_newer_routers_to_step_down(self):
        query = struct.pack("!BBHI", 2, RESET_QUERY, 0, 8)
        [(version, kind, message)] = split(answer(2, RESET_QUERY, query, 20))
        self.assertEqual((version, kind), (1, ERROR))
        self.assertIn(query, message)


class Fixes(unittest.TestCase):
    def test_the_two_rpki_fixes_only_differ_by_server(self):
        real, loose = str(FIXES["rpki"][2:]), str(FIXES["rpki-loose"][2:])
        self.assertEqual(real.replace("8282", "8283"), loose)

    def test_verdict(self):
        self.assertEqual([verdict(n, 60) for n in (60, 45, 5)], ["stopped it", "helped a bit", "didn't help"])


if __name__ == "__main__":
    unittest.main()
