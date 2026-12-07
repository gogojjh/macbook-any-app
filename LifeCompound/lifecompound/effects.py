"""三种影响形状（一次性、持续、复利）按月推演。"""

import math

from . import sampling
from .params import MissingParam, is_empty

INDICATORS = ("health", "money", "time", "honor", "relation", "joy", "growth", "team")
INDICATOR_NAMES = {
    "health": "健康", "money": "金钱", "time": "可支配时间", "honor": "科研荣誉",
    "relation": "关系", "joy": "体验与心情", "growth": "能力成长", "team": "团队与学生",
}
SHAPES = ("once", "recurring", "compound")
SHAPE_NAMES = {"once": "一次性", "recurring": "持续", "compound": "复利"}


def compile_effect(effect, profile, pvals, widen=None):
    """把选择文件里的一条影响整理成推演用的形式，补上默认值。

    widen 是 {指标: 倍数}，来自对账校准，用来放宽低、高两端。
    """
    indicator = effect["indicator"]
    shape = effect["shape"]
    money = indicator == "money"
    pts = sampling.as_points(effect["value_per_year"] if shape == "recurring" else effect["value"])
    factor = (widen or {}).get(indicator)
    if factor:
        pts = sampling.widen(pts, factor)

    rate = None
    rate_explicit = effect.get("rate") is not None
    if rate_explicit:
        rate = sampling.as_points(effect["rate"])
    elif shape == "compound" and not money and pvals.get("rate." + indicator) is not None:
        rate = sampling.as_points(pvals["rate." + indicator])

    fade = None
    if shape == "recurring":
        if "fade_months" in effect:
            fade = effect["fade_months"] or None
        elif indicator == "joy":
            fade = pvals.get("joy_fade_months") or None

    alloc = None
    if money:
        if effect.get("bucket"):
            alloc = ((effect["bucket"], 1.0),)
        else:
            alloc = tuple(sorted((b, s) for b, s in profile.get("allocation", {}).items() if s > 0))
        grows = pts[2] > 0 and shape in ("compound", "recurring")
        if grows and is_empty(pvals.get("property_growth")) and any(b == "property" for b, _ in alloc):
            raise MissingParam(["property_growth"])
    wage = bool(effect.get("wage"))
    if wage and pvals.get("wage_growth") is None:
        raise MissingParam(["wage_growth"])

    return {
        "indicator": indicator,
        "shape": shape,
        "money": money,
        "pts": pts,
        "rate": rate,
        "rate_explicit": rate_explicit,
        "fade": fade,
        "alloc": alloc,
        "wage": wage,
        "start": int(effect.get("start_month", 0)),
        "months": effect.get("months"),
        "success": effect.get("success"),
        "extremes": effect.get("extremes") or None,
    }


def values_at(e, x, rate, months, market, saving_rate=0.0, wage_log=0.0):
    """这条影响取值为 x 时，在 months（从小到大的月份列表）各时点的累计分数，不乘权重。

    rate 是这一次模拟抽到的年增长率（没有则为 None）。
    """
    start = e["start"]
    if x == 0.0:
        return [0.0] * len(months)
    if e["shape"] == "once":
        return [x if m >= start else 0.0 for m in months]
    if e["shape"] == "compound":
        if e["money"]:
            if x > 0:
                alloc = e["alloc"]
                return [x * market.growth(alloc, start, m) if m >= start else 0.0 for m in months]
        elif rate and (x > 0 or e["rate_explicit"]):
            base = 1.0 + rate
            return [x * base ** ((m - start) / 12.0) if m >= start else 0.0 for m in months]
        # 代价不增长
        return [x if m >= start else 0.0 for m in months]
    return _recurring(e, x, rate, months, market, saving_rate, wage_log)


def _recurring(e, x, rate, months, market, saving_rate, wage_log):
    """持续型：从 start 月之后每个月产生 x/12，共 months 个月（省略则一直持续）。"""
    start = e["start"]
    limit = e["months"]
    fade = e["fade"]
    counts = []
    for m in months:
        n = max(0, m - start)
        if limit is not None and n > limit:
            n = limit
        counts.append(n)
    flow = x / 12.0
    if e["money"] and e["wage"]:
        step = math.exp((wage_log - market.log_cpi) / 12.0)
    elif rate:
        step = (1.0 + rate) ** (1.0 / 12.0)
    else:
        step = 1.0
    invest = e["money"] and x > 0 and saving_rate > 0

    if not fade and not invest:
        if step == 1.0:
            return [flow * n for n in counts]
        return [flow * (step ** n - 1.0) / (step - 1.0) for n in counts]

    # 逐月累加：存下来的部分进入资产桶，从到手的那个月起增长，其余按面值计入。
    lvs = [(share, market.levels(bucket)) for bucket, share in e["alloc"]] if invest else []
    units = [0.0] * len(lvs)
    face = 0.0
    weight = 1.0
    k = 0
    out = []
    for m, n in zip(months, counts):
        while k < n:
            f = flow * weight
            if fade:
                f *= max(0.0, 1.0 - k / float(fade))
            if invest:
                face += f * (1.0 - saving_rate)
                t = start + k + 1
                for i, (share, lv) in enumerate(lvs):
                    units[i] += f * saving_rate * share / lv[t]
            else:
                face += f
            weight *= step
            k += 1
        total = face
        for i, (share, lv) in enumerate(lvs):
            total += units[i] * lv[m]
        out.append(total)
    return out
