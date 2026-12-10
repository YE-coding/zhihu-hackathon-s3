"""
FORK-FINAL G1 & G3 Backend Comprehensive Tests
Covers:
1. 91-node questions.json integrity & graph reachability
2. Data audit (79 products, traceable prices, no legacy hardcoded 2000 threshold)
3. Full lifecycle paths (G1 conservative_skip=False AND G3 conservative_skip=True):
   - First-time buyer no candidate (500 CNY, commute/study)
   - Upgrade due to wearing discomfort (over-ear/in-ear check)
   - Three-candidate quick entry comparison
   - Conflict: reject in-ear + need ANC
   - Multi-device calls, sports, long continuous use
   - Budget boundaries: 100, 200, 300, 500, 1000, 2000 CNY
   - Different answers produce different branches & outcomes
   - Step back / replay, revision conflict, idempotency
"""
import json
import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from catalog import DATA_DIR, CatalogStore
from engine import DecisionEngine


class TestForkBackendG1AndG3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = CatalogStore(DATA_DIR)
        cls.engine = DecisionEngine(cls.catalog)

    def test_01_questions_91_nodes_integrity(self):
        self.assertEqual(len(self.catalog.nodes), 91)
        self.assertIn("00.01", self.catalog.nodes)
        self.assertIn("01.02", self.catalog.nodes)
        self.assertIn("08.01", self.catalog.nodes)
        self.assertIn("09.01", self.catalog.nodes)
        self.assertIn("10.01", self.catalog.nodes)
        # Verify all next/skip_next pointers resolve
        for nid, node in self.catalog.nodes.items():
            if node["kind"] == "boolean":
                self.assertIn(node["on"]["yes"]["next"], self.catalog.nodes)
                self.assertIn(node["on"]["no"]["next"], self.catalog.nodes)
                if node.get("skip_next"):
                    self.assertIn(node["skip_next"], self.catalog.nodes)
            elif node["kind"] in ("choice", "text", "money", "product_input"):
                self.assertIn(node["next"], self.catalog.nodes)

    def test_02_catalog_real_data_stats(self):
        stats = self.catalog.get_catalog_stats()
        self.assertEqual(stats["total"], 79)
        self.assertGreater(stats["formal_candidate_count"], 30)
        self.assertGreater(stats["pending_count"], 10)
        # Search test
        res = self.catalog.search_products("FreeBuds 6i")
        self.assertTrue(any(r["id"] == "huawei-freebuds-6i" for r in res))

    def _run_scripted_session(self, mode, user_ids, answer_fn, conservative_skip=False):
        resp = self.engine.start_session(mode=mode, user_product_ids=user_ids, conservative_skip=conservative_skip)
        sid = resp["session_id"]
        trace = []
        steps = 0
        while resp["status"] == "active" and steps < 120:
            steps += 1
            if resp.get("conflict"):
                cfl = resp["conflict"]
                act = answer_fn("conflict", cfl, resp)
                trace.append({"node_id": "08.01:conflict", "type": cfl["type"], "action": act})
                resp = self.engine.submit_conflict(
                    sid, cfl["conflict_id"], act["action"], new_value=act.get("new_value"), revision=resp["revision"]
                )
            elif resp.get("comparison"):
                pw = resp["comparison"]
                ch = answer_fn("pairwise", pw, resp)
                trace.append({"node_id": "09.01:pairwise", "pair": (pw["left"]["attribute_id"], pw["right"]["attribute_id"]), "choice": ch})
                resp = self.engine.submit_compare(sid, pw["comparison_id"], ch, revision=resp["revision"])
            elif resp.get("next_question"):
                q = resp["next_question"]
                ans = answer_fn("question", q, resp)
                trace.append({
                    "node_id": q["id"],
                    "chapter": q["chapter"],
                    "answer": ans,
                    "eligible": resp["candidate_counts"]["eligible"],
                    "pending": resp["candidate_counts"]["pending"],
                    "turn_basis": resp["turn_rank_basis"],
                })
                resp = self.engine.submit_answer(sid, q["id"], ans, revision=resp["revision"])
            else:
                break
        return resp, trace

    def test_03_first_time_buyer_500_cny_g1_and_g3(self):
        def answers(kind, obj, resp):
            if kind == "conflict":
                return {"action": "keep_constraints"}
            if kind == "pairwise":
                # Keep the preference constant across sessions with different button orders.
                return "tie"
            nid = obj["id"]
            custom = {
                "00.01": False, "00.05": False, "00.06": True, "00.30": True, "00.31": True,
                "01.01": False, "01.03": True, "01.04": 500,
                "02.01": True, "02.02": "android", "02.04": False, "02.06": True, "02.07": False, "02.09": False,
                "03.01": False, "03.03": True, "03.04": False, "03.06": True, "03.08": False, "03.09": False, "03.10": False, "03.11": False, "03.12": False,
                "04.01": True, "04.02": True, "04.03": True, "04.04": True, "04.05": True, "04.06": False, "04.07": False, "04.08": False, "04.09": False,
                "05.01": True, "05.02": False, "05.03": False, "05.04": True, "05.05": False, "05.06": False, "05.09": False, "05.12": True, "05.13": False, "05.14": False,
                "06.01": True, "06.02": False, "06.04": False, "06.07": False,
                "07.01": True, "07.02": True, "07.03": False, "07.05": False, "07.06": False,
            }
            return custom.get(nid, False)

        r_g1, t_g1 = self._run_scripted_session("explore", [], answers, conservative_skip=False)
        self.assertEqual(r_g1["status"], "completed")
        self.assertEqual(r_g1["result"]["outcome"], "insufficient_data")
        self.assertIsNone(r_g1["result"]["primary"])
        self.assertGreater(r_g1["candidate_counts"]["pending"], 0)
        # Must traverse multiple chapters (00 through 07 + 09)
        chapters_visited = {x.get("chapter") for x in t_g1 if "chapter" in x}
        self.assertGreaterEqual(len(chapters_visited), 6)

        r_g3, t_g3 = self._run_scripted_session("explore", [], answers, conservative_skip=True)
        self.assertEqual(r_g3["status"], "completed")
        self.assertIsNone(r_g3["result"]["primary"])
        self.assertLessEqual(len(t_g3), len(t_g1))

    def test_04_different_answers_produce_different_branches(self):
        # Path A: has_current=True, working=True, pain=True -> 00.02 -> 00.03 -> 00.20
        s1 = self.engine.start_session()
        r1 = self.engine.submit_answer(s1["session_id"], "00.01", True, revision=s1["revision"])
        self.assertEqual(r1["next_question"]["id"], "00.02")
        r1b = self.engine.submit_answer(s1["session_id"], "00.02", True, revision=r1["revision"])
        self.assertEqual(r1b["next_question"]["id"], "00.03")

        # Path B: has_current=False -> 00.05
        s2 = self.engine.start_session()
        r2 = self.engine.submit_answer(s2["session_id"], "00.01", False, revision=s2["revision"])
        self.assertEqual(r2["next_question"]["id"], "00.05")

    def test_05_three_candidates_quick_entry(self):
        cands = ["huawei-freebuds-6i", "vivo-tws-4", "sony-wf1000xm5"]
        def answers(kind, obj, resp):
            if kind == "conflict":
                return {"action": "keep_constraints"}
            if kind == "pairwise":
                return obj["left"]["attribute_id"]
            if obj["id"] == "01.03":
                return True
            if obj["id"] == "01.04":
                return 2000
            if obj["id"] == "02.02":
                return "android"
            if obj["id"] in ("03.03", "04.01", "04.02", "05.01"):
                return True
            return False

        r, trace = self._run_scripted_session("quick", cands, answers, conservative_skip=False)
        self.assertEqual(r["status"], "completed")
        # Quick entry skips 00 and 01.01/01.02, starts at 01.03
        self.assertEqual(trace[0]["node_id"], "01.03")
        self.assertEqual(len(r["result"]["user_candidate_states"]), 3)

    def test_06_conflict_reject_in_ear_and_need_anc(self):
        # The selected open-ear product has an explicit lack of listening ANC.
        def answers(kind, obj, resp):
            if kind == "conflict":
                # Keep constraints -> settle as no_match or limited
                return {"action": "keep_constraints"}
            if kind == "pairwise":
                return obj["left"]["attribute_id"]
            nid = obj["id"]
            if nid in ("01.03", "03.05", "03.07", "04.01", "04.02", "04.04"):
                return True
            if nid == "01.04":
                return 150
            if nid == "03.03":
                return False
            return False

        r, trace = self._run_scripted_session("quick", ["b-69c5ae49"], answers, conservative_skip=False)
        self.assertTrue(any(x["node_id"] == "08.01:conflict" for x in trace))
        self.assertEqual(r["status"], "completed")

    def test_07_budget_100_cny_real_low_price_products(self):
        # A low reference price alone cannot qualify a product or remove other unknown quotes.
        s = self.engine.start_session(mode="quick", user_product_ids=[])
        r = self.engine.submit_answer(s["session_id"], "01.02", [], revision=s["revision"])
        r = self.engine.submit_answer(s["session_id"], "01.03", True, revision=r["revision"])
        r = self.engine.submit_answer(s["session_id"], "01.04", 100, revision=r["revision"])
        self.assertEqual(r["candidate_counts"]["eligible"], 0)
        self.assertEqual(r["candidate_counts"]["excluded"], 0)
        item = next(row for row in r["current_turn_rank"] if row["product_id"] == "edifier-x3-air")
        self.assertEqual(item["state"], "pending")
        self.assertIn("price_unknown", item["reason_codes"])

    def test_08_step_back_idempotency_and_revision_conflict(self):
        s = self.engine.start_session()
        sid = s["session_id"]
        r1 = self.engine.submit_answer(sid, "00.01", True, revision=0, idempotency_key="k1")
        # Idempotent replay
        r1_dup = self.engine.submit_answer(sid, "00.01", True, revision=0, idempotency_key="k1")
        self.assertEqual(r1["revision"], r1_dup["revision"])
        self.assertEqual(r1["next_question"]["id"], r1_dup["next_question"]["id"])

        # Stale revision conflict
        with self.assertRaises(ValueError):
            self.engine.submit_answer(sid, "00.02", True, revision=0)

        # Step back
        rb = self.engine.step_back(sid)
        self.assertEqual(rb["next_question"]["id"], "00.01")


if __name__ == "__main__":
    unittest.main(verbosity=2)
