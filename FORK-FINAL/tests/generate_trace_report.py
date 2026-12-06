"""
Generates detailed unoptimized (G1) vs optimized (G3) node trace logs for key scenarios
required by V4 Section 11:
1. First-time buyer no candidate (500 CNY, commute/study)
2. Upgrade due to wearing discomfort
3. Three-candidate comparison
4. Reject in-ear + need ANC (conflict)
5. Calls + sports + multi-device + long continuous use
"""
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from catalog import DATA_DIR, CatalogStore
from engine import DecisionEngine

catalog = CatalogStore(DATA_DIR)
engine = DecisionEngine(catalog)


def run_trace(name, mode, user_ids, ans_map, conservative_skip):
    resp = engine.start_session(mode=mode, user_product_ids=user_ids, conservative_skip=conservative_skip)
    sid = resp["session_id"]
    logs = []
    while resp["status"] == "active" and len(logs) < 120:
        if resp.get("conflict"):
            cfl = resp["conflict"]
            act = ans_map.get("conflict_action", "keep_constraints")
            logs.append({"step": len(logs) + 1, "node": "08.01:conflict", "type": cfl["type"], "action": act})
            resp = engine.submit_conflict(sid, cfl["conflict_id"], act, revision=resp["revision"])
        elif resp.get("comparison"):
            pw = resp["comparison"]
            # Deterministic attribute preference (independent of randomized left/right UI placement)
            pref_order = ["anc", "comfort", "microphone", "battery", "stability", "sound", "design", "connection", "awareness", "latency"]
            l_id = pw["left"]["attribute_id"]
            r_id = pw["right"]["attribute_id"]
            l_idx = pref_order.index(l_id) if l_id in pref_order else 99
            r_idx = pref_order.index(r_id) if r_id in pref_order else 99
            ch = l_id if l_idx <= r_idx else r_id
            logs.append({"step": len(logs) + 1, "node": "09.01:pairwise", "pair": f"{pw['left']['label']} vs {pw['right']['label']}", "choice": ch})
            resp = engine.submit_compare(sid, pw["comparison_id"], ch, revision=resp["revision"])
        elif resp.get("next_question"):
            q = resp["next_question"]
            ans = ans_map.get(q["id"], False)
            if callable(ans):
                ans = ans(q)
            prev_skipped = resp["progress"].get("skipped_details", [])
            resp = engine.submit_answer(sid, q["id"], ans, revision=resp["revision"])
            logs.append({
                "step": len(logs) + 1,
                "node": q["id"],
                "chapter": q["chapter"],
                "question": q["question"],
                "answer": ans,
                "skipped_before": prev_skipped,
                "eligible": resp["candidate_counts"]["eligible"],
                "pending": resp["candidate_counts"]["pending"],
                "excluded": resp["candidate_counts"]["excluded"],
                "turn_basis": resp["turn_rank_basis"],
                "top3": [r["product_id"] for r in resp["current_turn_rank"][:3]],
            })
        else:
            break
    return {
        "scenario": name,
        "conservative_skip": conservative_skip,
        "steps_count": len(logs),
        "outcome": resp["result"]["outcome"] if resp.get("result") else None,
        "primary": resp["result"]["primary"]["product_id"] if resp.get("result") and resp["result"].get("primary") else None,
        "final_weights": resp["result"]["final_weights"] if resp.get("result") else {},
        "trace": logs,
    }


scenarios = [
    (
        "1_first_buy_500_commute_study",
        "explore",
        [],
        {
            "00.01": False, "00.05": False, "00.06": True, "00.30": True, "00.31": True,
            "01.01": False, "01.03": True, "01.04": 500,
            "02.01": True, "02.02": "android", "02.06": True,
            "03.03": True, "03.06": True,
            "04.01": True, "04.02": True, "04.03": True, "04.04": True,
            "05.01": True, "05.04": True, "06.01": True, "07.01": True, "07.02": True,
        },
    ),
    (
        "2_upgrade_wearing_discomfort",
        "explore",
        [],
        {
            "00.01": True, "00.02": True, "00.03": True, "00.20": True, "00.21": True, "00.12": "入耳久戴胀痛",
            "01.01": False, "01.03": True, "01.04": 1000,
            "02.01": True, "02.02": "ios", "02.06": True,
            "03.01": True, "03.02": "open_hook", "03.03": False, "03.05": True, "03.08": True,
        },
    ),
    (
        "3_three_candidates_compare",
        "quick",
        ["huawei-freebuds-6i", "vivo-tws-4", "sony-wf1000xm5"],
        {
            "01.03": True, "01.04": 2000, "02.01": True, "02.02": "android", "02.06": True,
            "03.03": True, "04.01": True, "04.02": True, "05.01": True,
        },
    ),
    (
        "4_reject_in_ear_and_need_anc_conflict",
        "explore",
        [],
        {
            "00.01": False, "01.03": True, "01.04": 150, "02.01": True, "02.02": "android",
            "03.03": False, "03.05": True, "03.07": True, "04.01": True, "04.02": True, "04.04": True,
            "conflict_action": "keep_constraints",
        },
    ),
    (
        "5_calls_sports_multidevice_long_use",
        "explore",
        [],
        {
            "00.01": False, "01.03": True, "01.04": 1200,
            "02.01": True, "02.02": "android", "02.04": True, "02.05": True, "02.06": True,
            "03.03": True, "05.06": True, "05.07": True, "05.08": True,
            "05.14": True, "05.15": True, "05.16": True, "05.17": True,
            "06.01": True, "06.02": True, "06.03": True,
        },
    ),
]

report = []
for name, mode, uids, amap in scenarios:
    r_g1 = run_trace(name, mode, uids, amap, conservative_skip=False)
    r_g3 = run_trace(name, mode, uids, amap, conservative_skip=True)
    report.append({"unoptimized_G1": r_g1, "optimized_G3": r_g3})
    print(f"[{name}] G1 steps={r_g1['steps_count']} outcome={r_g1['outcome']} primary={r_g1['primary']} | G3 steps={r_g3['steps_count']} outcome={r_g3['outcome']} primary={r_g3['primary']}")

out_path = Path(__file__).resolve().parent.parent / "docs" / "trace_verification_report.json"
out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("Saved trace report to", out_path)
