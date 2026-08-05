"""PROTOTYPE ONLY: serve the player-experience comparison locally."""

from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from functools import partial


ROOT = Path(__file__).resolve().parent
PORT = 4173


if __name__ == "__main__":
    handler = partial(SimpleHTTPRequestHandler, directory=ROOT)
    print(f"Player experience prototype: http://127.0.0.1:{PORT}/?variant=A")
    ThreadingHTTPServer(("127.0.0.1", PORT), handler).serve_forever()
