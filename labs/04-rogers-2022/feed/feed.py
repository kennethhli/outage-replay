"""pretends to be the rest of the internet by announcing 200,000 made up routes

it's just enough BGP to say hello, send routes and stay connected
"""
import socket
import struct
import threading
import time

ROUTES = 200_000
AS = 64501
ADDRESS = "198.51.100.2"
OPEN, UPDATE, KEEPALIVE = 1, 2, 4
PER_MESSAGE = 900  # a BGP message can't be bigger than 4096 bytes


def message(kind, body=b""):
    return b"\xff" * 16 + struct.pack("!HB", 19 + len(body), kind) + body


def hello():
    # says we do IPv4 routes and 4 byte AS numbers
    abilities = b"\x01\x04\x00\x01\x00\x01" + b"\x41\x04" + struct.pack("!I", AS)
    options = bytes([2, len(abilities)]) + abilities
    return message(OPEN, struct.pack("!BHH4sB", 4, AS, 90, socket.inet_aton(ADDRESS), len(options)) + options)


def announce(prefixes):
    path = struct.pack("!BBI", 2, 1, AS)
    attributes = (b"\x40\x01\x01\x00"  # origin
                  + b"\x40\x02" + bytes([len(path)]) + path
                  + b"\x40\x03\x04" + socket.inet_aton(ADDRESS))
    return message(UPDATE, struct.pack("!HH", 0, len(attributes)) + attributes + b"".join(prefixes))


def prefixes():
    """20.0.0.0/24, 20.0.1.0/24 and so on"""
    for n in range(ROUTES):
        yield bytes([24]) + struct.pack("!I", (20 << 24) + (n << 8))[:3]


def updates():
    batch = []
    for prefix in prefixes():
        batch.append(prefix)
        if len(batch) == PER_MESSAGE:
            yield announce(batch)
            batch = []
    if batch:
        yield announce(batch)


def talk(connection):
    # nothing the router says back matters here, but it has to be read
    threading.Thread(target=lambda: [None for _ in iter(lambda: connection.recv(65536), b"")], daemon=True).start()
    connection.sendall(hello() + message(KEEPALIVE))
    time.sleep(1)
    for update in updates():
        connection.sendall(update)
    while True:
        connection.sendall(message(KEEPALIVE))
        time.sleep(20)


def main():
    with socket.create_server(("", 179)) as server:
        while True:
            connection, _ = server.accept()
            try:
                with connection:
                    talk(connection)
            except OSError:
                pass  # the router hung up, wait for it to call again


if __name__ == "__main__":
    main()
