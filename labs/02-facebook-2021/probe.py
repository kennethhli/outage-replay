"""runs on the user container, tries DNS and the website once and prints the results as JSON"""
import json
import random
import socket
import struct
import urllib.request
from concurrent.futures import ThreadPoolExecutor

NAME = "www.social.test"
WEB_IP = "10.50.80.10"
COMPANY_DNS = "10.50.53.53"
RESOLVER = "127.0.0.1"
TIMEOUT = 1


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


def website():
    with urllib.request.urlopen(f"http://{WEB_IP}/", timeout=TIMEOUT) as page:
        return page.status == 200


def works(test, *args):
    try:
        return test(*args)
    except OSError:
        return False


with ThreadPoolExecutor() as pool:
    results = {
        "dns_server": pool.submit(works, lookup, COMPANY_DNS),
        "name_lookup": pool.submit(works, lookup, RESOLVER),
        "web_by_ip": pool.submit(works, website),
    }
    print(json.dumps({name: r.result() for name, r in results.items()}))
