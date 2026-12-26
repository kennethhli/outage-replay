"""tiny web server for the lab

python's normal http.server only lets 5 connections wait in line, so it drops
some when all the pretend users show up at once
"""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

ThreadingHTTPServer.request_queue_size = 128
ThreadingHTTPServer(("", 80), partial(SimpleHTTPRequestHandler, directory="/site")).serve_forever()
