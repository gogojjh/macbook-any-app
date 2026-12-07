"""选择文件、个人资料和参数库的校验，错误信息用中文并指明位置。"""

import datetime
import math
import re

from . import sampling
from .effects import INDICATORS, SHAPES
from .money import BUCKETS

VALUE_FIELD = {"once": "value", "compound": "value", "recurring": "value_per_year"}


def _number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _whole(x):
    return isinstance(x, int) and not isinstance(x, bool)


def is_date(text):
    """严格的 YYYY-MM-DD，且是真实存在的日期。"""
    if not (isinstance(text, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text)):
        return False
    try:
        datetime.date.fromisoformat(text)
        return True
    except (TypeError, ValueError):
        return False


def effect_errors(effect):
    """一条影响的问题列表，没有问题时为空。"""
    if not isinstance(effect, dict):
        return ["要写成一个对象"]
    errs = []
    indicator = effect.get("indicator")
    shape = effect.get("shape")
    if indicator not in INDICATORS:
        errs.append("未知指标 %s，可用的有 %s" % (indicator, "、".join(INDICATORS)))
    if shape not in SHAPES:
        errs.append("未知形状 %s，可用的有 %s" % (shape, "、".join(SHAPES)))
    else:
        field = VALUE_FIELD[shape]
        other = "value" if field == "value_per_year" else "value_per_year"
        if field not in effect:
            errs.append("缺少 %s" % field)
        else:
            try:
                sampling.as_points(effect[field])
            except ValueError as e:
                errs.append("%s：%s" % (field, e))
        if other in effect:
            errs.append("形状是 %s 时用 %s，不用 %s" % (shape, field, other))

    if effect.get("rate") is not None:
        if shape == "once":
            errs.append("一次性影响不能写 rate")
        elif indicator == "money" and shape == "compound":
            errs.append("金钱的复利由资产桶决定，不要写 rate")
        else:
            try:
                if sampling.as_points(effect["rate"])[0] <= -1:
                    errs.append("rate 不能小于等于 -1")
            except ValueError as e:
                errs.append("rate：%s" % e)

    success = effect.get("success")
    if success is not None and not (_number(success) and 0 <= success <= 1):
        errs.append("成功概率 success 要在 0 到 1 之间")

    extremes = effect.get("extremes")
    if extremes is not None:
        if not isinstance(extremes, list) or len(extremes) > 2:
            errs.append("极端情况 extremes 最多写 2 个")
        else:
            total = 0.0
            for ex in extremes:
                if not (isinstance(ex, dict) and _number(ex.get("prob")) and _number(ex.get("value"))):
                    errs.append("极端情况要写概率 prob 和分值 value")
                elif not 0 < ex["prob"] <= 1:
                    errs.append("极端情况的概率要在 0 到 1 之间")
                else:
                    total += ex["prob"]
            if total > 1 + 1e-9:
                errs.append("极端情况的概率之和超过了 1")

    start = effect.get("start_month")
    if start is not None and not (_whole(start) and start >= 0):
        errs.append("start_month 要是不小于 0 的整数")
    months = effect.get("months")
    if months is not None:
        if shape != "recurring":
            errs.append("只有持续型影响才能写 months")
        elif not (_whole(months) and months > 0):
            errs.append("months 要是大于 0 的整数")
    fade = effect.get("fade_months")
    if fade is not None:
        if shape != "recurring":
            errs.append("只有持续型影响才能写 fade_months")
        elif not (_whole(fade) and fade >= 0):
            errs.append("fade_months 要是不小于 0 的整数")
    if effect.get("bucket") is not None:
        if indicator != "money":
            errs.append("只有金钱才能指定资产桶 bucket")
        elif effect["bucket"] not in BUCKETS:
            errs.append("未知资产桶 %s，可用的有 %s" % (effect["bucket"], "、".join(BUCKETS)))
    wage = effect.get("wage")
    if wage is not None and not isinstance(wage, bool):
        errs.append("wage 要写 true 或 false")
    elif wage and not (indicator == "money" and shape == "recurring"):
        errs.append("只有持续型的金钱影响才能写 wage")
    elif wage and effect.get("rate") is not None:
        errs.append("写了 wage 时按工资增长率计算，不要再写 rate")
    return errs


def decision_errors(decision):
    """选择文件的问题列表，没有问题时为空。"""
    if not isinstance(decision, dict):
        return ["选择文件要是一个 JSON 对象"]
    errs = []
    if not (isinstance(decision.get("title"), str) and decision["title"].strip()):
        errs.append("缺少标题 title")
    if not is_date(decision.get("date")):
        errs.append("日期 date 要写成 YYYY-MM-DD")
    if decision.get("seed") is not None and not _whole(decision["seed"]):
        errs.append("种子 seed 要是整数")
    runs = decision.get("runs")
    if runs is not None and not (_whole(runs) and runs > 0):
        errs.append("模拟次数 runs 要是正整数")
    widen = decision.get("widen")
    if widen is not None and not (isinstance(widen, dict) and all(
            k in INDICATORS and _number(v) and v > 0 for k, v in widen.items())):
        errs.append("放宽倍数 widen 要写成 {指标: 大于 0 的倍数}，指标只能是八个指标之一")
    options = decision.get("options")
    if not isinstance(options, list) or len(options) < 2:
        errs.append("至少要有两个选项，只有一件事时加一个“不做”")
        return errs
    names = []
    for n, opt in enumerate(options, 1):
        name = opt.get("name") if isinstance(opt, dict) else None
        if not (isinstance(name, str) and name.strip()):
            errs.append("第 %d 个选项缺少名称 name" % n)
            continue
        if name != name.strip():
            errs.append("选项名称「%s」前后不能有空格" % name)
        if name in names:
            errs.append("选项名称「%s」重复了" % name)
        names.append(name)
        notes = opt.get("notes")
        if notes is not None and not (isinstance(notes, list) and all(isinstance(t, str) for t in notes)):
            errs.append("选项「%s」的备注 notes 要是字符串的列表" % name)
        effects = opt.get("effects", [])
        if not isinstance(effects, list):
            errs.append("选项「%s」的 effects 要是一个列表" % name)
            continue
        for k, effect in enumerate(effects, 1):
            for msg in effect_errors(effect):
                errs.append("选项「%s」第 %d 条影响：%s" % (name, k, msg))
    chosen = decision.get("chosen")
    if chosen is not None and chosen not in names:
        errs.append("chosen 写的「%s」不在选项里" % chosen)
    if decision.get("chosen_date") is not None and not is_date(decision["chosen_date"]):
        errs.append("选定日期 chosen_date 要写成 YYYY-MM-DD")
    errs.extend(_review_errors(decision, names, options))
    return errs


def _review_errors(decision, names, options):
    """对账记录 reviews 的问题列表，结构和 ledger.add_review 写出来的一致。"""
    reviews = decision.get("reviews")
    if reviews is None:
        return []
    if not isinstance(reviews, list):
        return ["对账记录 reviews 要是一个列表"]
    if not reviews:
        return []
    errs = []
    chosen = decision.get("chosen")
    if not chosen:
        errs.append("有对账记录时要先有 chosen")
    # 已选选项的影响条数，chosen 不合法时为 None（只查序号不小于 1）
    limit = None
    if chosen in names:
        for opt in options:
            if isinstance(opt, dict) and opt.get("name") == chosen:
                effects = opt.get("effects", [])
                limit = len(effects) if isinstance(effects, list) else None
                break
    for n, rec in enumerate(reviews, 1):
        if not isinstance(rec, dict):
            errs.append("第 %d 次对账记录要是一个 JSON 对象" % n)
            continue
        if not is_date(rec.get("date")):
            errs.append("第 %d 次对账记录的 date 要写成 YYYY-MM-DD" % n)
        month = rec.get("month")
        if not (_whole(month) and month >= 0):
            errs.append("第 %d 次对账记录的 month 要是不小于 0 的整数" % n)
        if rec.get("note") is not None and not isinstance(rec["note"], str):
            errs.append("第 %d 次对账记录的 note 要是文字" % n)
        items = rec.get("items")
        if not isinstance(items, list) or not items:
            errs.append("第 %d 次对账记录的 items 要是非空的列表" % n)
            continue
        for k, item in enumerate(items, 1):
            where = "第 %d 次对账记录第 %d 项" % (n, k)
            if not isinstance(item, dict):
                errs.append(where + "要是一个 JSON 对象")
                continue
            effect = item.get("effect")
            if not (_whole(effect) and effect >= 1 and (limit is None or effect <= limit)):
                errs.append(where + "的 effect 要是已选选项里影响的序号")
            if item.get("indicator") not in INDICATORS:
                errs.append(where + "的 indicator 不是八个指标之一")
            for field in ("actual", "pred_mean", "pred_median", "pred_p10", "pred_p90"):
                if not _number(item.get(field)):
                    errs.append(where + "的 %s 要是一个数" % field)
    return errs


def profile_errors(profile):
    """个人资料的问题列表，没有问题时为空。"""
    if not isinstance(profile, dict):
        return ["profile.json 要是一个 JSON 对象"]
    errs = []
    if not _whole(profile.get("birth_year")):
        errs.append("还没填出生年 birth_year")
    income = profile.get("annual_income")
    if not (_number(income) and income > 0):
        errs.append("还没填年收入 annual_income")
    if not _whole(profile.get("base_year")):
        errs.append("还没填基准年 base_year")
    saving = profile.get("saving_rate")
    if not (_number(saving) and 0 <= saving <= 1):
        errs.append("储蓄率 saving_rate 要在 0 到 1 之间")
    alloc = profile.get("allocation")
    if not isinstance(alloc, dict) or not alloc:
        errs.append("还没填资产配置比例 allocation")
    else:
        bad = [b for b in alloc if b not in BUCKETS]
        if bad:
            errs.append("未知资产桶 %s，可用的有 %s" % ("、".join(bad), "、".join(BUCKETS)))
        elif not all(_number(s) and s >= 0 for s in alloc.values()):
            errs.append("资产配置比例不能是负数")
        elif abs(sum(alloc.values()) - 1.0) > 0.001:
            errs.append("资产配置比例之和要等于 1")
    weights = profile.get("weights", {})
    if not isinstance(weights, dict) or any(
        k not in INDICATORS or not _number(v) or v < 0 for k, v in weights.items()
    ):
        errs.append("权重 weights 只能写八个指标，数值不能是负数")
    if profile.get("cadence") not in ("month", "year"):
        errs.append("对账节奏 cadence 要写 month 或 year")
    horizons = profile.get("horizons")
    horizons_ok = isinstance(horizons, list) and bool(horizons) and all(
        _number(y) and y > 0 for y in horizons)
    if not horizons_ok:
        errs.append("时点 horizons 要是一组大于 0 的年数")
    rank = profile.get("rank_horizon", 10)
    if "rank_horizon" in profile and not (_number(rank) and rank > 0):
        errs.append("排名时点 rank_horizon 要是大于 0 的年数")
    elif horizons_ok and int(round(rank * 12)) not in {int(round(y * 12)) for y in horizons}:
        errs.append("排名时点 rank_horizon（不写就是 10）要是 horizons 里的一个年数")
    hours = profile.get("hours_per_point")
    if not (_number(hours) and hours > 0):
        errs.append("hours_per_point 要大于 0")
    return errs


# ---------- 参数库 ----------

# 计算用到的参数，按 money.py、effects.py、simulate.py 里的实际用法分类：
#   points      走 sampling.as_points：1 个数，或 1 个、3 个从低到高的数组成的列表
#   log         走 math.log(1 + x)：单个有限数，大于 -1
#   volatility  走 float(x) 当波动率：单个有限数，不小于 0
#   returns     index_returns：数的列表，可以为空，每个都大于 -1
#   fade        joy_fade_months：不小于 0 的数，0 和 null 都表示不消退
# 第二项是允许的“没填”写法：NONE 只允许 null，EMPTY 允许 null 和空列表，
# 代码里都把它当作没填；False 表示必须有值。
# 不在表里、也不以 rate. 开头的键是参考资料，只要求不含 NaN 和无穷大。
NONE = "null"
EMPTY = "null 或 []"
PARAM_RULES = {
    "inflation": ("points", False),
    "fx_deposit_rate_long": ("points", False),
    "property_growth": ("points", EMPTY),
    "rmb_deposit_rate": ("log", False),
    "fx_deposit_rate_now": ("log", False),
    "index_center": ("log", False),
    "wage_growth": ("log", NONE),
    "fx_volatility": ("volatility", False),
    "index_volatility": ("volatility", False),
    "index_returns": ("returns", NONE),
    "joy_fade_months": ("fade", NONE),
}
# rate.<指标>：effects.compile_effect 在值不是 null 时才用 as_points 读取，空列表会报错。
RATE_RULE = ("points", NONE)


def _finite_json(x):
    """JSON 里任何层级都没有 NaN 和无穷大。"""
    if isinstance(x, float):
        return math.isfinite(x)
    if isinstance(x, list):
        return all(_finite_json(v) for v in x)
    if isinstance(x, dict):
        return all(_finite_json(v) for v in x.values())
    return True


def param_rule(key):
    """参数的类型规则 (类别, 允许的没填写法)，参考资料类返回 None。"""
    if key in PARAM_RULES:
        return PARAM_RULES[key]
    if isinstance(key, str) and key.startswith("rate."):
        return RATE_RULE
    return None


def param_value_errors(key, value):
    """一个参数的数值的问题列表，没有问题时为空。"""
    if not _finite_json(value):
        return ["数值不能含 NaN 或无穷大"]
    rule = param_rule(key)
    if rule is None:
        return []
    kind, empty = rule
    if (value is None and empty) or (value == [] and empty == EMPTY):
        return []
    nullable = "，或 %s" % empty if empty else ""
    if kind == "points":
        try:
            sampling.as_points(value)
        except ValueError as e:
            return ["%s（1 个数，或 1 个、3 个从低到高的数组成的列表%s）" % (e, nullable)]
        return []
    if kind == "log":
        if not (_number(value) and value > -1):
            return ["要写成一个大于 -1 的数" + nullable]
    elif kind == "volatility":
        if not (_number(value) and value >= 0):
            return ["要写成一个不小于 0 的数"]
    elif kind == "returns":
        if not (isinstance(value, list) and all(_number(r) and r > -1 for r in value)):
            return ["要写成数的列表，每个都大于 -1，可以为空" + nullable]
    elif kind == "fade":
        if not (_number(value) and value >= 0):
            return ["要写成不小于 0 的月数" + nullable]
    return []


def params_errors(doc):
    """参数库 params.json 的问题列表，没有问题时为空。每条都指明是哪个参数。"""
    if not isinstance(doc, dict):
        return ["params.json 要是一个 JSON 对象"]
    table = doc.get("params")
    if not isinstance(table, dict):
        return ["params.json 里的 params 要是一个对象"]
    errs = []
    for key in sorted(table):
        p = table[key]
        where = "参数 %s：" % key
        if not isinstance(p, dict):
            errs.append(where + "要写成一个对象")
            continue
        if "value" not in p:
            errs.append(where + "缺少 value")
        else:
            errs.extend(where + msg for msg in param_value_errors(key, p["value"]))
        if not is_date(p.get("checked")):
            errs.append(where + "核实日期 checked 要写成 YYYY-MM-DD")
        valid = p.get("valid_days")
        if not (_number(valid) and valid > 0):
            errs.append(where + "有效天数 valid_days 要是大于 0 的数")
        if not isinstance(p.get("source"), str):
            errs.append(where + "来源 source 要是字符串")
        if "history" in p and not isinstance(p["history"], list):
            errs.append(where + "历史 history 要是一个列表")
    return errs
