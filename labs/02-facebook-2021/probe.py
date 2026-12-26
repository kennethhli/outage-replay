"""runs on the user container, tries DNS and the website once and prints the results as JSON"""
import json
import random
import socket
import struct
from concurrent.futures import ThreadPoolExecutor

NAME = "www.social.test"
WEB_IP = "10.50.80.10"
COMPANY_DNS = "10.50.53.53"
RESOLVER = "127.0.0.1"
TIMEOUT = 1
USERS = [f"10.9.0.{n}" for n in range(101, 121)]


def lookup(server):
    """ask for the website's address and make sure we get the right one back"""
    query_id = random.randrange(65536)
    labels = b"".join(bytes([len(p)]) + p.encode() for p in NAME.split("."))
    # 0x0100 = please do recursion, then type 1 (A record) and class 1 (internet)
    packet = struct.pack("!6H", query_id, 0x0100, 1, 0, 0, 0) + labels + b"\0" + struct.pack("!2H", 1, 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(TIMEOUT)
        s.connect((server, 53))
        s.send(packet)
        reply = s.recv(1500)
    reply_id, flags = struct.unpack("!2H", reply[:4])
    return reply_id == query_id and flags & 0xF == 0 and socket.inet_aton(WEB_IP) in reply


def website(user):
    """load the page as one of the users"""
    with socket.create_connection((WEB_IP, 80), TIMEOUT, source_address=(user, 0)) as s:
        s.sendall(b"GET / HTTP/1.0\r\n\r\n")
        return b" 200 " in s.recv(100)


def works(test, *args):
    try:
        return test(*args)
    except OSError:
        return False


with ThreadPoolExecutor(len(USERS) + 2) as pool:
    pages = [pool.submit(works, website, user) for user in USERS]
    results = {
        "dns_server": pool.submit(works, lookup, COMPANY_DNS),
        "name_lookup": pool.submit(works, lookup, RESOLVER),
    }
    answer = {name: r.result() for name, r in results.items()}
    answer["web_users"] = [sum(page.result() for page in pages), len(pages)]
    print(json.dumps(answer))
