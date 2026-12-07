"""一年预估：一笔钱放进某个资产桶，一年后比今天多出多少元。

只算不写：不读个人资料，不写任何文件，也不进总分。
结果是按参数库里的假设算出的情景区间，不是预测。
"""

import math
import random

from . import money
from .params import MissingParam, is_empty
from .simulate import DEFAULT_RUNS, summarize

# 亏损小于本金的这个比例时当作不赚不亏，免得浮点误差被算成亏本。
LOSS_TOLERANCE = 1e-9


def _buckets(pvals, buckets):
    has_property = not is_empty(pvals.get("property_growth"))
    if not buckets:
        return [b for b in money.BUCKETS if b != "property" or has_property]
    chosen = []
    for b in buckets:
        if b not in money.BUCKETS:
            raise ValueError("没有这个资产桶：%s，可以用的是 %s" % (b, "、".join(money.BUCKETS)))
        if b not in chosen:
            chosen.append(b)
    if "property" in chosen and not has_property:
        raise MissingParam(["property_growth"])
    return chosen


def _stats(gains, amount):
    out = summarize(gains)
    out["loss_prob"] = sum(1 for g in gains if g < -LOSS_TOLERANCE * amount) / float(len(gains))
    return out


def run(pvals, amount, buckets=None, runs=None, seed=0):
    """amount 元放进各个桶一年后的收益分布。

    每个桶给两种口径：nominal 是账面上多出来的钱，real 再扣掉通胀。
    外币定存和指数的这两种口径都换回人民币计，已经含汇率变动。它们另有 no_fx：
    按外币本身计的账面数，用今天的汇率折成元，不含汇率变动，也不扣通胀。
    同一次模拟里各个桶共用一条行情路径。
    """
    amount = float(amount)
    if not math.isfinite(amount) or amount <= 0:
        raise ValueError("金额要是大于 0 的数，现在是 %g" % amount)
    runs = DEFAULT_RUNS if runs is None else runs
    if runs <= 0:
        raise ValueError("--runs 要是正整数，现在是 %d" % runs)
    chosen = _buckets(pvals, buckets)
    prep = money.prepare(pvals, 1)
    rng = random.Random("preview-%s" % seed)
    nominal = {b: [0.0] * runs for b in chosen}
    real = {b: [0.0] * runs for b in chosen}
    no_fx = {b: [0.0] * runs for b in chosen if b in money.FOREIGN_BUCKETS}
    for r in range(runs):
        market = money.Market(rng, prep)
        price = 1.0 + market.inflation
        rate = math.exp(market.fx_steps[0])
        for b in chosen:
            factor = market.growth(((b, 1.0),), 0, 12)
            real[b][r] = amount * (factor - 1.0)
            nominal[b][r] = amount * (factor * price - 1.0)
            if b in no_fx:
                no_fx[b][r] = amount * (factor * price / rate - 1.0)
    rows = []
    for b in chosen:
        row = {"bucket": b, "name": money.BUCKET_NAMES[b],
               "nominal": _stats(nominal[b], amount), "real": _stats(real[b], amount)}
        if b in no_fx:
            row["no_fx"] = _stats(no_fx[b], amount)
        rows.append(row)
    return {"amount": amount, "runs": runs, "seed": seed, "rows": rows}
