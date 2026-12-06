"""Shared session storage for Vercel's independently scheduled API calls."""
import base64
import json
import os
import re
import zlib
from urllib.request import HTTPRedirectHandler, Request, build_opener

SESSION_TTL = 24 * 60 * 60
UPDATE_IF_UNCHANGED = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    redis.call('SET', KEYS[1], ARGV[2], 'EX', ARGV[3])
    return 1
end
return 0
"""


class SessionStoreUnavailable(Exception):
    pass


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class RedisSessionStore:
    def __init__(self):
        self.opener = build_opener(_NoRedirect())

    def _command(self, *args):
        url = os.getenv("UPSTASH_REDIS_REST_URL") or os.getenv("KV_REST_API_URL", "")
        token = os.getenv("UPSTASH_REDIS_REST_TOKEN") or os.getenv("KV_REST_API_TOKEN", "")
        if not url.startswith("https://") or not token:
            raise SessionStoreUnavailable("云端会话存储尚未配置，请联系项目管理员。")
        try:
            request = Request(url.rstrip("/"), data=json.dumps(args).encode("utf-8"), headers={
                "Authorization": f"Bearer {token}", "Content-Type": "application/json",
            })
            with self.opener.open(request, timeout=5) as response:
                return json.load(response)["result"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise SessionStoreUnavailable("云端会话暂时无法访问，请稍后重试。") from exc

    def _key(self, session_id):
        if not isinstance(session_id, str) or not re.fullmatch(r"s_[0-9a-f]{12,32}", session_id):
            raise KeyError("Session not found")
        return f"chakou:{os.getenv('VERCEL_ENV', 'local')}:v1:{session_id}"

    def load(self, session_id):
        snapshot = self._command("GET", self._key(session_id))
        if snapshot is None:
            raise KeyError("Session not found or expired")
        try:
            return snapshot, json.loads(zlib.decompress(base64.b64decode(snapshot)))
        except (ValueError, TypeError, zlib.error) as exc:
            raise SessionStoreUnavailable("无法读取已保存的会话，请联系项目管理员。") from exc

    def save(self, session_id, state, previous):
        key = self._key(session_id)
        snapshot = base64.b64encode(zlib.compress(json.dumps(state, ensure_ascii=False).encode("utf-8"))).decode("ascii")
        if previous is None:
            updated = self._command("SET", key, snapshot, "EX", SESSION_TTL, "NX") == "OK"
        else:
            updated = self._command("EVAL", UPDATE_IF_UNCHANGED, 1, key, previous, snapshot, SESSION_TTL) == 1
        if not updated:
            raise ValueError("REVISION_CONFLICT: 会话已更新，请刷新后重试。")
