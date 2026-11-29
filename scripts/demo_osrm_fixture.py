"""Loopback OSRM stand-in for the approximate, network-free app demo.

The responses are generated from waypoints at 1.18 times great-circle distance
and a constant 60 km/h. They are not archived road-network observations.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os

from services.platform.tests.offline_osrm import fake_osrm_payload


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not self.path.startswith("/route/v1/driving/"):
            self.send_error(404)
            return
        try:
            body = json.dumps(fake_osrm_payload(self.path)).encode()
        except (ValueError, TypeError):
            self.send_error(400)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(os.getenv("DEMO_OSRM_PORT", "18004"))
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
