"""分位数抽样、极端情况、成功概率。

一条影响的数值写成 1 个数或 3 个数。3 个数是低、中、高，
含义是 10%、50%、90% 分位。抽样时在三个分位之间对分位函数做线性插值，
两端按相邻一段的斜率外推到 0% 和 100%。
"""

import math


def _finite(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def as_points(spec):
    """把 1 个数或 3 个数整理成 (低, 中, 高)。"""
    if isinstance(spec, bool):
        raise ValueError("数值要写成 1 个数或 3 个数")
    if isinstance(spec, (int, float)):
        if not math.isfinite(spec):
            raise ValueError("数值不能是 NaN 或无穷大")
        v = float(spec)
        return (v, v, v)
    if isinstance(spec, (list, tuple)) and all(
        isinstance(x, (int, float)) and not isinstance(x, bool) for x in spec
    ):
        if not all(_finite(x) for x in spec):
            raise ValueError("数值不能是 NaN 或无穷大")
        if len(spec) == 1:
            v = float(spec[0])
            return (v, v, v)
        if len(spec) == 3:
            lo, mid, hi = (float(x) for x in spec)
            if not lo <= mid <= hi:
                raise ValueError("低、中、高要从小到大写")
            return (lo, mid, hi)
    raise ValueError("数值要写成 1 个数或 3 个数")


def widen(pts, factor):
    """把低、高两端到中值的距离乘上 factor，原来不跨零的仍然不跨零。"""
    lo, mid, hi = pts
    new_lo = mid - (mid - lo) * factor
    new_hi = mid + (hi - mid) * factor
    if lo >= 0 and new_lo < 0:
        new_lo = 0.0
    if hi <= 0 and new_hi > 0:
        new_hi = 0.0
    return (new_lo, mid, new_hi)


def quantile(pts, u, clamp=True):
    """分位函数，u 在 0 到 1 之间。

    clamp 为真时，全为正的影响不会抽出负数，全为负的不会抽出正数。
    增长率、通胀这类本来就可以跨零的量用 clamp=False。
    """
    lo, mid, hi = pts
    if u <= 0.5:
        v = mid + (u - 0.5) * (mid - lo) / 0.4
    else:
        v = mid + (u - 0.5) * (hi - mid) / 0.4
    if clamp:
        if lo >= 0 and v < 0:
            return 0.0
        if hi <= 0 and v > 0:
            return 0.0
    return v


def draw(rng, pts, clamp=True):
    """从 (低, 中, 高) 里抽一个值。三个数相同时不消耗随机数。"""
    if pts[0] == pts[2]:
        return pts[1]
    return quantile(pts, rng.random(), clamp)


def draw_effect_value(rng, pts, success=None, extremes=None):
    """抽一条影响这一次的取值，返回 (实际取值, 不含极端情况的取值)。

    顺序是：先掷极端情况（概率是绝对概率，按列表顺序累计），
    没命中再掷成功概率，不成功为 0，成功则从主体分布里抽。
    """
    hit = None
    if extremes:
        u = rng.random()
        acc = 0.0
        for ex in extremes:
            acc += ex["prob"]
            if u < acc:
                hit = float(ex["value"])
                break
    ok = True
    if success is not None:
        ok = rng.random() < success
    plain = draw(rng, pts) if ok else 0.0
    if hit is not None:
        return hit, plain
    return plain, plain
