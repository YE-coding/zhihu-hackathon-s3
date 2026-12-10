"""Evidence gates shared by classic and short decisions."""
from datetime import date, datetime, timedelta, timezone
from math import isfinite
from urllib.parse import urlsplit


PLAYBACK_BENCHMARK = "soundguys-75db-music"


def mainland_date():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


def source_link(url):
    if not isinstance(url, str):
        return False
    try:
        parsed = urlsplit(url)
        return parsed.scheme in ("https", "http") and bool(parsed.hostname)
    except ValueError:
        return False


def positive_number(value):
    return type(value) in (int, float) and isfinite(value) and value > 0


def price_review(product, as_of=None):
    """Return the cheapest eligible quote and a reason when none qualifies."""
    today = date.fromisoformat(as_of or mainland_date())
    verified = []
    reason = "price_unknown"
    for offer in product.get("price_offers", []):
        if offer.get("market") != "CN" or offer.get("currency") != "CNY":
            continue
        if not positive_number(offer.get("value")) or not source_link(offer.get("url")):
            continue
        if offer.get("promotion") or offer.get("unconditional") is False:
            if reason == "price_unknown":
                reason = "price_conditional"
            continue
        if not (
            offer.get("verification") == "verified"
            and offer.get("availability") == "in_stock"
            and offer.get("unconditional") is True
            and offer.get("variant")
        ):
            continue
        try:
            age = (today - date.fromisoformat(offer["date"])).days
        except (KeyError, TypeError, ValueError):
            continue
        if 0 <= age <= 7:
            verified.append(offer)
        elif age > 7:
            reason = "price_expired"
    if verified:
        return min(verified, key=lambda offer: offer["value"]), None
    return None, reason


def display_price_offers(product, as_of=None):
    """Expose up to two distinct CNY amounts with their individual sources and terms."""
    options = []
    for offer in product.get("price_offers", []):
        if offer.get("currency") != "CNY" or not positive_number(offer.get("value")) or not source_link(offer.get("url")):
            continue
        valid = price_review({"price_offers": [offer]}, as_of)[0] is not None
        if valid:
            label = "核实可购"
        elif offer["verification"] == "verified":
            label = "可购待复核"
        elif offer["verification"] == "historical":
            label = offer.get("quote_label") or "历史参考"
        elif offer.get("promotion") or offer.get("unconditional") is False:
            label = offer.get("quote_label") or "优惠参考"
        else:
            label = offer.get("quote_label") or "渠道参考"
        options.append((valid, offer.get("display_priority", 0), offer.get("date", ""), {
            "value": offer["value"], "url": offer["url"], "label": label,
            "platform": offer["platform"], "date": offer["date"],
            "condition": offer["condition"], "availability": offer["availability"],
        }))

    displayed = {}
    for _, _, _, row in sorted(options, key=lambda item: item[:3], reverse=True):
        displayed.setdefault(row["value"], row)
        if len(displayed) == 2:
            break
    return list(displayed.values())


def continuous_measurement(product, constraint):
    if not isinstance(constraint, dict) or constraint.get("benchmark") != PLAYBACK_BENCHMARK:
        return None
    if constraint.get("anc_mode") not in ("on", "off"):
        return None
    matched = [
        item for item in product.get("playback_measurements", [])
        if item.get("benchmark") == PLAYBACK_BENCHMARK
        and item.get("anc_mode") == constraint["anc_mode"]
        and item.get("source_type") == "independent_measurement"
        and positive_number(item.get("hours"))
        and source_link(item.get("url"))
    ]
    # If matching runs disagree, use the shorter playback time.
    return min(matched, key=lambda item: item["hours"], default=None)

