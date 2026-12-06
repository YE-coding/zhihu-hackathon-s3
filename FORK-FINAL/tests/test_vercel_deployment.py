import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
import importlib.util


entry = Path(__file__).resolve().parents[1] / "api" / "index.py"
spec = importlib.util.spec_from_file_location("vercel_entry", entry)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class TestVercelSessionLifecycle(unittest.TestCase):
    def test_route_and_restore_across_independent_engines(self):
        store = module.handler.session_store
        records = {}

        def redis(command, *args):
            if command == "GET":
                return records.get(args[0])
            if command == "SET" and args[0] not in records:
                records[args[0]] = args[1]
                return "OK"
            if command == "EVAL":
                _, _, key, previous, value, _ = args
                if records.get(key) == previous:
                    records[key] = value
                    return 1
                return 0
            raise AssertionError(f"Unexpected storage command: {command}")

        with patch.object(store, "_command", side_effect=redis), ThreadingHTTPServer(("127.0.0.1", 0), module.handler) as httpd:
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            base = f"http://127.0.0.1:{httpd.server_port}"

            def send(path, data=None):
                encoded = json.dumps(data).encode() if data is not None else None
                request = Request(base + path, data=encoded, headers={"Content-Type": "application/json"})
                with urlopen(request, timeout=3) as response:
                    return json.load(response)

            try:
                session = send("/api/index?__fork_route=session%2Fstart", {"mode": "explore"})
                sid = session["session_id"]
                answered = send("/api/index?__fork_route=session%2Fanswer", {
                    "session_id": sid, "node_id": "00.01", "revision": session["revision"], "answer": False,
                })
                restored = send(f"/api/session/{sid}")
                self.assertEqual(restored["next_question"], answered["next_question"])
                self.assertEqual(restored["progress"]["answered"], 1)
                self.assertEqual(len(records), 1)

                snapshot, state = store.load(sid)
                reverted = send("/api/session/back", {"session_id": sid, "revision": restored["revision"]})
                self.assertEqual(reverted["next_question"]["id"], "00.01")
                with self.assertRaisesRegex(ValueError, "REVISION_CONFLICT"):
                    store.save(sid, state, snapshot)
                self.assertEqual(send(f"/api/session/{sid}")["progress"]["answered"], 0)
            finally:
                httpd.shutdown()
                thread.join()
