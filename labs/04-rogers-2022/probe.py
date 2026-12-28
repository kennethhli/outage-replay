"""checks once if something can be reached: python3 probe.py ADDRESS PORT, prints yes or no"""
import socket
import sys

try:
    with socket.create_connection((sys.argv[1], int(sys.argv[2])), 0.8) as s:
        print("yes" if s.recv(100) else "no")
except OSError:
    print("no")
