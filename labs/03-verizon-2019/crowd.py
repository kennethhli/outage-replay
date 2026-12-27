"""stands in for everyone else on Verizon using Cloudflare, about 5 Mbit/s nonstop

allegheny's link in this lab only fits 1 Mbit/s
"""
import socket
import time

WEBSITE = ("10.20.0.10", 9)
SIZE = 1200
PER_SECOND = 520

with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
    while True:
        for _ in range(PER_SECOND // 20):
            try:
                s.sendto(b"x" * SIZE, WEBSITE)
            except OSError:
                pass  # no route yet
        time.sleep(0.05)
