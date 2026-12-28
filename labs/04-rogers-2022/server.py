"""answers every connection with one line, used for the website and the phone service"""
import socketserver
import sys


class Hello(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.sendall(b"hello\n")


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


Server(("", int(sys.argv[1])), Hello).serve_forever()
