"""tests for the pre-check, doesn't need the lab running

usage: python3 test_change.py
"""
import unittest
from pathlib import Path

from change import TOPOLOGY, ChangeError, check, load_links, load_steps

LINKS = load_links(TOPOLOGY.read_text())
CHANGES = Path(__file__).with_name("changes")


def run(text, down=()):
    return check(LINKS, down, load_steps(text, LINKS))


class PreCheck(unittest.TestCase):
    def test_example_files(self):
        expected = {
            "whole-backbone.txt": (False, {"dns1", "dns2"}),
            "one-link.txt": (True, set()),
            "one-site.txt": (True, {"dns1"}),
        }
        for name, answer in expected.items():
            with self.subTest(name):
                self.assertEqual(run((CHANGES / name).read_text()), answer)

    def test_ports_that_are_already_down_count(self):
        safe, _ = run("bb2 eth1 down", down={("bb1", "eth1")})
        self.assertFalse(safe)

    def test_outage_in_the_middle_is_still_blocked(self):
        safe, _ = run("bb1 eth1 down\nbb2 eth1 down\nbb1 eth1 up")
        self.assertFalse(safe)

    def test_repairs_are_allowed(self):
        safe, _ = run("bb1 eth1 up", down={("bb1", "eth1"), ("bb2", "eth1")})
        self.assertTrue(safe)

    def test_isp_is_not_a_backup_path(self):
        self.assertEqual(run("edge1 eth2 down"), (True, {"dns1"}))

    def test_bad_files_are_refused(self):
        for text in ["", "bb1 eth2", "bb1 eth2 off", "bb9 eth1 down", "edge1 eth1 down"]:
            with self.subTest(text), self.assertRaises(ChangeError):
                load_steps(text, LINKS)


if __name__ == "__main__":
    unittest.main()
