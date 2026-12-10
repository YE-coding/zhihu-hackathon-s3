"""Short decisions use the same catalogue, constraints, and event replay as the classic graph."""
from math import isfinite

from verification import PLAYBACK_BENCHMARK


def question(key, title, options=None, kind="choice", note="", highlight=None):
    return {
        "id": f"s.{key}", "chapter": "s", "kind": kind, "question": title,
        "options": options, "notes": note, "highlight_module": highlight,
    }


NODES = {
    node["id"]: node for node in (
        question("scene", "你最常在哪儿用耳机？", ["commute", "office", "exercise", "daily"]),
        question("budget", "预算上限是多少？", kind="money",
                 note="只有 7 天内核实有货且无需额外优惠条件的大陆报价才会参与预算判断。"),
        question("fit", "佩戴上有哪些硬性要求？", ["any_fit", "no_in_ear", "no_headphone"]),
        question("priority", "你最在意哪一项？", ["anc", "comfort", "battery", "connection", "awareness", "sound"]),
        question("anc", "主动降噪必须有吗？", ["strong_anc", "prefer_anc"], highlight="noise",
                 note="必须强降噪时，会单独核对听音降噪实测。通话降噪、厂商峰值和佩戴密封分开看。"),
        question("device", "你需要连哪些设备？", ["ios", "android", "phone_and_computer", "device_unsure"]),
        question("battery", "不补电要连续听多久？", kind="short_battery", highlight="battery",
                 note="门槛只用 SoundGuys 75 dB 连续音乐实测，分别核对开、关主动降噪。"),
        question("review", "核对条件，查看结论", ["finish_short"]),
    )
}
SCENE_SIGNALS = {"commute": "anc", "office": "connection", "exercise": "stability", "daily": "comfort"}
FOLLOW_UP = {"anc": "anc", "battery": "battery", "connection": "device"}


def parse_number(value, lower, upper):
    if isinstance(value, bool):
        raise ValueError("请输入有效数字")
    try:
        parsed = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("请输入有效数字") from None
    if not isfinite(parsed) or not lower <= parsed <= upper:
        raise ValueError("请填写范围内的数字")
    return parsed


def apply_answer(state, node, answer):
    key = node["id"]
    if node["options"] and answer not in node["options"]:
        raise ValueError("请选择当前问题的选项")
    constraints = state["constraints"]
    preferences = state["preferences"]

    if key == "s.scene":
        state["motivation"]["context"] = answer
        preferences["signals"][SCENE_SIGNALS[answer]] = 0.5
        return "s.budget", answer
    if key == "s.budget":
        if answer != "no_budget":
            answer = parse_number(answer, 1, 1000000)
            state["budget"]["max"] = answer
        return "s.fit", answer
    if key == "s.fit":
        constraints["exclude_in_ear"] = answer == "no_in_ear"
        constraints["exclude_over_ear"] = answer == "no_headphone"
        return "s.priority", answer
    if key == "s.priority":
        preferences["priority"] = answer
        preferences["signals"][answer] = 6.0
        return f"s.{FOLLOW_UP.get(answer, 'review')}", answer
    if key == "s.anc":
        constraints["strong_anc"] = answer == "strong_anc"
    elif key == "s.device":
        if answer == "phone_and_computer":
            constraints["require_multipoint"] = True
        elif answer in ("ios", "android"):
            state["devices"]["primary"] = answer
    elif key == "s.battery" and answer != "no_minimum":
        if not isinstance(answer, dict) or answer.get("anc_mode") not in ("on", "off"):
            raise ValueError("请选择续航对应的降噪状态")
        hours = parse_number(answer.get("hours"), 0.5, 120)
        answer = {"hours": hours, "anc_mode": answer["anc_mode"]}
        constraints["minimum_continuous_hours"] = hours
        constraints["playback"] = {**answer, "benchmark": PLAYBACK_BENCHMARK}
    return ("s.done" if key == "s.review" else "s.review"), answer

