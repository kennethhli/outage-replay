"""the website, plus a place for the crowd's traffic to land"""
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"hello from cloudflare\n"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


# never read, it's only open so the kernel doesn't send errors back
crowd = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
crowd.bind(("", 9))
ThreadingHTTPServer.request_queue_size = 128
ThreadingHTTPServer(("", 80), Page).serve_forever()
