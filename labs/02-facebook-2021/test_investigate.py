"""tests for reading the logs and grading, doesn't need the lab or the AI

usage: python3 test_investigate.py
"""
import unittest

from investigate import READ_ONLY, answer_format, bad_citations, read_log, seconds, started
from score import CASES, grade

DAY = "2026/12/27 02:19:"
LOG = f"""{DAY}38.142 MGMTD: [A-B] Configuration Read in Took: 00:00:00
{DAY}54.170 MGMTD: [A-B] vty[23]@# configure terminal
{DAY}54.171 MGMTD: [A-B] vty[23]@(config)# interface eth1
{DAY}54.171 OSPF: [A-B] vty[21]@(config)# interface eth1
{DAY}54.173 MGMTD: [A-B] vty[23]@(config-if)# shutdown
{DAY}54.174 OSPF: [A-B] AdjChg: Nbr 10.50.1.1 on eth1: Full -> Deleted
{DAY}54.175 MGMTD: [A-B] vty[23]@(config-if)# exit
{DAY}54.176 MGMTD: [A-B] vty[23]@(config)# interface eth2
{DAY}54.177 MGMTD: [A-B] vty[23]@(config-if)# shutdown
{DAY}55.000 ZEBRA: [A-B][EC 4043309093] generic-netlink-cmd (NS 0) error: Not supported
{DAY}59.330 BGP: [A-B] vty[30]@(config)# router bgp 65053
{DAY}59.331 BGP: [A-B] vty[30]@(config-router)# address-family ipv4 unicast
{DAY}59.332 BGP: [A-B] vty[30]@(config-router-af)# no network 10.50.53.0/24
{DAY}59.333 STATIC: [A-B] vty[18]@# show version
"""


class Investigate(unittest.TestCase):
    def lines(self, **options):
        return [text for _, text in read_log("bb1", LOG, seconds(DAY + "50"), **options)]

    def test_log_is_short_and_keeps_every_command(self):
        self.assertEqual(self.lines(), [
            "bb1: command typed: interface eth1 > shutdown",
            "bb1: AdjChg: Nbr 10.50.1.1 on eth1: Full -> Deleted",
            "bb1: command typed: interface eth2 > shutdown",
            "bb1: command typed: router bgp 65053 > address-family ipv4 unicast > no network 10.50.53.0/24"])

    def test_commands_can_be_hidden(self):
        self.assertEqual(self.lines(show_commands=False), ["bb1: AdjChg: Nbr 10.50.1.1 on eth1: Full -> Deleted"])

    def test_finds_when_the_router_started(self):
        self.assertAlmostEqual(started(LOG), seconds(DAY + "38.142"))

    def test_made_up_evidence_is_caught(self):
        self.assertEqual(bad_citations({"evidence": [1, 3, 0, 9]}, ["a", "b", "c"]), [0, 9])

    def test_abnormal_lines_have_to_be_real(self):
        items = answer_format(["now: a", "log: b"])["properties"]["abnormal"]["items"]
        self.assertEqual(items["enum"], ["now: a"])

    def test_nothing_on_the_list_can_change_the_lab(self):
        for command in READ_ONLY.values():
            if command[0] == "vtysh":
                self.assertEqual(len(command), 3)
                self.assertTrue(command[2].startswith("show "))

    def test_grading(self):
        truth = CASES["whole backbone shut down"][2]
        self.assertEqual(grade({**truth, "where": ["bb2", "bb1"]}, truth), [True, True, True])
        self.assertEqual(grade({**truth, "where": ["bb1", "dc1"]}, truth), [True, False, True])


if __name__ == "__main__":
    unittest.main()
