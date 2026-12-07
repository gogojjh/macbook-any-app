"""资产桶、汇率、通胀：把钱折算成今天的购买力。

每次模拟生成一条行情路径（Market），同一次模拟里所有选项共用它。
"""

import math

from . import sampling
from .params import is_empty, require

BUCKETS = ("rmb_deposit", "fx_deposit", "index", "property")
BUCKET_NAMES = {"rmb_deposit": "人民币存款", "fx_deposit": "外币定存", "index": "指数", "property": "房产"}
# 以外币计价的桶，换回人民币时要乘上汇率变动。
FOREIGN_BUCKETS = ("fx_deposit", "index")
BASE_KEYS = ("inflation", "rmb_deposit_rate", "fx_deposit_rate_now", "fx_deposit_rate_long",
             "fx_volatility", "index_center", "index_volatility")


def prepare(pvals, years):
    """把参数整理成模拟用的形式，只做一次。years 是要推演的整年数。"""
    require(pvals, BASE_KEYS)
    centre = math.log(1.0 + pvals["index_center"])
    returns = pvals.get("index_returns") or []
    index_logs = None
    if len(returns) >= 5:
        raw = [math.log(1.0 + r) for r in returns]
        shift = centre - sum(raw) / len(raw)
        index_logs = [x + shift for x in raw]
    prop = pvals.get("property_growth")
    return {
        "years": years,
        "inflation": sampling.as_points(pvals["inflation"]),
        "rmb": math.log(1.0 + pvals["rmb_deposit_rate"]),
        "fx_now": math.log(1.0 + pvals["fx_deposit_rate_now"]),
        "fx_long": sampling.as_points(pvals["fx_deposit_rate_long"]),
        "fx_sd": float(pvals["fx_volatility"]),
        "index_logs": index_logs,
        "index_centre": centre,
        "index_sd": float(pvals["index_volatility"]),
        "property": None if is_empty(prop) else sampling.as_points(prop),
    }


class Market:
    """一条行情路径：通胀水平，以及各资产桶按今天购买力计的逐月净值。"""

    def __init__(self, rng, prep):
        self.inflation = sampling.quantile(prep["inflation"], rng.random(), clamp=False)
        self.log_cpi = math.log(1.0 + self.inflation)
        fx_long = math.log(1.0 + sampling.quantile(prep["fx_long"], rng.random(), clamp=False))
        u_prop = rng.random()
        prop = None
        if prep["property"] is not None:
            prop = math.log(1.0 + sampling.quantile(prep["property"], u_prop, clamp=False))
        sd = prep["fx_sd"]
        logs = prep["index_logs"]
        steps = {b: [] for b in BUCKETS}
        # 每年汇率变动的对数，正数是外币升值。
        self.fx_steps = []
        for year in range(prep["years"]):
            fx = rng.gauss(-sd * sd / 2.0, sd)
            self.fx_steps.append(fx)
            if logs:
                idx = logs[int(rng.random() * len(logs))]
            else:
                idx = rng.gauss(prep["index_centre"], prep["index_sd"])
            steps["rmb_deposit"].append(prep["rmb"] - self.log_cpi)
            deposit = prep["fx_now"] if year == 0 else fx_long
            steps["fx_deposit"].append(deposit + fx - self.log_cpi)
            steps["index"].append(idx + fx - self.log_cpi)
            if prop is not None:
                steps["property"].append(prop - self.log_cpi)
        self._steps = steps
        self._levels = {}

    def levels(self, bucket):
        """某个桶从第 0 个月到最后一个月的净值，起点是 1，年内按几何方式插值。"""
        lv = self._levels.get(bucket)
        if lv is None:
            lv = [1.0]
            cur = 1.0
            for step in self._steps[bucket]:
                factor = math.exp(step / 12.0)
                for _ in range(12):
                    cur *= factor
                    lv.append(cur)
            self._levels[bucket] = lv
        return lv

    def growth(self, alloc, start, end):
        """按 alloc（(桶, 比例) 的元组）投入的 1 份钱，从 start 月到 end 月变成多少。"""
        total = 0.0
        for bucket, share in alloc:
            lv = self.levels(bucket)
            total += share * lv[end] / lv[start]
        return total
