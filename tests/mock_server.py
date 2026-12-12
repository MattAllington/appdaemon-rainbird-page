"""Serves the page with a fake status/water/stop API, to look at the page without AppDaemon:
   python tests/mock_server.py   then open http://localhost:8805/local/rainbird.html"""
import json, os
from http.server import BaseHTTPRequestHandler, HTTPServer

PAGE = os.path.join(os.path.dirname(__file__), "..", "apps", "rainbird_page", "rainbird.html")
STATUS = {"title": "Rain Bird", "rain_delay": 0, "raining": False, "updated": "10:30:00", "programs_note": "",
          "zones": [{"name": n, "on": n == "Back Lawn", "known": True} for n in ("Front Lawn", "Back Lawn", "Pots")],
          "programs": [{"zone": "Front Lawn", "days": "Mon, Wed, Fri", "start": "6:00 am", "run": "20 min", "program": "A"}],
          "upcoming": [{"day": "Today, Mon 14 Dec", "items": [{"time": "6:00 am", "zone": "Front Lawn", "len": "20 min", "done": True}]},
                       {"day": "Tomorrow, Tue 15 Dec", "items": []}]}

class H(BaseHTTPRequestHandler):
    def _send(self, body, ctype="application/json"):
        self.send_response(200); self.send_header("Content-Type", ctype); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        if self.path.startswith("/api/appdaemon/rainbird_status"):
            self._send(json.dumps(STATUS).encode())
        else:
            self._send(open(PAGE, "rb").read(), "text/html")
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self._send(b'{"ok": true}')

HTTPServer(("127.0.0.1", 8805), H).serve_forever()
