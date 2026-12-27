"""runs on a user container, loads the website as 20 different users and prints how many worked"""
import socket
import sys
from concurrent.futures import ThreadPoolExecutor

WEBSITE = ("10.20.0.10", 80)
TIMEOUT = 1


def load_page(user):
    try:
        with socket.create_connection(WEBSITE, TIMEOUT, source_address=(user, 0)) as s:
            s.sendall(b"GET / HTTP/1.0\r\n\r\n")
            return b" 200 " in s.recv(100)
    except OSError:
        return False


users = [f"{sys.argv[1]}.{n}" for n in range(101, 121)]
with ThreadPoolExecutor(len(users)) as pool:
    print(sum(pool.map(load_page, users)))
