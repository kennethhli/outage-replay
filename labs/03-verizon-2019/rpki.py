"""tiny RPKI server, tells a router who is allowed to announce which addresses

speaks the RPKI to Router protocol (RFC 8210). a real one downloads signed
records and checks the signatures, this one just has a list

port 8282 has cloudflare's real rule: nothing smaller than a /20
port 8283 has the same rule without that limit, to see if it matters
"""
import socketserver
import struct
import threading

OWNER = 13335
BLOCKS = [f"10.20.{n}.0" for n in range(0, 160, 16)]
LENGTH = 20
SERIAL = 1
SESSION = 1

SERIAL_QUERY, RESET_QUERY, CACHE_RESPONSE, IPV4_PREFIX, END_OF_DATA, ERROR = 1, 2, 3, 4, 7, 10
NEWEST_VERSION = 1


def message(version, kind, session, body=b""):
    return struct.pack("!BBHI", version, kind, session, 8 + len(body)) + body


def rules(version, max_length):
    for block in BLOCKS:
        address = bytes(map(int, block.split(".")))
        # the 1 means add this rule
        yield message(version, IPV4_PREFIX, 0, struct.pack("!BBBB4sI", 1, LENGTH, max_length, 0, address, OWNER))


def answer(version, kind, query, max_length):
    if version > NEWEST_VERSION:
        # 4 = unsupported version, the router tries again with an older one
        return message(NEWEST_VERSION, ERROR, 4, struct.pack("!I", len(query)) + query + struct.pack("!I", 0))
    if kind not in (SERIAL_QUERY, RESET_QUERY):
        return b""
    reply = message(version, CACHE_RESPONSE, SESSION)
    # a serial query means "anything new since last time?" and there never is
    if kind == RESET_QUERY:
        reply += b"".join(rules(version, max_length))
    # how often to ask again, in seconds. older routers don't expect these
    timers = struct.pack("!III", 3600, 600, 7200) if version else b""
    return reply + message(version, END_OF_DATA, SESSION, struct.pack("!I", SERIAL) + timers)


class Router(socketserver.StreamRequestHandler):
    def handle(self):
        while len(header := self.rfile.read(8)) == 8:
            version, kind, _, length = struct.unpack("!BBHI", header)
            query = header + self.rfile.read(max(0, min(length, 1000) - 8))
            self.wfile.write(answer(version, kind, query, self.server.max_length))
            if version > NEWEST_VERSION:
                return


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


def serve(port, max_length):
    server = Server(("127.0.0.1", port), Router)
    server.max_length = max_length
    return server


if __name__ == "__main__":
    threading.Thread(target=serve(8283, 24).serve_forever, daemon=True).start()
    serve(8282, LENGTH).serve_forever()
