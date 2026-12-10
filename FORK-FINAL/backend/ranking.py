"""
FORK-FINAL Screening & Ranking Engine
Implements:
1. Full market pool hard-constraint screening (eligible / excluded / pending)
2. Turn-level local ranking (current_turn_rank) based on current node's attributes & answer
3. Stage-level cumulative weighted ranking (stage_rank) on chapter completion
4. Final ranking (final_rank) with pairwise preference weights and uncertainty intervals
"""
from typing import Any, Dict, List, Optional, Tuple
from catalog import ATTR_TO_GROUP, CORE_GROUPS, GROUP_LABELS
from verification import continuous_measurement, price_review


# Chapter -> Frontend Stage Mapping (V4 Section 3)
CHAPTER_TO_STAGE: Dict[str, str] = {
    "00": "现状",
    "01": "现状",
    "02": "使用探索",
    "03": "使用探索",
    "04": "使用探索",
    "05": "使用探索",
    "06": "使用探索",
    "07": "使用探索",
    "08": "痛点与取舍",
    "09": "痛点与取舍",
    "10": "结论",
}

STAGE_CHAPTERS = {"02", "03", "04", "05", "06", "07", "08", "09"}


def map_form_preference_to_ear_contact(pref_form: Optional[str]) -> Optional[str]:
    mapping = {
        "in_ear": "in-ear",
        "semi_in_ear": "half-in-ear",
        "open_hook": "open",
        "ear_clip": "clip",
        "over_ear": "over-ear",
        "on_ear": "on-ear",
        "bone_conduction": "bone",
    }
    return mapping.get(pref_form) if pref_form else None


def screen_product(product: Dict[str, Any], state: Dict[str, Any]) -> Tuple[str, List[str]]:
    """
    Screen a single product against all active hard constraints in state.
    Returns (screen_state: 'eligible'|'excluded'|'pending', reason_codes: list[str]).
    Never treats unknown price/compatibility/specs as satisfied or zero.
    """
    reasons: List[str] = []
    pending_reasons: List[str] = []

    budget_max = state.get("budget", {}).get("max")
    constraints = state.get("constraints", {})
    exclude_in_ear = constraints.get("exclude_in_ear")
    exclude_over_ear = constraints.get("exclude_over_ear")
    req_iface = constraints.get("required_interface")
    min_hours = constraints.get("minimum_continuous_hours")

    # 1. Budget check
    if budget_max is not None:
        quote, missing_quote = price_review(product, state.get("as_of"))
        if quote is None:
            pending_reasons.append(missing_quote)
        elif quote["value"] > budget_max:
            reasons.append(f"over_budget:{quote['value']:g}>{budget_max:g}")

    # 2. Form hard exclusions
    ear_contact = product.get("form", {}).get("ear_contact")
    if exclude_in_ear is True:
        if ear_contact == "in-ear":
            reasons.append("excluded_form:in-ear")
        elif not ear_contact or ear_contact == "unknown":
            pending_reasons.append("form_unknown")

    if exclude_over_ear is True:
        if ear_contact in ("over-ear", "on-ear"):
            reasons.append("excluded_form:over-ear")

    # 3. Required wired interface
    if req_iface and req_iface not in ("unknown", "other", None):
        ifaces = [str(x).lower() for x in product.get("connection", {}).get("interfaces", [])]
        conn_type = product.get("connection", {}).get("type")
        if conn_type == "wireless" and req_iface.lower() not in ifaces:
            reasons.append(f"missing_required_interface:{req_iface}")
        elif not ifaces:
            pending_reasons.append(f"interface_unknown:{req_iface}")

    # 4. Minimum continuous hours (if confirmed hard constraint)
    if min_hours is not None:
        measurement = continuous_measurement(product, constraints.get("playback"))
        if measurement is None:
            pending_reasons.append("battery_single_unknown")
        elif measurement["hours"] < float(min_hours):
            reasons.append(f"below_min_hours:{measurement['hours']}<{min_hours}")

    if constraints.get("strong_anc"):
        features = product.get("features", {})
        anc_review = product.get("anc_review") or {}
        if features.get("anc_status") == "known" and features.get("anc") is False:
            reasons.append("no_listening_anc")
        elif not anc_review.get("verified_strong"):
            pending_reasons.append("strong_anc_unverified")

    if constraints.get("require_multipoint"):
        multipoint = product.get("multipoint_review") or {}
        if multipoint.get("supports_simultaneous") is False:
            reasons.append("no_multipoint")
        elif not multipoint.get("verified_pair"):
            pending_reasons.append("multipoint_unverified")

    # 5. Primary device compatibility check (only exclude on explicit incompatibility)
    primary_dev = state.get("devices", {}).get("primary")
    if primary_dev in ("ios", "android"):
        basic = product.get("compatibility", {}).get("basic", {})
        dev_st = basic.get(primary_dev)
        if dev_st == "incompatible":
            reasons.append(f"incompatible:{primary_dev}")
        elif dev_st in (None, "unknown") and product.get("pool") == "pending":
            pending_reasons.append(f"compat_unknown:{primary_dev}")

    if reasons:
        return "excluded", reasons

    # Product pool pending (P0 incomplete) or pending_reasons -> pending
    if product.get("pool") != "candidate" or pending_reasons:
        if product.get("pool") != "candidate" and "p0_incomplete" not in pending_reasons:
            pending_reasons.append("p0_incomplete")
        return "pending", pending_reasons

    return "eligible", []


def screen_all_products(products: List[Dict[str, Any]], state: Dict[str, Any]) -> Dict[str, Any]:
    eligible: List[Dict[str, Any]] = []
    pending: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    excl_reason_dist: Dict[str, int] = {}

    manual_excluded = set(state.get("candidate", {}).get("manual_excluded_ids", []))

    for p in products:
        if p["id"] in manual_excluded:
            excluded.append({"product": p, "state": "excluded", "reasons": ["manual_excluded"]})
            excl_reason_dist["manual_excluded"] = excl_reason_dist.get("manual_excluded", 0) + 1
            continue
        st, rcodes = screen_product(p, state)
        if st == "eligible":
            eligible.append({"product": p, "state": "eligible", "reasons": []})
        elif st == "pending":
            pending.append({"product": p, "state": "pending", "reasons": rcodes})
        else:
            excluded.append({"product": p, "state": "excluded", "reasons": rcodes})
            for rc in rcodes:
                key = rc.split(":")[0]
                excl_reason_dist[key] = excl_reason_dist.get(key, 0) + 1

    return {
        "eligible": eligible,
        "pending": pending,
        "excluded": excluded,
        "counts": {
            "total": len(products),
            "eligible": len(eligible),
            "pending": len(pending),
            "excluded": len(excluded),
            "exclusion_reasons": excl_reason_dist,
        },
    }


def compute_group_weights(state: Dict[str, Any], use_pairwise: bool = False) -> Dict[str, float]:
    """
    Compute normalized weights over active core groups.
    Baseline: each active group starts at 1 + signals[g] (capped at 8).
    If use_pairwise is True and pairwise_ranks exist, adjust only the compared groups' total weight share.
    """
    signals = state.get("preferences", {}).get("signals", {})
    raw_scores: Dict[str, float] = {}
    for g in CORE_GROUPS:
        sig = float(signals.get(g, 0.0))
        if sig > 0:
            raw_scores[g] = min(8.0, 1.0 + sig)

    if not raw_scores:
        # Neutral baseline before any demand signals
        return {g: round(1.0 / len(CORE_GROUPS), 4) for g in CORE_GROUPS}

    total = sum(raw_scores.values())
    weights = {g: raw_scores[g] / total for g in raw_scores}

    if use_pairwise:
        pw_weights = state.get("preferences", {}).get("pairwise_weights")
        if pw_weights:
            compared_groups = [g for g in pw_weights if g in weights]
            if compared_groups:
                sub_total = sum(weights[g] for g in compared_groups)
                pw_sum = sum(pw_weights[g] for g in compared_groups)
                if pw_sum > 0:
                    for g in compared_groups:
                        weights[g] = sub_total * (pw_weights[g] / pw_sum)

    return {g: round(v, 4) for g, v in weights.items()}


def score_products_with_weights(
    screened_items: List[Dict[str, Any]],
    weights: Dict[str, float],
    state: Dict[str, Any],
    prev_rank_map: Optional[Dict[str, int]] = None,
    comparable_basis: bool = True,
) -> List[Dict[str, Any]]:
    """
    Compute L(p), U(p), coverage(p), and point score (only when coverage >= 0.99).
    Sort by: eligible before pending -> conservative lower bound L(p) desc -> upper bound U(p) desc -> stable id asc.
    """
    pref_form = map_form_preference_to_ear_contact(state.get("preferences", {}).get("form"))
    user_ids = set(state.get("candidate", {}).get("user_ids", []))
    scored_rows = []

    for item in screened_items:
        p = item["product"]
        st = item["state"]
        assessments = p.get("assessments", {})

        lower_sum = 0.0
        upper_sum = 0.0
        point_sum = 0.0
        coverage = 0.0
        ev_ids: List[str] = []
        reason_codes: List[str] = list(item.get("reasons", []))

        for g, w in weights.items():
            a = assessments.get(g, {})
            lo = a.get("lower", 0.0)
            hi = a.get("upper", 1.0)
            u = a.get("utility")

            # Small soft-preference alignment bonus for preferred form (does not override hard constraints)
            if g == "comfort" and pref_form and p.get("form", {}).get("ear_contact") == pref_form:
                lo = min(1.0, lo + 0.06)
                hi = min(1.0, hi + 0.06)
                if u is not None:
                    u = min(1.0, u + 0.06)
                reason_codes.append(f"matches_preferred_form:{pref_form}")

            lower_sum += w * lo
            upper_sum += w * hi
            if u is not None:
                point_sum += w * u
                coverage += w
            for eid in a.get("evidence_ids", []):
                if eid and eid not in ev_ids:
                    ev_ids.append(eid)

        lower_100 = round(100.0 * lower_sum, 1)
        upper_100 = round(100.0 * upper_sum, 1)
        cov_round = round(coverage, 3)
        point_score = round(100.0 * point_sum, 1) if cov_round >= 0.99 else None

        scored_rows.append({
            "product_id": p["id"],
            "name": p["name"],
            "brand": p["brand"],
            "image": p["image"],
            "ref_price": p["ref_price"],
            "budget_quote": price_review(p, state.get("as_of"))[0],
            "form": p["form"],
            "state": st,
            "is_user_candidate": p["id"] in user_ids,
            "score": point_score,
            "score_range": [lower_100, upper_100],
            "coverage": cov_round,
            "reason_codes": reason_codes,
            "evidence_ids": ev_ids[:6],
        })

    # Sort: eligible (0) < pending (1), then lower desc, then upper desc, then id asc
    scored_rows.sort(
        key=lambda r: (
            0 if r["state"] == "eligible" else 1,
            -r["score_range"][0],
            -r["score_range"][1],
            r["product_id"],
        )
    )

    for idx, r in enumerate(scored_rows, start=1):
        r["rank"] = idx
        if comparable_basis and prev_rank_map and r["product_id"] in prev_rank_map:
            r["rank_change"] = prev_rank_map[r["product_id"]] - idx
        else:
            r["rank_change"] = None

    return scored_rows


def compute_turn_ranking(
    screened: Dict[str, Any],
    node: Dict[str, Any],
    answer_val: Any,
    state: Dict[str, Any],
    prev_turn_rank: List[Dict[str, Any]],
    prev_turn_basis: List[str],
) -> Tuple[List[Dict[str, Any]], List[str], str]:
    """
    V4 5.2: Turn-level local ranking based ONLY on the current node's attributes and answer.
    If answer is NO (non-importance) or node has no product-differentiating attributes,
    keep stable order and mark no substantial change.
    """
    active_pool = screened["eligible"] + screened["pending"]
    node_attrs = node.get("attributes", []) or []
    turn_groups = list(dict.fromkeys(ATTR_TO_GROUP[a] for a in node_attrs if a in ATTR_TO_GROUP))

    # Determine if this turn expresses a positive/active demand on turn_groups
    is_no_non_important = (node.get("kind") == "boolean" and answer_val is False and not turn_groups)
    if node.get("kind") == "boolean" and answer_val is False:
        # Check if NO set any positive signal (e.g., 03.03 NO -> non_in_ear)
        no_signals = node.get("on", {}).get("no", {}).get("signals", {})
        if not no_signals:
            is_no_non_important = True

    if not turn_groups or is_no_non_important:
        # Keep stable order from previous turn or neutral baseline
        prev_order = {r["product_id"]: r["rank"] for r in prev_turn_rank}
        basis_weights = compute_group_weights(state, use_pairwise=False)
        ranked = score_products_with_weights(
            active_pool,
            basis_weights,
            state,
            prev_rank_map=prev_order if prev_turn_basis == ["baseline"] else None,
            comparable_basis=(prev_turn_basis == ["baseline"]),
        )
        # Preserve previous order among items that existed before if no new attributes
        if prev_order and not turn_groups:
            ranked.sort(
                key=lambda r: (
                    0 if r["state"] == "eligible" else 1,
                    prev_order.get(r["product_id"], 9999),
                    r["product_id"],
                )
            )
            for idx, r in enumerate(ranked, start=1):
                r["rank"] = idx
                r["rank_change"] = (prev_order[r["product_id"]] - idx) if r["product_id"] in prev_order else None
        return ranked, ["baseline"], "当前回合未引入新的商品差异维度，维持稳定排序"

    # Local turn weights over turn_groups only
    local_w = {g: round(1.0 / len(turn_groups), 4) for g in turn_groups}
    comparable = (turn_groups == prev_turn_basis)
    prev_order = {r["product_id"]: r["rank"] for r in prev_turn_rank} if comparable else None
    ranked = score_products_with_weights(
        active_pool,
        local_w,
        state,
        prev_rank_map=prev_order,
        comparable_basis=comparable,
    )
    labels = "、".join(GROUP_LABELS.get(g, g) for g in turn_groups)
    return ranked, turn_groups, f"本回合按「{labels}」维度局部重排"
