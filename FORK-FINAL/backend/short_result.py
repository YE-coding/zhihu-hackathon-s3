"""Explain the material trade-offs and evidence boundaries for short decisions."""
from verification import continuous_measurement, price_review, source_link


PRIORITY_ATTRIBUTES = {
    "anc": {"anc"}, "comfort": {"comfort", "stability"}, "awareness": {"awareness", "comfort"},
    "battery": {"battery"}, "connection": {"connection"}, "sound": {"sound"},
}
STYLE = {
    "in-ear": ("耳塞贴合后能形成密封，有助隔绝外部噪声。", "耳道敏感时，需确认耳塞尺寸和久戴压力。"),
    "clip": ("耳夹留出耳道，方便听见周围环境。", "开放结构较难隔绝持续噪声，夹持感受随耳形变化。"),
    "half-in-ear": ("半入耳无需用耳套密封耳道。", "贴合度会影响隔音和佩戴稳定性。"),
    "over-ear": ("耳罩包围耳朵，耳道里无需塞入耳塞。", "需确认头梁压力、闷热感及眼镜腿处的贴合。"),
    "on-ear": ("耳垫贴在耳廓上，耳道里无需塞入耳塞。", "耳垫压力和眼镜腿接触位置值得试戴。"),
    "open": ("开放式佩戴保留环境声音。", "嘈杂场景里要确认环境声是否盖过节目。"),
}
REASON_TEXT = {
    "price_unknown": "下单前确认大陆可购价和库存。",
    "price_conditional": "下单前确认优惠结束后的可购价和库存。",
    "price_expired": "重新确认已过期的大陆报价和库存。",
    "battery_single_unknown": "缺少与你选择的降噪状态同口径的连续听音实测。",
    "strong_anc_unverified": "需要同型号的听音降噪实测。通话降噪与峰值宣称不能用于这个判断。",
    "multipoint_unverified": "用你的手机和电脑试验同时连接、音频切换及通话。",
    "p0_incomplete": "目录的关键资料还有待核对。",
    "compat_unknown": "用实际设备确认基本连接。",
    "form_unknown": "确认该版本的实际佩戴形态。",
    "excluded_form": "佩戴形态不符合你的要求。",
    "form_over_ear": "佩戴形态不符合你的要求。",
    "over_budget": "已核实可购价超过你的预算。",
    "no_listening_anc": "该版本没有主动听音降噪。",
    "no_multipoint": "该版本没有通用的双设备同时连接。",
    "below_min_hours": "同口径实测未达到你的连续听音门槛。",
    "incompatible": "现有兼容性资料显示不支持你的设备。",
}
TYPE_LABEL = {
    "official": "厂商资料", "independent_measurement": "独立实测",
    "independent_report": "独立评测", "personal_experience": "个人体验",
    "teardown": "同型号拆解",
}


def note(text, url=None, label=None):
    return {"text": text, "url": url if source_link(url) else None, "label": label}


def card(catalog, state, row):
    product = row["product"]
    reasons = [code.split(":")[0] for code in row["reasons"]]
    contact = product["form"]["ear_contact"]
    fit, cost = STYLE.get(contact, ("可按已确认的条件继续比较。", "佩戴表现仍需核对。"))
    matched = [note(fit, product["identity_url"], "型号资料")]
    tradeoffs = [note(cost, product["identity_url"], "形态与规格")]
    checks = [note(REASON_TEXT[r]) for r in dict.fromkeys(reasons) if r in REASON_TEXT]

    quote, _ = price_review(product, state.get("as_of"))
    audit = product.get("price_audit") or {}
    if quote:
        matched.append(note(f"¥{quote['value']:g}，{quote['date']} 核实可购 · {quote['variant']}", quote["url"], "大陆报价原页"))
    elif audit:
        checks.append(note(audit["summary"], audit["url"], "报价核查原页"))
    else:
        offer = next((o for o in product["price_offers"] if o["verification"] == "reference_only" and source_link(o["url"])), None)
        if offer:
            checks.append(note(f"¥{offer['value']:g} 参考价 · {offer['date']} · {offer['condition']}", offer["url"], "参考价原页"))

    priority = state["preferences"].get("priority")
    review_ids = catalog.review_evidence_ids.get(product["id"], [])
    # Supplemental evidence retains its original type and conditions.
    relevant = [catalog.evidence_map[eid] for eid in review_ids]
    relevant = [ev for ev in relevant if ev["attribute"] in PRIORITY_ATTRIBUTES.get(priority, set())]
    used = set()
    playback = continuous_measurement(product, state["constraints"].get("playback"))
    if playback:
        mode = "开" if playback["anc_mode"] == "on" else "关"
        minutes = round(playback["hours"] * 60)
        hours, remainder = divmod(minutes, 60)
        duration = f"{hours} 小时 {remainder} 分钟" if remainder else f"{hours} 小时"
        matched.insert(0, note(f"主动降噪{mode}，75 dB 连续听音实测 {duration}。", playback["url"], "独立实测原文"))
        used.add(playback.get("evidence_id"))
    if priority == "anc" and (not product["anc_review"] or "no_listening_anc" in reasons):
        features = product["features"]
        source = product["feature_sources"].get("anc") or {}
        if features.get("anc_status") == "known":
            summary = "规格支持主动听音降噪，强度仍需核对实测。" if features.get("anc") else "这款没有主动听音降噪。"
            (matched if features.get("anc") else tradeoffs).insert(0, note(summary, source.get("source_url") or product["identity_url"], "型号资料"))
    for ev in relevant[:3]:
        if ev["id"] in used:
            continue
        entry = note(f"{ev['narrative_summary']} {ev['conditions_note']}", ev["source_url"], TYPE_LABEL.get(ev["source_type"], "原始资料"))
        (checks if ev["source_type"] == "personal_experience" else matched).append(entry)
    return {
        "product_id": product["id"], "name": product["name"], "state": row["state"],
        "matches": matched, "tradeoffs": tradeoffs, "checks": checks,
    }


def decision_details(catalog, state, screened):
    rows = {row["product"]["id"]: row for kind in ("eligible", "pending", "excluded") for row in screened[kind]}
    result = state["result"]
    strict_non_in_ear = state["constraints"].get("strong_anc") and state["constraints"].get("exclude_in_ear")
    verified_anc_ids = [
        pid for pid, row in rows.items()
        if row["state"] != "excluded" and (row["product"]["anc_review"] or {}).get("verified_strong")
    ] if strict_non_in_ear else []
    selected = state["candidate"]["user_ids"]
    ids = list(selected)
    if not ids:
        ids = list(dict.fromkeys(verified_anc_ids + [row["product_id"] for row in state["final_rank"][:3]]))[:3]
        # If a hard budget has no priced contenders, surface audited products with
        # an in-budget reference purely as leads to verify, never as passes or ranks.
        budget = state["budget"]["max"]
        if budget is not None and not result["primary"]:
            leads = [
                row["product"]["id"] for row in screened["pending"]
                if row["product"]["price_audit"] and row["product"]["ref_price"] is not None
                and row["product"]["ref_price"] <= budget
            ]
            ids = list(dict.fromkeys(verified_anc_ids + leads + ids))[:3]
        if not ids:
            ids = [row["product"]["id"] for row in screened["excluded"][:3]]
    cards = [card(catalog, state, rows[pid]) for pid in ids]
    headline = result["summary"]
    if not result["primary"] and state["budget"]["max"] is not None and all(
        price_review(row["product"], state.get("as_of"))[0] is None
        for row in screened["eligible"] + screened["pending"]
    ) and screened["pending"]:
        headline = "还没有能确认在预算内的报价。"
    if not result["primary"] and strict_non_in_ear:
        headline = (
            "已有非入耳强降噪选项，仍有购买条件待核实。" if verified_anc_ids else
            "在现有资料中，尚无法确认同时满足非入耳和强降噪的型号。"
        )
    return {"title": headline, "cards": cards, "as_of": state["as_of"]}

