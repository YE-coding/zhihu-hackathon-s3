"""
FORK-FINAL HTTP Server (Standard Library ThreadingHTTPServer)
Zero external dependency risk, fast startup, strict path traversal protection,
request size limit, CORS whitelist, and full API contract from V4 Section 8.
"""
import json
import mimetypes
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlparse

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from catalog import ASSETS_DIR, DATA_DIR, CatalogStore
from engine import DecisionEngine
from session_store import SessionStoreUnavailable
from zhihu import read_topic


MAX_BODY_BYTES = 256 * 1024
ALLOWED_ORIGINS = {
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:4173",
    "http://127.0.0.1:4173",
    "http://localhost:8787",
    "http://127.0.0.1:8787",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
}

CATALOG = CatalogStore(DATA_DIR)
ENGINE = DecisionEngine(CATALOG)


class ForkHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    session_store = None

    def _decision(self, method, *args, **kwargs):
        if self.session_store is None:
            return getattr(ENGINE, method)(*args, **kwargs)

        engine = DecisionEngine(CATALOG)
        if method == "start_session":
            result = engine.start_session(**kwargs)
            session_id = result["session_id"]
            self.session_store.save(session_id, engine.sessions[session_id], None)
            return result

        session_id = args[0]
        snapshot, state = self.session_store.load(session_id)
        engine.sessions[session_id] = state
        result = getattr(engine, method)(*args, **kwargs)
        if method != "get_session":
            self.session_store.save(session_id, engine.sessions[session_id], snapshot)
        return result

    def log_message(self, format: str, *args: Any) -> None:
        # Suppress noisy access logs unless debugging
        if os.environ.get("FORK_DEBUG") == "1":
            super().log_message(format, *args)

    def _cors_headers(self) -> Dict[str, str]:
        origin = self.headers.get("Origin", "")
        headers = {
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, X-Idempotency-Key",
        }
        if origin in ALLOWED_ORIGINS:
            headers["Access-Control-Allow-Origin"] = origin
        elif not origin:
            headers["Access-Control-Allow-Origin"] = "*"
        return headers

    def _send_json(self, code: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, code: int, error_code: str, message: str) -> None:
        self._send_json(code, {"error": error_code, "message": message})

    def _read_json_body(self) -> Dict[str, Any]:
        length_str = self.headers.get("Content-Length", "0")
        try:
            length = int(length_str)
        except ValueError:
            raise ValueError("Invalid Content-Length")
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("Request body too large")
        if length == 0:
            return {}
        raw = self.rfile.read(length)
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("JSON body must be an object")
        return data

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Content-Length", "0")
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        if path == "/api/health":
            stats = CATALOG.get_catalog_stats()
            self._send_json(200, {
                "status": "ok",
                "search_ready": len(CATALOG.products) > 0,
                "decision_engine_ready": len(CATALOG.nodes) == 91,
                "nodes_count": len(CATALOG.nodes),
                "catalog": stats,
            })
            return

        if path == "/api/catalog/stats":
            self._send_json(200, CATALOG.get_catalog_stats())
            return

        if path == "/api/module_templates":
            tpl_data = CATALOG._load_json("module_templates.json")
            self._send_json(200, tpl_data)
            return

        if path == "/api/search":
            qs = parse_qs(parsed.query)
            q = qs.get("q", [""])[0]
            limit = min(30, max(1, int(qs.get("limit", ["10"])[0] or 10)))
            results = CATALOG.search_products(q, limit=limit)
            self._send_json(200, {"query": q, "count": len(results), "results": results})
            return

        if path.startswith("/api/evidence/"):
            eid = path[len("/api/evidence/"):].strip("/")
            ev = CATALOG.evidence_map.get(eid)
            if not ev:
                self._send_error_json(404, "EVIDENCE_NOT_FOUND", f"Evidence {eid} not found")
                return
            self._send_json(200, ev)
            return

        if path.startswith("/api/session/"):
            sub = path[len("/api/session/"):].strip("/")
            if sub.endswith("/result"):
                sid = sub[:-len("/result")].strip("/")
                try:
                    resp = self._decision("get_session", sid)
                    self._send_json(200, {"session_id": sid, "status": resp["status"], "result": resp["result"], "final_rank": resp["final_rank"]})
                except KeyError as e:
                    self._send_error_json(404, "SESSION_NOT_FOUND", str(e))
                except SessionStoreUnavailable as e:
                    self._send_error_json(503, "SESSION_STORE_UNAVAILABLE", str(e))
                return
            elif "/" not in sub and sub:
                try:
                    resp = self._decision("get_session", sub)
                    self._send_json(200, resp)
                except KeyError as e:
                    self._send_error_json(404, "SESSION_NOT_FOUND", str(e))
                except SessionStoreUnavailable as e:
                    self._send_error_json(503, "SESSION_STORE_UNAVAILABLE", str(e))
                return

        if path.startswith("/api/assets/"):
            rel = path[len("/api/assets/"):].lstrip("/")
            self._serve_asset(rel)
            return

        # Optional: serve built frontend dist if present
        dist_dir = BACKEND_DIR.parent / "frontend" / "dist"
        if dist_dir.exists() and not path.startswith("/api/"):
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            target = (dist_dir / rel).resolve()
            if str(target).startswith(str(dist_dir.resolve())) and target.is_file():
                self._serve_file(target)
                return
            index_file = dist_dir / "index.html"
            if index_file.is_file():
                self._serve_file(index_file)
                return

        self._send_error_json(404, "NOT_FOUND", f"Route not found: {path}")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)

        try:
            body = self._read_json_body()
        except Exception as e:
            self._send_error_json(400, "INVALID_JSON", str(e))
            return

        try:
            if path == "/api/search":
                q = body.get("query") or body.get("q") or ""
                limit = min(30, max(1, int(body.get("limit", 10))))
                results = CATALOG.search_products(q, limit=limit)
                self._send_json(200, {"query": q, "count": len(results), "results": results})
                return

            if path == "/api/session/start":
                mode = body.get("mode", "explore")
                user_ids = body.get("user_product_ids") or []
                conservative_skip = bool(body.get("conservative_skip", False))
                resp = self._decision(
                    "start_session", mode=mode, user_product_ids=user_ids,
                    conservative_skip=conservative_skip, flow=body.get("flow", "classic"),
                )
                self._send_json(200, resp)
                return

            if path == "/api/session/zhihu":
                session = self._decision("get_session", body.get("session_id"))
                topic_id = body.get("topic_id")
                if not any(topic["id"] == topic_id for topic in session["zhihu_topics"]):
                    self._send_error_json(400, "TOPIC_NOT_AVAILABLE", "请先确认对应的噪声场景。")
                    return
                self._send_json(200, read_topic(topic_id))
                return

            if path == "/api/session/answer":
                sid = body.get("session_id")
                nid = body.get("node_id")
                ans = body.get("answer")
                rev = body.get("revision")
                idem = body.get("idempotency_key") or self.headers.get("X-Idempotency-Key")
                if not sid or not nid or ans is None:
                    self._send_error_json(400, "MISSING_FIELDS", "session_id, node_id, and answer are required")
                    return
                resp = self._decision("submit_answer", sid, nid, ans, revision=rev, idempotency_key=idem)
                self._send_json(200, resp)
                return

            if path == "/api/session/compare":
                sid = body.get("session_id")
                cid = body.get("comparison_id")
                chosen = body.get("chosen") or body.get("chosen_attribute_id")
                rev = body.get("revision")
                if not sid or not cid or not chosen:
                    self._send_error_json(400, "MISSING_FIELDS", "session_id, comparison_id, and chosen are required")
                    return
                resp = self._decision("submit_compare", sid, cid, chosen, revision=rev)
                self._send_json(200, resp)
                return

            if path == "/api/session/conflict":
                sid = body.get("session_id")
                cid = body.get("conflict_id")
                action = body.get("action")
                new_val = body.get("new_value")
                rev = body.get("revision")
                if not sid or not cid or not action:
                    self._send_error_json(400, "MISSING_FIELDS", "session_id, conflict_id, and action are required")
                    return
                resp = self._decision("submit_conflict", sid, cid, action, new_value=new_val, revision=rev)
                self._send_json(200, resp)
                return

            if path == "/api/session/back":
                sid = body.get("session_id")
                if not sid:
                    self._send_error_json(400, "MISSING_FIELDS", "session_id is required")
                    return
                resp = self._decision("step_back", sid, revision=body.get("revision"))
                self._send_json(200, resp)
                return

            if path == "/api/session/custom":
                # Controlled custom natural language input: safe keyword extraction without arbitrary mutation
                sid = body.get("session_id")
                text = str(body.get("text", "")).strip()
                if not sid or not text:
                    self._send_error_json(400, "MISSING_FIELDS", "session_id and text are required")
                    return
                resp = self._decision("record_note", sid, text, body.get("request_id"))
                self._send_json(200, {
                    "session_id": sid,
                    "intent": "custom_note_recorded",
                    "text": text[:200],
                    "needs_confirmation": False,
                    "clarification": "已记录你的补充说明，你可以继续回答当前问题或选择“跳过/未知”。",
                    "session": resp,
                })
                return

            self._send_error_json(404, "NOT_FOUND", f"Route not found: {path}")

        except SessionStoreUnavailable as e:
            self._send_error_json(503, "SESSION_STORE_UNAVAILABLE", str(e))
        except KeyError as e:
            self._send_error_json(404, "NOT_FOUND", str(e))
        except ValueError as e:
            msg = str(e)
            if msg.startswith("REVISION_CONFLICT"):
                self._send_error_json(409, "REVISION_CONFLICT", msg)
            else:
                self._send_error_json(400, "BAD_REQUEST", msg)
        except Exception as e:
            self._send_error_json(500, "INTERNAL_ERROR", str(e))

    def _serve_asset(self, rel_path: str) -> None:
        base = ASSETS_DIR.resolve()
        target = (base / rel_path).resolve()
        if not str(target).startswith(str(base)) or not target.is_file():
            self._send_error_json(404, "ASSET_NOT_FOUND", "Asset not found")
            return
        self._serve_file(target)

    def _serve_file(self, target: Path) -> None:
        ctype, _ = mimetypes.guess_type(str(target))
        if not ctype:
            ctype = "application/octet-stream"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=3600")
        for k, v in self._cors_headers().items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)


def run_server(host: str = "127.0.0.1", port: int = 8787) -> None:
    server = ThreadingHTTPServer((host, port), ForkHandler)
    print(f"FORK-FINAL Backend listening on http://{host}:{port} (nodes={len(CATALOG.nodes)}, products={len(CATALOG.products)})")
    server.serve_forever()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8787"))
    host = os.environ.get("HOST", "127.0.0.1")
    run_server(host, port)
