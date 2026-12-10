"""
FORK-FINAL Data Loader & Catalog Adapter
Loads normalized_products.json, evidence.json, knowledge.json, product_images.json, questions.json.
Provides deterministic search, disambiguation, and attribute utility computation with null/interval preservation.
"""
import json
import os
import re
from pathlib import Path

from verification import display_price_offers, price_review
from typing import Any, Dict, List, Optional, Tuple


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"

CORE_GROUPS = [
    "sound",
    "anc",
    "awareness",
    "comfort",
    "battery",
    "connection",
    "microphone",
    "latency",
    "stability",
    "design",
]

# Attribute -> Core Group mapping (per V4 5.1 & BACKEND_SPEC.md 5)
ATTR_TO_GROUP: Dict[str, str] = {
    "sound": "sound",
    "eq": "sound",
    "positioning": "sound",
    "anc": "anc",
    "isolation": "anc",
    "leakage": "anc",
    "awareness": "awareness",
    "transparency": "awareness",
    "comfort": "comfort",
    "weight": "comfort",
    "form": "comfort",
    "non_in_ear": "comfort",
    "battery": "battery",
    "total_battery": "battery",
    "fast_charge": "battery",
    "charging": "battery",
    "connection": "connection",
    "compatibility": "connection",
    "wireless": "connection",
    "microphone": "microphone",
    "wind_noise": "microphone",
    "latency": "latency",
    "stability": "stability",
    "protection": "stability",
    "design": "design",
    "portability": "design",
    "findability": "design",
}

GROUP_LABELS: Dict[str, str] = {
    "sound": "音质与调音",
    "anc": "主动降噪与隔音",
    "awareness": "环境感知与通透",
    "comfort": "佩戴舒适度",
    "battery": "续航与充电",
    "connection": "连接与多设备兼容",
    "microphone": "通话与抗风噪",
    "latency": "音画与游戏延迟",
    "stability": "佩戴稳固与防护",
    "design": "外观便携与查找",
}


def _safe_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        m = re.search(r"[-+]?\d*\.?\d+", val)
        if m:
            try:
                return float(m.group(0))
            except ValueError:
                return None
    return None


def _spec_val(specs: Dict[str, Any], key: str) -> Tuple[Optional[float], str, Optional[str]]:
    """Return (numeric_value, status, evidence_id)."""
    item = specs.get(key)
    if not isinstance(item, dict):
        return None, "unknown", None
    status = item.get("status", "unknown")
    ev = item.get("evidence_id")
    val = item.get("value")
    if status in ("unknown", "not_applicable") or val is None:
        return None, status, ev
    return _safe_float(val), status, ev


def _spec_bool_or_str(specs: Dict[str, Any], key: str) -> Tuple[Any, str, Optional[str]]:
    item = specs.get(key)
    if not isinstance(item, dict):
        return None, "unknown", None
    status = item.get("status", "unknown")
    ev = item.get("evidence_id")
    val = item.get("value")
    if status in ("unknown", "not_applicable") or val is None:
        return None, status, ev
    return val, status, ev


class CatalogStore:
    def __init__(self, data_dir: Path = DATA_DIR):
        self.data_dir = data_dir
        self.questions_raw = self._load_json("questions.json")
        self.products_raw = self._load_json("normalized_products.json")
        self.extra_catalog = self._load_json("catalog_additions.json")
        self.evidence_raw = self._load_json("evidence.json")
        self.knowledge_raw = self._load_json("knowledge.json")
        self.images_raw = self._load_json("product_images.json")
        self.decision_review = self._load_json("decision_review.json")
        self.review_products = self.decision_review.get("products", {})
        review_evidence = self.decision_review.get("evidence", []) + self.extra_catalog.get("evidence", [])
        self.review_evidence_ids = {}
        for row in review_evidence:
            self.review_evidence_ids.setdefault(row["product_id"], []).append(row["id"])

        self.config_version: str = self.questions_raw.get("version", "1.0-draft")
        self.catalog_version: str = self.extra_catalog.get("data_version") or self.products_raw.get("data_version", "2026-12-06")

        self.nodes: Dict[str, Dict[str, Any]] = {
            n["id"]: n for n in self.questions_raw.get("nodes", [])
        }
        self.evidence_map: Dict[str, Dict[str, Any]] = {}
        if isinstance(self.evidence_raw, list):
            for ev in self.evidence_raw:
                eid = ev.get("id") or ev.get("evidence_id")
                if eid:
                    self.evidence_map[eid] = ev
        elif isinstance(self.evidence_raw, dict):
            self.evidence_map = dict(self.evidence_raw)
        for row in review_evidence:
            self.evidence_map[row["id"]] = row

        self.knowledge_items: List[Dict[str, Any]] = (
            self.knowledge_raw.get("items", [])
            if isinstance(self.knowledge_raw, dict)
            else []
        )

        self.products: List[Dict[str, Any]] = []
        self.product_map: Dict[str, Dict[str, Any]] = {}
        products = self.products_raw.get("products", []) + self.extra_catalog.get("products", [])
        for raw_p in products:
            adapted = self._adapt_product(raw_p)
            if adapted["id"] in self.product_map:
                raise ValueError(f"Duplicate catalogue product ID: {adapted['id']}")
            self.products.append(adapted)
            self.product_map[adapted["id"]] = adapted

    def _load_json(self, filename: str) -> Any:
        p = self.data_dir / filename
        if not p.exists():
            return {}
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)

    def _adapt_product(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        pid = raw["id"]
        brand = raw.get("brand", "")
        model = raw.get("model", "")
        variant = raw.get("variant", "")
        name = raw.get("identity", {}).get("name") or f"{brand} {model} {variant}".strip()

        # Price extraction: only unconditional / general reference prices
        review = self.review_products.get(pid, {})
        offers = (raw.get("price_offers") or []) + review.get("price_offers", [])
        valid_prices = []
        for o in offers:
            val = _safe_float(o.get("value"))
            if val is not None and val > 0:
                valid_prices.append({
                    "offer_id": o.get("offer_id"),
                    "value": val,
                    "currency": o.get("currency", "CNY"),
                    "platform": o.get("platform", "参考平台"),
                    "date": o.get("date", ""),
                    "url": o.get("url", ""),
                    "promotion": o.get("promotion", ""),
                    "condition": o.get("condition", "参考价"),
                    "verification": o.get("verification", "reference_only"),
                    "market": o.get("market"),
                    "availability": o.get("availability", "unverified"),
                    "unconditional": o.get("unconditional"),
                    "variant": o.get("variant"),
                    "quote_label": o.get("quote_label"),
                    "display_priority": o.get("display_priority", 0),
                })
        ref_price = min((o["value"] for o in valid_prices if o["currency"] == "CNY" and o["verification"] == "reference_only"), default=None)

        # Image path resolution
        img_raw = raw.get("image")
        if isinstance(img_raw, dict):
            img_rel = img_raw.get("file") or img_raw.get("url") or img_raw.get("image")
        else:
            img_rel = img_raw
        if not img_rel and pid in self.images_raw:
            img_rel = self.images_raw[pid].get("file")
        if isinstance(img_rel, str) and img_rel.startswith("/products/"):
            img_url = "/api/assets" + img_rel
        elif isinstance(img_rel, str) and img_rel:
            img_url = img_rel
        else:
            img_url = "/api/assets/products/_generic-earbuds.svg"

        form = raw.get("form", {}) or {}
        conn = raw.get("connection", {}) or {}
        compat = raw.get("compatibility", {}) or {}
        features = raw.get("features", {}) or {}
        specs = raw.get("specs", {}) or {}
        feature_sources = raw.get("feature_sources", {}) or {}

        # Compute deterministic, versioned attribute assessments u(p, g) in [0, 1] or null
        assessments = self._compute_assessments(form, conn, compat, features, specs, feature_sources)

        return {
            "id": pid,
            "brand": brand,
            "model": model,
            "variant": variant,
            "name": name,
            "identity_url": raw.get("identity", {}).get("source_url"),
            "aliases": raw.get("aliases", []),
            "form": {
                "ear_contact": form.get("ear_contact"),  # in-ear | half-in-ear | open | clip
                "fixation": form.get("fixation", []),
                "acoustic_structure": form.get("acoustic_structure"),
                "transduction": form.get("transduction"),
                "status": form.get("status", "unknown"),
            },
            "connection": {
                "type": conn.get("type"),
                "interfaces": conn.get("interfaces", []),
                "status": conn.get("status", "unknown"),
            },
            "compatibility": compat,
            "price_offers": valid_prices,
            "ref_price": ref_price,
            "features": features,
            "specs": specs,
            "evidence_ids": raw.get("evidence_ids", []) + self.review_evidence_ids.get(pid, []),
            "feature_sources": feature_sources,
            "price_audit": review.get("price_audit"),
            "playback_measurements": review.get("playback_measurements", []),
            "multipoint_review": review.get("multipoint_review"),
            "anc_review": review.get("anc_review"),
            "parts_review": review.get("parts_review", {}),
            "image": img_url,
            "pool": raw.get("pool", "pending"),
            "missing": raw.get("missing", []),
            "data_version": raw.get("data_version", self.catalog_version),
            "assessments": assessments,
        }

    def _compute_assessments(
        self,
        form: Dict[str, Any],
        conn: Dict[str, Any],
        compat: Dict[str, Any],
        features: Dict[str, Any],
        specs: Dict[str, Any],
        feature_sources: Dict[str, Any],
    ) -> Dict[str, Dict[str, Any]]:
        """
        Compute conservative engineering utility u(p, g) in [0, 1] or None (unknown).
        Never fills 0.5 for unknown; sets lower=0.0, upper=1.0 when unknown.
        """
        out: Dict[str, Dict[str, Any]] = {}

        def _make(u: Optional[float], lo: float, hi: float, basis: str, evs: List[str]) -> Dict[str, Any]:
            return {
                "utility": round(u, 4) if u is not None else None,
                "lower": round(lo, 4),
                "upper": round(hi, 4),
                "basis": basis,
                "evidence_ids": [e for e in evs if e],
            }

        # 1. ANC / Isolation
        anc_feat = features.get("anc")
        anc_status = features.get("anc_status", "unknown")
        anc_db, _, anc_ev = _spec_val(specs, "anc_max_db")
        anc_support_ev = feature_sources.get("anc", {}).get("evidence_id")
        ear_contact = form.get("ear_contact")
        if anc_feat is False and anc_status == "known":
            # No active ANC; passive isolation depends on ear_contact
            if ear_contact == "in-ear":
                out["anc"] = _make(0.28, 0.20, 0.36, "无主动降噪，入耳被动隔音基础", [anc_support_ev])
            else:
                out["anc"] = _make(0.08, 0.02, 0.15, "无主动降噪且非密封结构", [anc_support_ev])
        elif anc_feat is True:
            if anc_db is not None and anc_db > 0:
                # Conservative mapping from vendor/measured dB (30dB->0.60, 50dB->0.90) with wide interval if vendor_claim
                norm_u = min(0.92, max(0.45, 0.35 + (anc_db - 20.0) * 0.015))
                out["anc"] = _make(norm_u, max(0.40, norm_u - 0.15), min(0.98, norm_u + 0.08), f"支持主动降噪（标称约{anc_db}dB，受测试条件限制）", [anc_support_ev, anc_ev])
            else:
                out["anc"] = _make(None, 0.45, 0.85, "支持主动降噪，具体深度参数未知", [anc_support_ev])
        else:
            out["anc"] = _make(None, 0.0, 1.0, "主动降噪支持状态待核实", [anc_support_ev])

        # 2. Awareness / Transparency
        trans_feat = features.get("transparency")
        trans_st = features.get("transparency_status", "unknown")
        if ear_contact in ("open", "clip"):
            out["awareness"] = _make(0.88, 0.78, 0.96, "开放/耳夹形态天然保留环境声音感知", [])
        elif ear_contact == "half-in-ear":
            if trans_feat is True:
                out["awareness"] = _make(0.75, 0.65, 0.85, "半入耳形态且支持通透模式", [])
            else:
                out["awareness"] = _make(0.55, 0.45, 0.68, "半入耳形态自然漏音可感知部分环境声", [])
        elif trans_feat is True and trans_st == "known":
            out["awareness"] = _make(0.72, 0.58, 0.86, "入耳式支持通透模式", [])
        elif trans_feat is False and trans_st == "known":
            out["awareness"] = _make(0.18, 0.10, 0.28, "入耳封闭且不支持通透模式", [])
        else:
            out["awareness"] = _make(None, 0.0, 1.0, "通透模式支持状态未知", [])

        # 3. Battery
        b_anc_on, _, ev_bo = _spec_val(specs, "battery_single_anc_on_h")
        if anc_feat is True and b_anc_on is not None:
            eff_single, ev_single = b_anc_on, ev_bo
            b_total, _, ev_total = _spec_val(specs, "battery_total_anc_on_h")
            mode = "开启主动降噪时"
        else:
            eff_single, _, ev_single = _spec_val(specs, "battery_single_h")
            b_total, _, ev_total = _spec_val(specs, "battery_total_h")
            mode = ""
        if eff_single is not None or b_total is not None:
            s_score = min(1.0, eff_single / 10.0) if eff_single is not None else 0.5
            t_score = min(1.0, b_total / 36.0) if b_total is not None else s_score
            if eff_single is not None and b_total is not None:
                u = 0.65 * s_score + 0.35 * t_score
                out["battery"] = _make(u, max(0.0, u - 0.08), min(1.0, u + 0.08), f"{mode}单次约{eff_single}h / 含盒约{b_total}h", [ev_single, ev_total])
            elif eff_single is not None:
                out["battery"] = _make(s_score, max(0.0, s_score - 0.12), min(1.0, s_score + 0.12), f"{mode}单次约{eff_single}h", [ev_single])
            else:
                out["battery"] = _make(None, max(0.0, t_score - 0.25), min(1.0, t_score + 0.20), f"{mode}含盒约{b_total}h，单次续航未知", [ev_total])
        else:
            out["battery"] = _make(None, 0.0, 1.0, "续航参数未知", [])

        # 4. Comfort (based on weight_g & ear_contact, never gives 1.0 from form alone)
        w_g, _, ev_w = _spec_val(specs, "weight_g")
        if w_g is not None:
            # Lighter single earbud generally reduces load: 3.5g->0.82, 6g->0.68, 10g->0.52, >30g(over-ear)->0.45
            if w_g <= 15:
                u = min(0.86, max(0.42, 0.96 - w_g * 0.04))
            else:
                u = min(0.75, max(0.35, 0.80 - (w_g - 150) * 0.002))
            out["comfort"] = _make(u, max(0.25, u - 0.14), min(0.95, u + 0.10), f"单耳/整机重量约{w_g}g（实际佩戴受个体耳型影响）", [ev_w])
        else:
            out["comfort"] = _make(None, 0.2, 0.85, "重量及佩戴压力数据未知", [])

        # 5. Connection (bluetooth version, multipoint, codecs)
        bt_ver, _, ev_btv = _spec_val(specs, "bluetooth_version")
        if bt_ver is None:
            bt_ver, _, ev_btv = _spec_val(compat, "bluetooth_version")
        mp_val, mp_st, ev_mp = _spec_bool_or_str(specs, "multipoint")
        if mp_val is None:
            mp_val, mp_st, ev_mp = _spec_bool_or_str(compat, "multipoint")
        if bt_ver is not None or mp_val is not None:
            base = 0.55
            if bt_ver is not None:
                base = min(0.82, max(0.45, 0.45 + (bt_ver - 5.0) * 0.45))
            if mp_val is True or (isinstance(mp_val, str) and "双" in mp_val):
                base = min(0.94, base + 0.16)
            elif mp_val is False:
                base = max(0.35, base - 0.05)
            out["connection"] = _make(base, max(0.30, base - 0.12), min(0.98, base + 0.10), f"蓝牙{bt_ver or '未知'} / 多点连接:{mp_val if mp_val is not None else '未知'}", [ev_btv, ev_mp])
        else:
            out["connection"] = _make(None, 0.0, 1.0, "连接与多设备参数未知", [])

        # 6. Latency
        lat_ms, _, ev_lat = _spec_val(specs, "latency_ms")
        if lat_ms is not None:
            # <=45ms -> 0.88, 80ms -> 0.72, 150ms -> 0.45, >200ms -> 0.25
            u = min(0.92, max(0.20, 1.05 - lat_ms * 0.004))
            out["latency"] = _make(u, max(0.15, u - 0.12), min(0.96, u + 0.08), f"标称最低延迟约{lat_ms}ms", [ev_lat])
        else:
            out["latency"] = _make(None, 0.0, 1.0, "延迟数据未知", [])

        # 7. Microphone / Calls
        mic_feat = features.get("microphone")
        mic_enc, _, ev_enc = _spec_bool_or_str(specs, "mic_enc")
        wind_val, _, ev_wind = _spec_bool_or_str(specs, "wind_noise")
        if mic_enc is not None or wind_val is not None or mic_feat is not None:
            u = 0.50 if mic_feat else 0.10
            if mic_enc is True or (isinstance(mic_enc, str) and mic_enc):
                u += 0.22
            if wind_val is True or (isinstance(wind_val, str) and "支持" in str(wind_val)):
                u += 0.12
            u = min(0.88, u)
            out["microphone"] = _make(u, max(0.20, u - 0.18), min(0.92, u + 0.12), "具备麦克风/通话降噪或抗风噪说明", [ev_enc, ev_wind])
        else:
            out["microphone"] = _make(None, 0.0, 1.0, "通话与抗风噪参数未知", [])

        # 8. Stability / Protection (IP rating + fixation)
        ip_val, _, ev_ip = _spec_bool_or_str(specs, "ip_rating")
        fix = form.get("fixation", [])
        if ip_val is not None or fix:
            u = 0.48
            if any(x in ("ear-hook", "ear-clip", "ear-fin", "neckband", "stability-band") for x in fix):
                u += 0.24
            if isinstance(ip_val, str) and re.search(r"IP[X0-9]?[4-8]", ip_val, re.I):
                u += 0.18
            u = min(0.92, u)
            out["stability"] = _make(u, max(0.25, u - 0.14), min(0.96, u + 0.10), f"固定方式:{','.join(fix) or '常规'} / 防护:{ip_val or '未知'}", [ev_ip])
        else:
            out["stability"] = _make(None, 0.0, 1.0, "运动稳固与防护等级未知", [])

        # 9. Sound (never infer quality from driver size alone; require codecs/eq/frequency_response)
        codecs, _, ev_cd = _spec_bool_or_str(specs, "codecs")
        if codecs is None:
            codecs, _, ev_cd = _spec_bool_or_str(compat, "codecs")
        app_sup, _, ev_app = _spec_bool_or_str(specs, "app_support")
        if app_sup is None:
            app_sup, _, ev_app = _spec_bool_or_str(compat, "app_support")
        if codecs is not None or app_sup is not None:
            u = 0.52
            c_str = str(codecs).upper() if codecs else ""
            if any(k in c_str for k in ("LDAC", "LHDC", "APTX", "LOSSLESS")):
                u += 0.22
            if app_sup is True:
                u += 0.10
            out["sound"] = _make(min(0.86, u), max(0.30, u - 0.18), min(0.92, u + 0.12), f"编码支持:{codecs or '基础'} / App调音:{app_sup if app_sup is not None else '未知'}", [ev_cd, ev_app])
        else:
            out["sound"] = _make(None, 0.0, 1.0, "音频编码与调音支持信息未知", [])

        # 10. Design / Portability
        case_w, _, ev_cw = _spec_val(specs, "case_weight_g")
        if ear_contact in ("in-ear", "half-in-ear", "clip"):
            u = 0.72 if case_w is None or case_w < 60 else 0.58
            out["design"] = _make(u, 0.50, 0.88, "紧凑便携盒形态", [ev_cw])
        elif ear_contact == "open":
            out["design"] = _make(0.58, 0.42, 0.75, "开放/耳挂收纳体积相对较大", [ev_cw])
        else:
            out["design"] = _make(None, 0.0, 1.0, "便携与外观参数未知", [])

        return out

    def search_products(self, query: str, limit: int = 10) -> List[Dict[str, Any]]:
        q = (query or "").strip().lower()
        if not q:
            return []
        tokens = [t for t in re.split(r"\s+", q) if t]
        scored = []
        for p in self.products:
            hay = " ".join([
                p["id"],
                p["brand"],
                p["model"],
                p["variant"],
                p["name"],
                " ".join(p.get("aliases", [])),
            ]).lower()
            if q == p["id"].lower() or q == p["name"].lower():
                scored.append((100, p))
            elif all(t in hay for t in tokens):
                score = 80 if p["name"].lower().startswith(q) else 60
                scored.append((score, p))
        scored.sort(key=lambda x: (-x[0], x[1]["id"]))
        return [self.summarize_product(p) for _, p in scored[:limit]]

    def summarize_product(self, p: Dict[str, Any], as_of: Optional[str] = None) -> Dict[str, Any]:
        return {
            "id": p["id"],
            "name": p["name"],
            "identity_url": p["identity_url"],
            "brand": p["brand"],
            "model": p["model"],
            "variant": p["variant"],
            "form": p["form"],
            "ref_price": p["ref_price"],
            "price_offers": p["price_offers"],
            "budget_quote": price_review(p, as_of)[0],
            "display_prices": display_price_offers(p, as_of),
            "price_audit": p["price_audit"],
            "parts_review": p["parts_review"],
            "image": p["image"],
            "pool": p["pool"],
            "missing": p["missing"],
            "features": p["features"],
            "specs": p["specs"],
            "compatibility": p["compatibility"],
            "evidence_ids": p["evidence_ids"],
        }

    def get_catalog_stats(self) -> Dict[str, Any]:
        formal = sum(1 for p in self.products if p.get("pool") == "candidate")
        pending = sum(1 for p in self.products if p.get("pool") != "candidate")
        forms: Dict[str, int] = {}
        for p in self.products:
            ec = p.get("form", {}).get("ear_contact") or "unknown"
            forms[ec] = forms.get(ec, 0) + 1
        return {
            "total": len(self.products),
            "formal_candidate_count": formal,
            "pending_count": pending,
            "forms": forms,
            "data_version": self.catalog_version,
            "config_version": self.config_version,
        }
