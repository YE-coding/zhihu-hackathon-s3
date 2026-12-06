"""On-demand Zhihu search for reviewed workbench topics."""
import json
import os
import re
import time
from html import unescape
from threading import Lock
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


TOPICS = {
    "04.02": {
        "fact": "low_noise",
        "label": "通勤轰鸣怎么看降噪",
        "query": "主动降噪 耳机 地铁 持续低频 衰减曲线",
        "guide": "持续、稳定的低频轰鸣通常是 ANC 更擅长处理的场景，但效果仍取决于耳机、佩戴和测试条件。标称最大降噪深度是特定条件下的峰值，不代表全频段或真实通勤平均效果。",
        "evidence_note": "知乎摘要称一项声阔 Liberty Air 2 Pro 消声室测试中，约 250Hz 峰值约 32dB、平均约 15.62dB；这是单型号、实验室背景噪声模拟。原文曲线及平均值计算频段尚待核对，不作为普遍参数。",
        "reference": {
            "title": "声阔 Liberty Air 2 Pro 详细体验评测",
            "author": "我爱音频网",
            "url": "https://zhuanlan.zhihu.com/p/345312757",
            "summary": "知乎接口摘要所述的单款消声室测试；原文曲线和计算口径尚待核对。商业关系未知，按单品评测谨慎看待。",
        },
    },
    "04.03": {
        "fact": "speech_noise",
        "label": "办公室人声怎么看降噪",
        "query": "降噪耳机 办公室 谈话人声 被动隔音 实测",
        "guide": "谈话包含较多中高频且变化较快，ANC 的效果可能弱于持续低频；佩戴密封和被动隔音也会影响结果。试戴时可在安全、合适的环境中比较谈话声，不要把标称 dB 当作‘听不见人声’的保证。",
        "evidence_note": "知乎科普摘要对 ANC 频段上限说法不一，来源分别谈‘最优区间’和‘仍有效范围’，不应合成单一截止频率；人声相关频段结论仅作为场景解释。",
        "reference": {
            "title": "降噪耳机吹得神乎其神，为什么很多场景用起来并没有想象中好用？",
            "author": "奇點没有起点",
            "url": "https://www.zhihu.com/question/2070223392154858784/answer/2072301256983552137",
            "summary": "接口摘要区分持续低频与谈话等变化较快的声音；原文及测试标准尚待核对。",
        },
    },
    "02.04": {
        "fact": "multi_device",
        "label": "多点连接和自动切换有什么区别",
        "query": "蓝牙耳机 多点连接 Multipoint A2DP HFP 同时连接 自动切换",
        "guide": "多点连接通常指耳机可同时与多台设备保持连接，但不等于多台设备同时播放，也不保证一定自动切换。切换规则取决于耳机实现、设备和系统；选具体型号时仍要查厂商支持与实际组合。",
        "evidence_note": "知乎摘要提供了多点连接及 A2DP、HFP/HSP 等概念线索，但规范定义尚待 Bluetooth SIG 文档复核；没有足够的 iPhone＋Windows 实测，不据此承诺跨系统自动切换。",
        "reference": {
            "title": "有没有方便在多设备间切换的真无线蓝牙耳机？",
            "author": "Megan",
            "url": "https://www.zhihu.com/question/391058769/answer/2734643806",
            "summary": "知乎接口摘要讨论多点连接及 profile 前提。概念需对照 Bluetooth SIG 资料核实，不代表任何具体型号能力；商业关系未知。",
        },
    },
    "02.05": {
        "fact": "easy_switch",
        "label": "切换设备时是否要手动断开重连",
        "query": "耳机 手机 电脑 切换 手动断开 重新配对 多点连接",
        "guide": "‘不用重新配对’和‘自动切换’不是一回事：有些耳机只需在目标设备上手动连接，有些支持多点或生态自动切换。旧文章描述的先断开再连接流程不代表当前所有产品，请按型号和设备组合核实。",
        "evidence_note": "知乎材料没有足够的 iPhone＋Windows 可复核实测；相关 AirPods 行为应以 Apple 当前支持文档和具体机型、系统条件为准。",
        "reference": {
            "title": "【杂谈】由 AirPods 想到蓝牙耳机的‘切换’",
            "author": "智能与家",
            "url": "https://zhuanlan.zhihu.com/p/32179520",
            "summary": "2017 年文章可作手动切换痛点的历史例子，不作为当前产品能力依据；商业关系未知。",
        },
    },
    "03.03": {
        "fact_any_answered": "accept_in_ear",
        "label": "入耳、半入耳和开放式的取舍",
        "query": "入耳 半入耳 耳夹 开放式 佩戴 隔音 形态 取舍",
        "guide": "入耳耳塞形成的密封通常有助于被动隔音；半入耳、耳夹和开放式减少耳道堵塞感，但环境声也更容易进入。舒适与隔音会随耳朵形态、贴合和具体结构变化，没有一种形态适合所有人。",
        "evidence_note": "知乎来源为科普段后接机型推荐的导购回答；仅作形态取舍提示，无客观测量，不采信后续机型推荐或绝对化优劣结论。",
        "reference": {
            "title": "入耳式、半入耳、开放式耳机，怎么根据耳朵形态和使用场景挑选？",
            "author": "水木清澄",
            "url": "https://www.zhihu.com/question/2081845554884224957/answer/2107052847191811528",
            "summary": "知乎接口摘要对比不同形态的密封、佩戴和环境取舍。回答后续含多款耳夹推荐，只参考前置科普段；无测量数据。",
        },
    },
    "03.04": {
        "fact": "in_ear_pain",
        "label": "入耳不适可能和哪些佩戴条件有关",
        "query": "入耳耳机 耳塞 密封 耳道 不适 佩戴条件",
        "guide": "入耳不适可能与耳塞尺寸、贴合、接触压力、闷热和个人耳道差异有关。当前候选材料多为经验或导购内容，不能据此诊断不适原因；持续疼痛应停止佩戴并考虑专业意见。",
        "evidence_note": "留档中的机制解释来自带机型推荐的文章摘要，缺少测量与独立文献支撑，仅作检查佩戴条件的提示，不作医学结论。",
        "reference": {
            "title": "哪款入耳式降噪耳机更值得购买？",
            "author": "Lust",
            "url": "https://www.zhihu.com/question/2104261772525958119/answer/2108497091517478636",
            "summary": "摘要谈到密封、支撑与闷胀等可能因素；文章含机型推荐，商业关系明确，只取问题线索，不采信产品建议。",
        },
    },
    "03.10": {
        "fact": "clip_sensitive",
        "label": "耳夹久戴体验因耳廓和佩戴条件而异",
        "query": "耳夹耳机 小耳廓 眼镜 连续佩戴 夹持感 体验",
        "guide": "耳夹舒适度可能因耳廓、眼镜镜腿、夹持结构和佩戴时长而异。可以把试戴时长和是否戴眼镜纳入判断，但单篇体验不能代表所有人，也不能用重量直接推导舒适度。",
        "evidence_note": "留档体验均为单品文章，存在疑似推广特征；只展示作者自述的条件与局限，不采信品牌优劣结论或重量—舒适因果关系。",
        "reference": {
            "title": "百元开放式黑马，西圣 Ares2 真实体验",
            "author": "茹译视线",
            "url": "https://zhuanlan.zhihu.com/p/2108332642181633918",
            "summary": "作者自述框架眼镜、连续约 4 小时佩戴，并提到小耳廓仍可能有夹持感。单篇主观体验，疑似推广，不能推广为普遍结论。",
        },
        "related_references": [
            {
                "title": "夹耳式耳机不再是‘样子货’了｜南卡 CLIP-X 耳夹耳机实测",
                "author": "存储印象",
                "url": "https://zhuanlan.zhihu.com/p/2086949522010387825",
                "summary": "作者自述小耳型、戴眼镜，连续佩戴 4–5 小时后可能有轻微异物感。疑似推广的单品体验，只作条件参考。",
            },
            {
                "title": "不入耳耳机横评｜塞那 S8S Ultra vs 荣耀亲选耳夹式耳机 2 Pro",
                "author": "数码趣分享",
                "url": "https://zhuanlan.zhihu.com/p/2108115086653001959",
                "summary": "摘要中的反例自述：小耳型戴眼镜，偏大耳夹连续约 3–4 小时出现压迫感。疑似推广对比稿，不采纳品牌优劣结论。",
            },
        ],
    },
    "03.09": {
        "fact": "glasses",
        "label": "戴眼镜时耳机镜腿会不会互相影响",
        "query": "戴眼镜 耳机 镜腿 耳夹 耳罩 佩戴 挤压 体验",
        "guide": "戴眼镜时应留意镜腿与耳机接触的位置，耳夹和头戴式结构的干涉感因镜腿、耳廓和夹持结构而异。能试戴时按平时眼镜和预期时长实际试戴。",
        "evidence_note": "留档眼镜体验来自疑似推广的单品稿，只作个体条件参考；没有足够的独立对照测量，不能据此判断某种形态普遍适合眼镜用户。",
        "reference": {
            "title": "百元开放式黑马，西圣 Ares2 真实体验",
            "author": "茹译视线",
            "url": "https://zhuanlan.zhihu.com/p/2108332642181633918",
            "summary": "作者自述戴框架眼镜时镜腿与耳夹互不挤压，同时指出小耳廓久戴仍可能有夹持感。单品推广特征明显，按个人体验谨慎参考。",
        },
    },
    "06.01": {
        "fact": "long_use",
        "label": "连续佩戴几小时的体验参考",
        "query": "耳机 长时间佩戴 眼镜 小耳廓 夹持感 4小时 体验",
        "guide": "连续使用超过两小时的人，可以重点关注接触压力、耳塞/夹持结构、闷热和休息机会。现有长戴材料是个体自述，不足以证明某种形态或某款耳机普遍舒适。",
        "evidence_note": "知乎摘要中的长戴体验来自疑似推广单品稿；只作为有条件的个人体验参考，不用于型号排名或舒适度保证。",
        "reference": {
            "title": "夹耳式耳机不再是‘样子货’了｜南卡 CLIP-X 耳夹耳机实测",
            "author": "存储印象",
            "url": "https://zhuanlan.zhihu.com/p/2086949522010387825",
            "summary": "作者自述小耳型、戴眼镜及连续佩戴约 4–5 小时的体验。属单品主观体验且疑似推广，不代表普遍结果。",
        },
        "related_references": [
            {
                "title": "百元开放式黑马，西圣 Ares2 真实体验",
                "author": "茹译视线",
                "url": "https://zhuanlan.zhihu.com/p/2108332642181633918",
                "summary": "作者自述框架眼镜、连续约 4 小时佩戴，小耳廓仍可能有夹持感。疑似推广单品体验。",
            },
            {
                "title": "不入耳耳机横评｜塞那 S8S Ultra vs 荣耀亲选耳夹式耳机 2 Pro",
                "author": "数码趣分享",
                "url": "https://zhuanlan.zhihu.com/p/2108115086653001959",
                "summary": "摘要中的反例自述：小耳型戴眼镜，偏大耳夹连续约 3–4 小时出现压迫感。疑似推广对比稿，不采纳品牌优劣结论。",
            },
        ],
    },
}


SEARCH_URL = "https://developer.zhihu.com/api/v1/content/zhihu_search"
_cache = {}
_lock = Lock()


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = build_opener(_NoRedirect())


def available_topics(facts):
    return [
        {"id": node_id, "label": topic["label"]}
        for node_id, topic in TOPICS.items()
        if (topic.get("fact") and facts.get(topic["fact"]) is True)
        or (topic.get("fact_any_answered") and facts.get(topic["fact_any_answered"]) is not None)
    ]


def _excerpt(value):
    plain = " ".join(re.sub(r"<[^>]*>", " ", unescape(str(value or ""))).split())
    return plain[:120] + ("…" if len(plain) > 120 else "")


def _request_results(query, secret):
    request = Request(f"{SEARCH_URL}?{urlencode({'Query': query, 'Count': 5})}", headers={
        "Authorization": f"Bearer {secret}",
        "X-Request-Timestamp": str(int(time.time())),
        "Content-Type": "application/json",
    })
    with _opener.open(request, timeout=4) as response:
        payload = json.loads(response.read(512 * 1024))
    if payload["Code"] != 0:
        return ("rate_limited" if payload["Code"] == 30001 else "unavailable"), []

    results = []
    seen = set()
    for item in payload["Data"]["Items"]:
        url = item.get("Url", "")
        link = urlsplit(url)
        title = _excerpt(item.get("Title"))
        if (link.scheme != "https" or link.netloc not in {"www.zhihu.com", "zhuanlan.zhihu.com"}
                or not link.path.startswith(("/question/", "/p/")) or not title
                or (link.netloc, link.path) in seen):
            continue
        seen.add((link.netloc, link.path))
        results.append({"title": title, "author": _excerpt(item.get("AuthorName")), "url": url,
                        "summary": _excerpt(item.get("ContentText"))})
    return ("live" if results else "empty"), results[:2]


def read_topic(topic_id):
    topic = TOPICS[topic_id]
    secret = os.environ.get("ZHIHU_ACCESS_SECRET", "").strip()
    status, results = "unconfigured", []
    if secret:
        with _lock:
            expires, status, results = _cache.get(topic_id, (0, "unavailable", []))
            if expires > time.monotonic():
                status = "cached" if status == "live" else status
            else:
                try:
                    status, results = _request_results(topic["query"], secret)
                except (OSError, ValueError, TypeError, AttributeError, KeyError):
                    status, results = "unavailable", []
                ttl = 900 if status in {"live", "empty"} else 30
                _cache[topic_id] = (time.monotonic() + ttl, status, results)
    return {"status": status, "guide": topic["guide"], "evidence_note": topic["evidence_note"],
            "reference": topic["reference"], "related_references": topic.get("related_references", []),
            "results": results}
