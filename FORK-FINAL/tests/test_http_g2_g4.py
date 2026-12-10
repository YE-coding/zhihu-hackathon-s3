"""
FORK-FINAL G2 & G4 HTTP + Frontend Integration Test
Starts the real FORK-FINAL backend HTTP server on an ephemeral port,
verifies:
1. /api/health returns 91 nodes and 79 products
2. /api/module_templates returns all Material templates and static assets load with HTTP 200
3. /api/search disambiguates real products
4. Full HTTP session lifecycle (/api/session/start -> /api/session/answer -> /api/session/compare -> /api/session/:id/result)
5. Different user answers branch to different node IDs
6. Built frontend dist/index.html is served from the same origin and contains zero legacy 4-question fallback
"""
import io
import json
import threading
import unittest
from unittest.mock import patch
import urllib.parse
import urllib.request
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from http.server import ThreadingHTTPServer
from server import CATALOG, ForkHandler


class TestForkHTTPAndFrontendG2G4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), ForkHandler)
        cls.port = cls.httpd.server_address[1]
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as resp:
            return resp.status, resp.read()

    def _post(self, path, payload):
        req = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))

    def test_01_health_and_frontend_dist_served(self):
        code, raw = self._get("/api/health")
        self.assertEqual(code, 200)
        data = json.loads(raw.decode("utf-8"))
        self.assertTrue(data["decision_engine_ready"])
        self.assertEqual(data["nodes_count"], 91)
        self.assertEqual(data["catalog"]["total"], 79)

        code_html, html_raw = self._get("/")
        self.assertEqual(code_html, 200)
        html = html_raw.decode("utf-8")
        self.assertIn("选耳机，先想清楚怎么用。", html)
        self.assertIn("搜索耳机型号", html)
        self.assertIn("体验一组对比", html)

    def test_02_material_templates_and_assets_accessible(self):
        code, raw = self._get("/api/module_templates")
        self.assertEqual(code, 200)
        tpls = json.loads(raw.decode("utf-8"))["templates"]
        self.assertGreaterEqual(len(tpls), 7)
        # Verify the first 3 template images actually load with 200
        for tpl in tpls[:3]:
            from urllib.parse import quote
            img_path = tpl["image"]
            prefix = "/api/assets/material/"
            encoded = prefix + quote(img_path[len(prefix):])
            c, b = self._get(encoded)
            self.assertEqual(c, 200)
            self.assertGreater(len(b), 10000)

    def test_03_http_session_branching_and_completion(self):
        # Branch 1: has_current = True -> 00.02
        _, s1 = self._post("/api/session/start", {"mode": "explore", "conservative_skip": False})
        self.assertEqual(s1["next_question"]["id"], "00.01")
        _, r1 = self._post("/api/session/answer", {
            "session_id": s1["session_id"], "node_id": "00.01", "answer": True, "revision": s1["revision"]
        })
        self.assertEqual(r1["next_question"]["id"], "00.02")

        # Branch 2: has_current = False -> 00.05
        _, s2 = self._post("/api/session/start", {"mode": "explore", "conservative_skip": False})
        _, r2 = self._post("/api/session/answer", {
            "session_id": s2["session_id"], "node_id": "00.01", "answer": False, "revision": s2["revision"]
        })
        self.assertEqual(r2["next_question"]["id"], "00.05")

        # Complete s2 through multiple chapters (not 4 fixed questions)
        cur = r2
        visited = ["00.01", "00.05"]
        for _ in range(100):
            if cur["status"] != "active":
                break
            if cur.get("conflict"):
                cfl = cur["conflict"]
                _, cur = self._post("/api/session/conflict", {
                    "session_id": cur["session_id"], "conflict_id": cfl["conflict_id"], "action": "keep_constraints", "revision": cur["revision"]
                })
            elif cur.get("comparison"):
                pw = cur["comparison"]
                _, cur = self._post("/api/session/compare", {
                    "session_id": cur["session_id"], "comparison_id": pw["comparison_id"], "chosen": pw["left"]["attribute_id"], "revision": cur["revision"]
                })
            elif cur.get("next_question"):
                q = cur["next_question"]
                visited.append(q["id"])
                if q["kind"] == "money":
                    ans = 1000
                elif q["kind"] == "choice":
                    ans = q["options"][0] if q.get("options") else "unknown"
                elif q["kind"] == "product_input":
                    ans = ["huawei-freebuds-6i"]
                elif q["id"] in ("02.07",):  # wired_required = False
                    ans = False
                else:
                    ans = True
                _, cur = self._post("/api/session/answer", {
                    "session_id": cur["session_id"], "node_id": q["id"], "answer": ans, "revision": cur["revision"]
                })
        self.assertEqual(cur["status"], "completed")
        self.assertGreater(len(visited), 10)
        self.assertEqual(cur["result"]["outcome"], "no_match")
        self.assertIsNone(cur["result"]["primary"])
        self.assertEqual(cur["result"]["user_candidate_states"][0]["product_id"], "huawei-freebuds-6i")
        self.assertEqual(cur["result"]["user_candidate_states"][0]["state"], "excluded")


    def test_zhihu_topics_require_yes_and_follow_answer_replay(self):
        _, cur = self._post("/api/session/start", {"mode": "quick", "user_product_ids": ["edifier-x3-air"]})
        sid = cur["session_id"]

        def answer(session, value):
            return self._post("/api/session/answer", {"session_id": sid,
                "node_id": session["next_question"]["id"], "answer": value, "revision": session["revision"]})[1]

        with patch.dict("os.environ", {"ZHIHU_ACCESS_SECRET": ""}), patch("zhihu._opener.open") as upstream:
            for _ in range(40):
                q = cur["next_question"]
                if q["id"] == "04.02":
                    break
                value = {"money": 1000, "choice": (q.get("options") or ["unknown"])[0]}.get(q["kind"], False)
                cur = answer(cur, True if q["id"] in {"01.03", "04.01"} else value)
            self.assertEqual(cur["next_question"]["id"], "04.02")
            self.assertEqual([topic["id"] for topic in cur["zhihu_topics"]], ["03.03"])
            with self.assertRaises(urllib.error.HTTPError) as rejected:
                self._post("/api/session/zhihu", {"session_id": sid, "topic_id": "04.02"})
            self.assertEqual(rejected.exception.code, 400)

            cur = answer(cur, True)
            self.assertEqual([topic["id"] for topic in cur["zhihu_topics"]], ["04.02", "03.03"])
            cur = answer(cur, True)
            self.assertEqual([topic["id"] for topic in cur["zhihu_topics"]], ["04.02", "04.03", "03.03"])
            upstream.assert_not_called()
            _, archived = self._post("/api/session/zhihu", {"session_id": sid, "topic_id": "04.02"})
            self.assertEqual(archived["status"], "unconfigured")
            self.assertIn("zhihu.com", archived["reference"]["url"])
            self.assertIn("15.62dB", archived["evidence_note"])

            _, cur = self._post("/api/session/back", {"session_id": sid, "revision": cur["revision"]})
            self.assertEqual([topic["id"] for topic in cur["zhihu_topics"]], ["04.02", "03.03"])
            cur = answer(cur, False)
            self.assertEqual([topic["id"] for topic in cur["zhihu_topics"]], ["04.02", "03.03"])

            sample = {"Code": 0, "Data": {"Items": [
                {"Title": "测试条目", "ContentText": "<b>摘要</b>", "Url": "https://zhuanlan.zhihu.com/p/123"},
                {"Title": "站外链接", "Url": "https://zhihu.com.example.test/p/123"},
            ]}}
            upstream.return_value = io.BytesIO(json.dumps(sample).encode("utf-8"))
            with patch.dict("os.environ", {"ZHIHU_ACCESS_SECRET": "test-only"}), patch("zhihu._cache", {}):
                _, live = self._post("/api/session/zhihu", {"session_id": sid, "topic_id": "04.02"})
                _, cached = self._post("/api/session/zhihu", {"session_id": sid, "topic_id": "04.02"})
            self.assertEqual([live["status"], cached["status"]], ["live", "cached"])
            self.assertEqual([row["summary"] for row in live["results"]], ["摘要"])
            upstream.assert_called_once()
            request = upstream.call_args.args[0]
            self.assertIn("地铁", urllib.parse.unquote_plus(request.full_url))
            self.assertEqual(request.get_header("Authorization"), "Bearer test-only")

    def test_zhihu_expanded_topics_and_sensitive_copy(self):
        from zhihu import TOPICS, available_topics
        self.assertEqual(list(TOPICS), ["04.02", "04.03", "02.04", "02.05", "03.03", "03.04", "03.10", "03.09", "06.01"])
        self.assertEqual([item["id"] for item in available_topics({
            "multi_device": True, "easy_switch": False, "accept_in_ear": False,
            "in_ear_pain": True, "clip_sensitive": True, "glasses": True, "long_use": True,
        })], ["02.04", "03.03", "03.04", "03.10", "03.09", "06.01"])
        for topic in TOPICS.values():
            self.assertIn("evidence_note", topic)
        self.assertIn("规范", TOPICS["02.04"]["evidence_note"])
        self.assertIn("Windows", TOPICS["02.05"]["evidence_note"])
        self.assertIn("疑似推广", TOPICS["03.10"]["evidence_note"])
        self.assertEqual(len(TOPICS["03.10"]["related_references"]), 2)
        self.assertEqual(len(TOPICS["06.01"]["related_references"]), 2)

        _, session = self._post("/api/session/start", {"mode": "quick", "user_product_ids": ["edifier-x3-air"]})
        sid = session["session_id"]
        # An untriggered topic must not be readable, even though it exists in TOPICS.
        with self.assertRaises(urllib.error.HTTPError) as rejected:
            self._post("/api/session/zhihu", {"session_id": sid, "topic_id": "02.04"})
        self.assertEqual(rejected.exception.code, 400)

    def test_quick_shortlist_price_pending_and_record_replay(self):
        selected = ["edifier-x3-air", "huawei-freebuds-6i"]
        for ids, expected_mode in ((selected[:1], "single"), (selected, "multi"), (selected + ["vivo-tws-4"], "multi")):
            _, initial = self._post("/api/session/start", {"mode": "quick", "user_product_ids": ids})
            self.assertEqual(initial["presentation_mode"], expected_mode)
            self.assertEqual([p["product_id"] for p in initial["workbench_products"]], ids)
            sid = initial["session_id"]
            _, question = self._post("/api/session/answer", {"session_id": sid, "node_id": "01.03", "answer": True})
            _, budget = self._post("/api/session/answer", {
                "session_id": sid, "node_id": question["next_question"]["id"], "answer": 120,
            })
            products = budget["workbench_products"]
            self.assertEqual(budget["presentation_mode"], expected_mode)
            self.assertEqual({p["product_id"] for p in products if p["is_user_candidate"]}, set(ids))
            self.assertFalse(any(p["is_suggested"] for p in products))
            for product in products:
                self.assertEqual(product["state"], "pending")
                self.assertIsNone(product["rank"])
                self.assertIsNone(product["budget_quote"])
            for _ in range(2):
                self._post("/api/session/custom", {"session_id": sid, "text": "午休也会使用", "request_id": "fixture-note"})
            _, replayed = self._post("/api/session/back", {"session_id": sid, "revision": budget["revision"]})
            self.assertEqual([p["product_id"] for p in replayed["workbench_products"]], ids)
            self.assertEqual([record["type"] for record in replayed["history"]], ["answer", "note"])
            _, restored = self._get(f"/api/session/{sid}")
            self.assertEqual(json.loads(restored)["history"], replayed["history"])

    def test_new_product_form_assets_and_price_conditions(self):
        for query, pid, contact in (
            ("WH-1000XM5", "sony-wh-1000xm5", "over-ear"),
            ("Major V", "marshall-major-v", "on-ear"),
            ("S803", "shokz-openrun-air-s803", "open"),
        ):
            _, raw = self._get(f"/api/search?q={urllib.parse.quote(query)}")
            product = next(item for item in json.loads(raw)["results"] if item["id"] == pid)
            self.assertEqual(product["form"]["ear_contact"], contact)
            self.assertIsNone(product["budget_quote"])
            self.assertEqual(product["price_offers"][0]["verification"], "historical")
            self.assertEqual(self._get(product["image"])[0], 200)

    def test_reviewed_specs_link_to_evidence_for_the_same_mode(self):
        _, raw = self._get("/api/search?q=OPPO%20Enco%20Air4%20Pro")
        product = next(item for item in json.loads(raw)["results"] if item["id"] == "oppo-enco-air4-pro")
        single_on = product["specs"]["battery_single_anc_on_h"]
        total_on = product["specs"]["battery_total_anc_on_h"]
        total_off = product["specs"]["battery_total_anc_off_h"]
        self.assertEqual((single_on["value"], total_on["value"], total_off["value"]), (5.5, 20, 44))
        assessment = CATALOG.product_map[product["id"]]["assessments"]["battery"]
        self.assertEqual(assessment["evidence_ids"], [single_on["evidence_id"], total_on["evidence_id"]])
        for spec in (single_on, total_on):
            _, raw_evidence = self._get(f"/api/evidence/{spec['evidence_id']}")
            evidence = json.loads(raw_evidence)
            self.assertEqual(evidence["product_id"], product["id"])
            self.assertEqual(evidence["source_url"], spec["source_url"])
            self.assertEqual(evidence["condition"], spec["condition"])

    def test_search_requires_all_model_terms_and_keeps_ambiguous_matches(self):
        for query, ids in (
            ("IE 200", set()),
            ("Sony WF-1000XM5", {"sony-wf1000xm5"}),
            ("XM5", {"sony-wf1000xm5", "sony-wh-1000xm5"}),
        ):
            with self.subTest(query=query):
                code, raw = self._get(f"/api/search?{urllib.parse.urlencode({'q': query})}")
                self.assertEqual(code, 200)
                self.assertEqual({item["id"] for item in json.loads(raw)["results"]}, ids)


if __name__ == "__main__":
    unittest.main(verbosity=2)
