"""Record packets from one interface and write them to stdout as a pcap file.

Runs inside a router container, which has Python but no tcpdump.
Usage: python3 capture.py INTERFACE SECONDS > file.pcap
"""
import socket
import struct
import sys
import time

interface, seconds = sys.argv[1], float(sys.argv[2])
ETH_P_ALL = 0x0003  # every protocol, both directions
out = sys.stdout.buffer

sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH_P_ALL))
sock.bind((interface, 0))

# pcap file header: magic, version 2.4, timezone, accuracy, max length, Ethernet
out.write(struct.pack("=IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
out.flush()

deadline = time.monotonic() + seconds
while (left := deadline - time.monotonic()) > 0:
    sock.settimeout(left)
    try:
        packet = sock.recv(65535)
    except socket.timeout:
        break
    now = time.time()
    out.write(struct.pack("=IIII", int(now), int(now % 1 * 1_000_000), len(packet), len(packet)))
    out.write(packet)
    out.flush()
