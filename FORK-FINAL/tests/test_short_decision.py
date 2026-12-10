from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from catalog import CatalogStore
from engine import DecisionEngine
from ranking import screen_product
from verification import PLAYBACK_BENCHMARK, price_review


class ShortDecisionTests(unittest.TestCase):
    def setUp(self):
        self.catalog = CatalogStore()
        self.engine = DecisionEngine(self.catalog)

    def decide(self, answers, ids=()):
        result = self.engine.start_session(user_product_ids=list(ids), flow="short-1")
        for answer in answers:
            result = self.engine.submit_answer(
                result["session_id"], result["next_question"]["id"], answer, revision=result["revision"],
            )
        return result

    def test_budget_and_comparison_conclusions(self):
        commute = self.decide(["commute", 500, "any_fit", "anc", "prefer_anc", "finish_short"])
        self.assertEqual(commute["status"], "completed")
        self.assertEqual(commute["progress"]["answered"], 6)
        self.assertEqual(commute["candidate_counts"]["eligible"], 0)
        self.assertIsNone(commute["result"]["primary"])
        self.assertEqual({card["product_id"] for card in commute["result"]["decision_details"]["cards"]} &
                         {"huawei-freebuds-6i", "vivo-tws-4"}, {"huawei-freebuds-6i", "vivo-tws-4"})

        ids = ["sony-wf1000xm5", "b-69c5ae49"]
        result = self.decide(["exercise", 1000, "any_fit", "comfort", "finish_short"], ids)
        self.assertEqual(result["progress"]["answered"], 5)
        self.assertIsNone(result["result"]["primary"])
        self.assertEqual([card["product_id"] for card in result["result"]["decision_details"]["cards"]], ids)
        prices = result["result"]["decision_details"]["cards"][1]["prices"]
        self.assertEqual([row["value"] for row in prices], [764.2, 999])
        self.assertTrue(all("youzan.com" in row["url"] for row in prices))
        self.assertIn("限时折扣", prices[0]["condition"])
        self.assertEqual(prices[1]["label"], "页面原价")
        back = self.engine.step_back(result["session_id"], result["revision"])
        self.assertEqual(back["next_question"]["id"], "s.review")
        self.assertEqual(back["progress"]["answered"], 4)

    def test_non_in_ear_strong_anc_keeps_claims_unverified(self):
        result = self.decide(["commute", 1500, "no_in_ear", "anc", "strong_anc", "finish_short"])
        self.assertEqual(result["progress"]["answered"], 6)
        self.assertIsNone(result["result"]["primary"])
        self.assertIn("非入耳强降噪", result["result"]["decision_details"]["title"])
        self.assertIn("excluded_form", result["candidate_counts"]["exclusion_reasons"])
        self.assertIn("no_listening_anc", result["candidate_counts"]["exclusion_reasons"])

    def test_explicit_device_follow_up_and_battery_mode(self):
        result = self.decide(["office", "no_budget", "any_fit", "connection"])
        self.assertEqual(result["next_question"]["id"], "s.device")
        result = self.engine.submit_answer(result["session_id"], "s.device", "phone_and_computer")
        self.assertGreater(result["candidate_counts"]["pending"], 0)
        self.assertEqual(result["next_question"]["id"], "s.review")

        ids = ["sony-wf1000xm5", "huawei-freebuds-6i"]
        for mode, expected in [("on", "eligible"), ("off", "pending")]:
            result = self.decide(["daily", "no_budget", "any_fit", "battery", {"hours": 8, "anc_mode": mode}, "finish_short"], ids)
            self.assertEqual(result["progress"]["answered"], 6)
            statuses = {row["product_id"]: row["state"] for row in result["result"]["user_candidate_states"]}
            self.assertEqual(statuses["sony-wf1000xm5"], expected)
            self.assertEqual(statuses["huawei-freebuds-6i"], "pending")

    def test_price_requires_explicit_conditions_and_seven_day_window(self):
        sample = self.catalog.product_map["sony-wf1000xm5"].copy()
        verified = {
            "date": "2026-12-03", "value": 450, "currency": "CNY", "market": "CN",
            "availability": "in_stock", "verification": "verified", "unconditional": True,
            "variant": "test variant", "url": "https://example.test/quote",
        }
        state = {"budget": {"max": 500}, "as_of": "2026-12-10"}
        for change, reason in [
            ({"date": "2026-12-02"}, "price_expired"),
            ({"promotion": "会员券"}, "price_conditional"),
            ({"unconditional": None}, "price_unknown"),
            ({"verification": "reference_only"}, "price_unknown"),
            ({"availability": "out_of_stock"}, "price_unknown"),
            ({"market": "HK"}, "price_unknown"),
            ({"date": "2026-12-11"}, "price_unknown"),
        ]:
            with self.subTest(change=change):
                sample["price_offers"] = [{**verified, **change}]
                self.assertEqual(screen_product(sample, state), ("pending", [reason]))
        sample["price_offers"] = [verified, {**verified, "value": 100, "promotion": "国补"}]
        self.assertEqual(price_review(sample, "2026-12-10")[0]["value"], 450)
        self.assertEqual(screen_product(sample, state), ("eligible", []))
        self.assertEqual(screen_product(sample, {**state, "budget": {"max": 449}}), ("excluded", ["over_budget:450>449"]))

    def test_same_mode_and_independent_benchmark_required(self):
        model = self.catalog.product_map["sony-wf1000xm5"].copy()
        constraints = {"minimum_continuous_hours": 8, "playback": {"benchmark": PLAYBACK_BENCHMARK, "anc_mode": "on"}}
        self.assertEqual(screen_product(model, {"constraints": constraints}), ("eligible", []))
        for reduction in [{"source_type": "official"}, {"anc_mode": "off"}, {"benchmark": "other"}]:
            model["playback_measurements"] = [{**model["playback_measurements"][0], **reduction}]
            self.assertEqual(screen_product(model, {"constraints": constraints}), ("pending", ["battery_single_unknown"]))

    def test_new_models_and_paired_reference_prices(self):
        new_ids = {row["id"] for row in self.catalog.extra_catalog["products"]}
        self.assertEqual(len(new_ids), 10)
        self.assertEqual(len(self.catalog.product_map), 79)
        for model_id in new_ids:
            model = self.catalog.product_map[model_id]
            self.assertEqual(self.catalog.search_products(model["name"])[0]["id"], model_id)
            self.assertTrue(model["identity_url"].startswith("https://"))
            self.assertTrue(model["evidence_ids"])
            prices = self.catalog.summarize_product(model)["display_prices"]
            self.assertGreaterEqual(len(prices), 1)
            self.assertLessEqual(len(prices), 2)
            self.assertEqual(len(prices), len({offer["value"] for offer in prices}))
            self.assertEqual(screen_product(model, {"budget": {"max": 5000}})[0], "pending")
        for model_id in ("sony-wf1000xm5", "b-69c5ae49", "huawei-freebuds-6i", "vivo-tws-4", "airpods-4", "sony-wh-1000xm5"):
            item = self.catalog.summarize_product(self.catalog.product_map[model_id])
            self.assertEqual(len(item["display_prices"]), 2)
            self.assertIsNone(item["budget_quote"])

    def test_replayed_inputs_and_catalogue_review_links(self):
        result = self.engine.start_session(flow="short-1")
        sid = result["session_id"]
        accepted = self.engine.submit_answer(sid, "s.scene", "daily", revision=0, idempotency_key="session-test")
        self.assertEqual(self.engine.submit_answer(sid, "s.scene", "daily", revision=0, idempotency_key="session-test"), accepted)
        with self.assertRaises(ValueError):
            self.engine.submit_answer(sid, "s.budget", float("inf"), revision=1)
        self.assertEqual(self.engine.get_session(sid)["revision"], 1)
        audit = self.catalog.decision_review
        self.assertEqual(audit["v1_direct_match_count"], 31)
        self.assertEqual(len([p for p in audit["products"].values() if p.get("price_audit")]), 6)
        self.assertTrue(all(row["id"] in self.catalog.product_map[row["product_id"]]["evidence_ids"]
                            for row in audit["evidence"]))

