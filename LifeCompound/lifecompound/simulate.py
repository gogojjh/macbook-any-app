"""蒙特卡洛：共用行情路径，输出各时点的分布、分项和胜出概率。"""

import math
import random

from . import effects, money, sampling
from .effects import INDICATORS

DEFAULT_RUNS = 20000
FORECAST_RUNS = 2000
# 抽到的年增长率不低于这个值，免得低端外推到 -1 以下后开分数次方得到复数。
RATE_FLOOR = -0.99
# 判断“被压制”的容差：差值在 SAME_SE 倍标准误以内算相同，
# 超过 LOWER_SE 倍才算更低（八个指标一起比，要防止偶然的差异）。
SAME_SE = 2.0
LOWER_SE = 4.0


def horizon_months(profile):
    return sorted(int(round(y * 12)) for y in profile.get("horizons", [1, 3, 5, 8, 10]))


def summarize(samples):
    """期望、中位数、最差一成（10% 分位）、最好一成（90% 分位）。"""
    s = sorted(samples)
    return {"mean": sum(s) / len(s), "median": _pick(s, 0.5), "p10": _pick(s, 0.1), "p90": _pick(s, 0.9)}


def _pick(s, p):
    pos = p * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def _setup(decision, profile, pvals, months, widen):
    if widen is None:
        widen = decision.get("widen")
    years = max(1, int(math.ceil(max(months) / 12.0)))
    return {
        "prep": money.prepare(pvals, years),
        "compiled": [
            [effects.compile_effect(e, profile, pvals, widen) for e in opt.get("effects", [])]
            for opt in decision["options"]
        ],
        "weights": {k: float(profile.get("weights", {}).get(k, 1)) for k in INDICATORS},
        "saving": float(profile.get("saving_rate", 0.0)),
        "wage_log": math.log(1.0 + (pvals.get("wage_growth") or 0.0)),
        "seed": decision.get("seed", 0),
    }


def _draw(rng, e):
    """抽这条影响这一次的取值、不含极端情况的取值、年增长率。"""
    x, plain = sampling.draw_effect_value(rng, e["pts"], e["success"], e["extremes"])
    rate = None
    if e["rate"] is not None:
        rate = max(RATE_FLOOR, sampling.draw(rng, e["rate"], clamp=False))
    return x, plain, rate


def run(decision, profile, pvals, months=None, runs=None, widen=None):
    """计算一个选择。返回各选项在各时点的分布、十年分项、排名和两两胜出概率。"""
    months = sorted(months) if months else horizon_months(profile)
    rank_month = int(round(profile.get("rank_horizon", 10) * 12))
    if rank_month not in months:
        rank_month = months[-1]
    ri = months.index(rank_month)
    runs = runs or decision.get("runs") or DEFAULT_RUNS
    ctx = _setup(decision, profile, pvals, months, widen)
    compiled, weights = ctx["compiled"], ctx["weights"]
    saving, wage_log = ctx["saving"], ctx["wage_log"]
    n_opt, n_h = len(compiled), len(months)

    market_rng = random.Random("%s-market" % ctx["seed"])
    option_rngs = [random.Random("%s-option-%d" % (ctx["seed"], i)) for i in range(n_opt)]
    totals = [[[0.0] * runs for _ in range(n_h)] for _ in range(n_opt)]
    plain_sum = [0.0] * n_opt
    ind_sum = [dict.fromkeys(INDICATORS, 0.0) for _ in range(n_opt)]
    ind_sq = [dict.fromkeys(INDICATORS, 0.0) for _ in range(n_opt)]
    eff_sum = [[[0.0] * n_h for _ in effs] for effs in compiled]

    for r in range(runs):
        market = money.Market(market_rng, ctx["prep"])
        for i, effs in enumerate(compiled):
            rng = option_rngs[i]
            tot = [0.0] * n_h
            plain_total = 0.0
            per_ind = {}
            for j, e in enumerate(effs):
                x, plain, rate = _draw(rng, e)
                vals = effects.values_at(e, x, rate, months, market, saving, wage_log)
                w = weights[e["indicator"]]
                acc = eff_sum[i][j]
                for h in range(n_h):
                    acc[h] += vals[h]
                    tot[h] += w * vals[h]
                per_ind[e["indicator"]] = per_ind.get(e["indicator"], 0.0) + w * vals[ri]
                if plain == x:
                    plain_total += w * vals[ri]
                else:
                    plain_total += w * effects.values_at(
                        e, plain, rate, (rank_month,), market, saving, wage_log)[0]
            for h in range(n_h):
                totals[i][h][r] = tot[h]
            plain_sum[i] += plain_total
            for ind, v in per_ind.items():
                ind_sum[i][ind] += v
                ind_sq[i][ind] += v * v

    options = []
    for i, opt in enumerate(decision["options"]):
        horizons = []
        for h, m in enumerate(months):
            row = {"month": m, "years": m / 12.0}
            row.update(summarize(totals[i][h]))
            horizons.append(row)
        options.append({
            "name": opt["name"],
            "horizons": horizons,
            "by_indicator": {ind: ind_sum[i][ind] / runs for ind in INDICATORS},
            "mean_no_extremes": plain_sum[i] / runs,
            "effect_means": [[s / runs for s in acc] for acc in eff_sum[i]],
            "dominated_by": [],
        })

    def score(i):
        return options[i]["horizons"][ri]["mean"]

    order = sorted(range(n_opt), key=lambda i: (-score(i), i))
    for place, i in enumerate(order):
        options[i]["rank"] = place + 1

    win = [[0.5] * n_opt for _ in range(n_opt)]
    for a in range(n_opt):
        for b in range(a + 1, n_opt):
            ta, tb = totals[a][ri], totals[b][ri]
            wins = 0.0
            for r in range(runs):
                if ta[r] > tb[r]:
                    wins += 1.0
                elif ta[r] == tb[r]:
                    wins += 0.5
            win[a][b] = wins / runs
            win[b][a] = 1.0 - wins / runs

    for a in range(n_opt):
        for b in range(n_opt):
            if a != b and _dominated(ind_sum[a], ind_sq[a], ind_sum[b], ind_sq[b], runs):
                options[a]["dominated_by"].append(options[b]["name"])

    return {
        "months": months,
        "rank_month": rank_month,
        "runs": runs,
        "order": [options[i]["name"] for i in order],
        "options": options,
        "win_prob": win,
    }


def _dominated(sum_a, sq_a, sum_b, sq_b, runs):
    """甲在每个指标上的期望都不高于乙，且至少一个指标更低。

    两个期望都来自抽样：高出不到 SAME_SE 倍标准误算“不高于”，
    低了超过 LOWER_SE 倍标准误才算“更低”。
    """
    lower = False
    for ind in INDICATORS:
        mean_a, mean_b = sum_a[ind] / runs, sum_b[ind] / runs
        var_a = max(0.0, sq_a[ind] / runs - mean_a * mean_a)
        var_b = max(0.0, sq_b[ind] / runs - mean_b * mean_b)
        se = math.sqrt((var_a + var_b) / runs)
        if mean_a - mean_b > SAME_SE * se + 1e-9:
            return False
        if mean_b - mean_a > LOWER_SE * se + 1e-9:
            lower = True
    return lower


def effect_forecast(decision, option_index, profile, pvals, months, runs=None, widen=None):
    """一个选项里每条影响在各月份的预测（不乘权重）。

    返回 [[{mean, median, p10, p90}, ...每个月份], ...每条影响]，供对账和累计总分使用。
    """
    months = sorted(months)
    runs = runs or FORECAST_RUNS
    ctx = _setup(decision, profile, pvals, months, widen)
    effs = ctx["compiled"][option_index]
    market_rng = random.Random("%s-market" % ctx["seed"])
    rng = random.Random("%s-option-%d" % (ctx["seed"], option_index))
    samples = [[[0.0] * runs for _ in months] for _ in effs]
    for r in range(runs):
        market = money.Market(market_rng, ctx["prep"])
        for j, e in enumerate(effs):
            x, _, rate = _draw(rng, e)
            vals = effects.values_at(e, x, rate, months, market, ctx["saving"], ctx["wage_log"])
            for h in range(len(months)):
                samples[j][h][r] = vals[h]
    return [[summarize(per_month) for per_month in per_effect] for per_effect in samples]
