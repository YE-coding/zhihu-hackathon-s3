"""Vercel entry point for the existing same-origin decision API."""
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from server import ForkHandler
from session_store import RedisSessionStore


class handler(ForkHandler):
    session_store = RedisSessionStore()

    def _restore_api_path(self):
        segments = urlsplit(self.path)
        params = parse_qsl(segments.query, keep_blank_values=True)
        routes = [value for name, value in params if name == "__fork_route"]
        if segments.path in {"/api/index", "/api/index.py"} and routes:
            query = urlencode([(name, value) for name, value in params if name != "__fork_route"])
            self.path = f"/api/{routes[0].lstrip('/')}" + (f"?{query}" if query else "")

    def do_GET(self):
        self._restore_api_path()
        super().do_GET()

    def do_POST(self):
        self._restore_api_path()
        super().do_POST()
