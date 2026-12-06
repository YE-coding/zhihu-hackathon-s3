"""
FORK-FINAL Conflict Detection, Pairwise Preference Comparison, and Final Settlement Engine
Implements:
- 08.01 / runtime substantial conflict detection & resolution
- 09.01 neutral pairwise preference comparison (with transitivity & cycle handling)
- 10.01 final settlement (buy / switch / conditional / no_match / insufficient_data / defer / no_purchase)
"""
import random
from typing import Any, Dict, List, Optional, Tuple
from catalog import ATTR_TO_GROUP, CORE_GROUPS, GROUP_LABELS
from ranking import compute_group_weights, score_products_with_weights


def detect_conflict(screened: Dict[str, Any], state: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Detect substantial conflicts only (V4 5.6):
    1. Hard constraints yield 0 eligible AND 0 pending products (no_match under current hard constraints).
    2. Substantial requirement vs hard constraint conflict (e.g., exclude_in_ear=True + strong ANC demand with 0 eligible ANC products).
    Never triggers on unknown price, small catalog, or normal rank changes.
    """
    counts = screened["counts"]
    constraints = state.get("constraints", {})
    signals = state.get("preferences", {}).get("signals", {})
    resolved_keys = {c.get("dedup_key") for c in state.get("conflicts", {}).get("resolved", [])}

    budget_max = state.get("budget", {}).get("max")
    excl_in_ear = constraints.get("exclude_in_ear")
    req_iface = constraints.get("required_interface")

    # Case 1: Hard constraints yield zero eligible and zero pending products
    if counts["eligible"] == 0 and counts["pending"] == 0 and counts["total"] > 0:
        conflicting_fields = []
        if budget_max is not None:
            conflicting_fields.append("budget.max")
        if excl_in_ear is True:
            conflicting_fields.append("constraints.exclude_in_ear")
        if req_iface and req_iface not in ("unknown", "other"):
            conflicting_fields.append("constraints.required_interface")
        if constraints.get("minimum_continuous_hours") is not None:
            conflicting_fields.append("constraints.minimum_continuous_hours")

        dedup_key = f"empty_pool:{','.join(sorted(conflicting_fields))}:{budget_max}:{excl_in_ear}:{req_iface}"
        if dedup_key not in resolved_keys and conflicting_fields:
            return {
                "conflict_id": f"cfl_{len(resolved_keys) + 1}",
                "dedup_key": dedup_key,
                "type": "hard_constraint_empty",
                "conflicting_fields": conflicting_fields,
                "product_ids": [],
                "evidence_ids": [],
                "neutral_explanation": "当前硬性条件筛除了本轮比较中的全部候选。" if state["candidate"]["user_ids"] else
                    "当前已确认的硬性条件组合（如预算上限、拒绝形态或必需接口）在现有商品库中筛除了全部商品。",
                "allowed_actions": [
                    {"action": "keep_constraints", "label": "维持当前硬性条件（直接进入结论说明）"},
                    {"action": "relax_budget", "label": "调整预算上限"} if budget_max is not None else None,
                    {"action": "relax_in_ear", "label": "放宽入耳式限制"} if excl_in_ear is True else None,
                    {"action": "relax_interface", "label": "取消必需有线接口限制"} if req_iface else None,
                ],
            }

    # Case 2: Exclude in-ear + strong ANC demand (signals.anc >= 2) but 0 eligible products with ANC
    if excl_in_ear is True and float(signals.get("anc", 0)) >= 2.0:
        has_anc_eligible = any(
            item["product"].get("features", {}).get("anc") is True
            for item in (screened["eligible"] + screened["pending"])
        )
        dedup_key = f"anc_vs_non_in_ear:{budget_max}"
        if not has_anc_eligible and dedup_key not in resolved_keys:
            return {
                "conflict_id": f"cfl_{len(resolved_keys) + 1}",
                "dedup_key": dedup_key,
                "type": "requirement_constraint_tension",
                "conflicting_fields": ["constraints.exclude_in_ear", "preferences.signals.anc"],
                "product_ids": [],
                "evidence_ids": ["k-seal-low-frequency", "k-anc-db"],
                "neutral_explanation": "你完全排除了入耳式耳机，同时有明显的主动降噪需求；在当前筛选范围内没有同时满足两者的非入耳降噪商品。",
                "allowed_actions": [
                    {"action": "keep_constraints", "label": "保留非入耳硬性限制（接受降噪能力受限）"},
                    {"action": "relax_in_ear", "label": "允许尝试入耳式以获得主动降噪"},
                ],
            }

    return None


def _clean_conflict(cfl: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not cfl:
        return None
    out = dict(cfl)
    out["allowed_actions"] = [a for a in out.get("allowed_actions", []) if a is not None]
    return out


def select_pairwise_groups(state: Dict[str, Any], screened: Dict[str, Any], max_groups: int = 4) -> List[str]:
    """
    Select 3-4 active core groups with actual demand signals and product differentiation.
    """
    signals = state.get("preferences", {}).get("signals", {})
    active = [(g, float(signals.get(g, 0.0))) for g in CORE_GROUPS if float(signals.get(g, 0.0)) > 0]
    active.sort(key=lambda x: (-x[1], x[0]))

    pool = [item["product"] for item in (screened["eligible"] + screened["pending"])]
    differentiated: List[str] = []
    for g, _ in active:
        if len(pool) >= 2:
            vals = set()
            for p in pool:
                u = p.get("assessments", {}).get(g, {}).get("utility")
                vals.add(round(u, 2) if u is not None else None)
            if len(vals) >= 2:
                differentiated.append(g)
        else:
            differentiated.append(g)
        if len(differentiated) >= max_groups:
            break

    if len(differentiated) < 2:
        differentiated = [g for g, _ in active[:max_groups]]
    return differentiated


def next_pairwise_comparison(state: Dict[str, Any], screened: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Generate next neutral pairwise comparison among selected groups (n <= 4, max 6 pairs).
    Uses transitivity of strict preferences to reduce unnecessary questions; detects cycles.
    """
    groups = select_pairwise_groups(state, screened, max_groups=4)
    if len(groups) < 2:
        return None

    history = state.get("preferences", {}).get("pairwise", [])
    compared_pairs = set()
    # Directed graph of strict wins: wins[a] contains b if a > b
    wins: Dict[str, set] = {g: set() for g in groups}

    for rec in history:
        a, b, choice = rec.get("a"), rec.get("b"), rec.get("choice")
        if a in groups and b in groups:
            compared_pairs.add(tuple(sorted((a, b))))
            if choice == a:
                wins[a].add(b)
            elif choice == b:
                wins[b].add(a)

    # Transitive closure for strict preferences (if no cycle)
    def reachable(src: str, dst: str) -> bool:
        visited = set()
        stack = [src]
        while stack:
            cur = stack.pop()
            if cur == dst:
                return True
            if cur in visited:
                continue
            visited.add(cur)
            stack.extend(wins.get(cur, set()))
        return False

    for i in range(len(groups)):
        for j in range(i + 1, len(groups)):
            g1, g2 = groups[i], groups[j]
            pair_key = tuple(sorted((g1, g2)))
            if pair_key in compared_pairs:
                continue
            # Check transitivity (only skip if strictly ordered without cycle)
            g1_gt_g2 = reachable(g1, g2)
            g2_gt_g1 = reachable(g2, g1)
            if g1_gt_g2 and not g2_gt_g1:
                continue
            if g2_gt_g1 and not g1_gt_g2:
                continue

            # Deterministic-per-pair randomized left/right order
            pair_seed = f"{state.get('session_id', '')}:{pair_key[0]}:{pair_key[1]}"
            rng = random.Random(pair_seed)
            left, right = (g1, g2) if rng.random() < 0.5 else (g2, g1)
            return {
                "comparison_id": f"pw_{left}_vs_{right}",
                "kind": "pairwise",
                "prompt": "对你而言，以下两项在实际使用中哪一项更重要？",
                "left": {"attribute_id": left, "label": GROUP_LABELS.get(left, left)},
                "right": {"attribute_id": right, "label": GROUP_LABELS.get(right, right)},
                "allow_tie": True,
                "allow_skip": True,
            }

    return None


def compute_pairwise_weights(groups: List[str], history: List[Dict[str, Any]]) -> Dict[str, float]:
    """
    Compute rank-sum weights: (n - rank + 1) / (n*(n+1)/2), averaging ties.
    Skips are not counted as ties or wins.
    """
    n = len(groups)
    if n == 0:
        return {}
    scores = {g: 0.0 for g in groups}
    participated = {g: 0 for g in groups}
    for rec in history:
        a, b, choice = rec.get("a"), rec.get("b"), rec.get("choice")
        if a not in groups or b not in groups:
            continue
        if choice == "skip":
            continue
        participated[a] += 1
        participated[b] += 1
        if choice == "tie":
            scores[a] += 0.5
            scores[b] += 0.5
        elif choice == a:
            scores[a] += 1.0
        elif choice == b:
            scores[b] += 1.0

    win_rates = {
        g: (scores[g] / participated[g]) if participated[g] > 0 else 0.5
        for g in groups
    }
    # Sort by win rate desc
    sorted_groups = sorted(groups, key=lambda g: (-round(win_rates[g], 4), g))
    denom = n * (n + 1) / 2.0
    rank_weights = [(n - idx) / denom for idx in range(n)]

    # Average rank weights for ties
    out: Dict[str, float] = {}
    i = 0
    while i < n:
        j = i + 1
        while j < n and round(win_rates[sorted_groups[j]], 4) == round(win_rates[sorted_groups[i]], 4):
            j += 1
        avg_w = sum(rank_weights[i:j]) / (j - i)
        for k in range(i, j):
            out[sorted_groups[k]] = round(avg_w, 4)
        i = j
    return out


def settle_final_result(
    state: Dict[str, Any],
    screened: Dict[str, Any],
    products: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[str, float]]:
    """
    Execute 10.01 final settlement by scoring the current comparison scope.
    """
    final_weights = compute_group_weights(state, use_pairwise=True)
    eligible_ranked = score_products_with_weights(screened["eligible"], final_weights, state)
    pending_ranked = score_products_with_weights(screened["pending"], final_weights, state)
    all_valid_ranked = eligible_ranked + pending_ranked

    user_ids = state.get("candidate", {}).get("user_ids", [])
    budget_max = state.get("budget", {}).get("max")
    motivation = state.get("motivation", {}).get("primary")
    facts = state.get("facts", {})

    # User candidate traceability
    user_cand_states = []
    excluded_map = {x["product"]["id"]: x["reasons"] for x in screened["excluded"]}
    ranked_map = {r["product_id"]: r for r in all_valid_ranked}
    for uid in user_ids:
        if uid in ranked_map:
            r = ranked_map[uid]
            user_cand_states.append({
                "product_id": uid,
                "name": r["name"],
                "state": r["state"],
                "rank": r["rank"],
                "reasons": r["reason_codes"],
            })
        elif uid in excluded_map:
            prod = next((p for p in products if p["id"] == uid), None)
            user_cand_states.append({
                "product_id": uid,
                "name": prod["name"] if prod else uid,
                "state": "excluded",
                "rank": None,
                "reasons": excluded_map[uid],
            })

    # Determine outcome status
    if len(eligible_ranked) == 0 and len(pending_ranked) == 0:
        outcome = "no_match"
        primary = None
        scope = "本次选款" if user_ids else f"已覆盖的 {screened['counts']['total']} 款耳机"
        summary = f"{scope}中没有符合当前硬性条件的商品。"
        next_step = "可查看下方排除原因，并考虑放宽预算上限、形态限制或接口要求后重新评估。"
    elif len(eligible_ranked) == 0 and len(pending_ranked) > 0:
        outcome = "insufficient_data"
        primary = pending_ranked[0]
        summary = "当前候选均存在关键参数或价格/兼容性待核实项，暂无足够依据给出无条件主推荐。"
        next_step = "以下列出待核实候选及其缺失字段，补充核验后可得出确定结论。"
    elif motivation == "desire" and facts.get("has_current") is True and facts.get("old_working") is True and facts.get("old_pain") is False and facts.get("new_use") is False and len(user_ids) == 0:
        outcome = "defer"
        primary = None
        summary = "你目前的耳机仍可正常使用且无明显痛点或新增场景需求，暂缓购买是更稳妥的选择。"
        next_step = "若后续出现明确新场景或现有耳机性能不足，可随时重新开启评估。"
    else:
        top = eligible_ranked[0]
        # Check evidence sufficiency & overlap
        top_cov = top.get("coverage", 0.0)
        if top_cov < 0.45:
            outcome = "conditional"
            primary = top
            summary = f"初步倾向推荐 {top['name']}，但当前部分需求维度证据覆盖不足（覆盖度 {int(top_cov*100)}%），属于条件性建议。"
            next_step = "建议结合下方缺失证据与备选差异做进一步确认。"
        else:
            if user_ids and top["product_id"] not in user_ids:
                outcome = "switch"
                summary = f"相比初始候选，系统根据你的实际需求与硬性条件发现更匹配的方案：{top['name']}。"
            else:
                outcome = "buy"
                summary = f"结合你的预算与核心使用需求，当前最匹配的主推荐为：{top['name']}。"
            primary = top
            next_step = "可查看主推荐的匹配依据、已知不足，以及所有有效备选的未选理由。"

    # Build alternatives with explicit non-selection reasons
    alternatives = []
    for idx, item in enumerate(eligible_ranked):
        if primary and item["product_id"] == primary["product_id"]:
            continue
        non_sel = []
        if primary:
            diff_lo = round(primary["score_range"][0] - item["score_range"][0], 1)
            if diff_lo > 0:
                non_sel.append(f"综合保守下界低于主推荐 {diff_lo} 分")
            elif diff_lo == 0:
                non_sel.append("综合匹配区间与主推荐接近，因稳定排序次序作为备选")
        if item["coverage"] < 0.7:
            non_sel.append(f"部分维度证据覆盖度较低（{int(item['coverage']*100)}%）")
        if not non_sel:
            non_sel.append("可作为同价位或相近取向的备选对比")
        alt_copy = dict(item)
        alt_copy["non_selection_reasons"] = non_sel
        alternatives.append(alt_copy)

    excluded_list = [
        {
            "product_id": x["product"]["id"],
            "name": x["product"]["name"],
            "ref_price": x["product"]["ref_price"],
            "reasons": x["reasons"],
        }
        for x in screened["excluded"][:30]
    ]

    result = {
        "outcome": outcome,
        "summary": summary,
        "next_step": next_step,
        "primary": primary,
        "alternatives": alternatives,
        "pending_candidates": pending_ranked,
        "excluded_candidates": excluded_list,
        "user_candidate_states": user_cand_states,
        "final_weights": final_weights,
        "weight_note": "权重为基于你有效回答与偏好比较的工程估算，非精确心理测量。",
        "comparison_scope": {
            "catalog_total": screened["counts"]["total"],
            "eligible_count": screened["counts"]["eligible"],
            "pending_count": screened["counts"]["pending"],
            "excluded_count": screened["counts"]["excluded"],
            "budget_max": budget_max,
            "price_disclaimer": "价格均为历史参考快照（reference_only），不保证全网最低价或当前实时有货。",
        },
    }
    return result, all_valid_ranked, final_weights
