"""人生路线：把账本和一个选择的模拟结果拼成一页自带数据的网页。"""

import datetime
import json
import os

from . import __version__, ledger, money, simulate
from .effects import INDICATOR_NAMES, INDICATORS

RENDER_RUNS = 4000
MAX_BRANCHES = 4
STEP_MONTHS = 6
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "route.template.html")
MARK = "__DATA__"


def _days(date, today):
    return (datetime.date.fromisoformat(date) - datetime.date.fromisoformat(today)).days


def _r(x):
    return round(float(x), 3)


def pick_fork(decisions):
    """默认画哪个岔路口：最近一个还没定的，没有就画最近一个已选的。"""
    pending = [d for d in decisions if not d.get("chosen")]
    pool = sorted(pending or decisions, key=lambda d: d["date"])
    return pool[-1] if pool else None


def _mid(value):
    if isinstance(value, (list, tuple)):
        return float(value[len(value) // 2])
    return float(value)


def stone(option, weights):
    """石头的大小：负的一次性影响按中间值加起来，是付出后不再变化的代价。"""
    total = 0.0
    for effect in option.get("effects", []):
        if effect["shape"] == "once":
            value = _mid(effect["value"]) * float(weights.get(effect["indicator"], 1))
            if value < 0:
                total += value
    return total


def _fork(decision, profile, pvals, today, base, runs):
    horizons = simulate.horizon_months(profile)
    months = sorted(set(range(0, horizons[-1] + 1, STEP_MONTHS)) | set(horizons))
    result = simulate.run(decision, profile, pvals, months=months, runs=runs)
    ri = months.index(result["rank_month"])
    weights = profile.get("weights", {})
    options = []
    for opt, res in zip(decision["options"], result["options"]):
        rows = res["horizons"]
        options.append({
            "name": res["name"],
            "rank": res["rank"],
            "chosen": decision.get("chosen") == res["name"],
            "final": _r(rows[ri]["mean"]),
            "end": _r(rows[-1]["mean"]),
            "median": _r(rows[ri]["median"]),
            "p10": _r(rows[ri]["p10"]),
            "p90": _r(rows[ri]["p90"]),
            "dominated_by": res["dominated_by"],
            "stone": _r(stone(opt, weights)),
            "by_indicator": {k: _r(res["by_indicator"][k]) for k in INDICATORS},
            "notes": list(opt.get("notes", [])),
            "path": [{"m": r["month"], "mean": _r(r["mean"]), "p10": _r(r["p10"]), "p90": _r(r["p90"])}
                     for r in rows],
            "flags": [{"m": r["month"], "mean": _r(r["mean"])} for r in rows if r["month"] in horizons],
        })
    options.sort(key=lambda o: o["rank"])
    drawn, more = options[:MAX_BRANCHES], options[MAX_BRANCHES:]
    for i, opt in enumerate(more):
        if opt["chosen"]:
            # 选中的那条路一定要画出来，换掉画出来的最后一名。
            drawn[-1], more[i] = opt, drawn[-1]
            more.sort(key=lambda o: o["rank"])
            break
    return {
        "id": decision.get("id", ""),
        "title": decision["title"],
        "date": decision["date"],
        "t": _days(decision["date"], today),
        "chosen": decision.get("chosen"),
        "base": _r(base),
        "rank_month": result["rank_month"],
        "runs": result["runs"],
        "options": drawn,
        "more": [{"name": o["name"], "rank": o["rank"], "final": o["final"]} for o in more],
        "actual": _actual(decision, profile, pvals, today),
    }


def _actual(decision, profile, pvals, today):
    """对过账的选择：每次对账那天的估值连成的线。没对过账就不画。"""
    reviews = [r for r in decision.get("reviews", []) if r["date"] <= today]
    if not decision.get("chosen") or not reviews:
        return []
    dates = [decision["date"]] + [r["date"] for r in reviews]
    if today > dates[-1]:
        dates.append(today)
    return [{"t": _days(d, today),
             "v": _r(ledger.decision_value(decision, profile, pvals, d)["value"])} for d in dates]


def _number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _tier(tier, value):
    """一档锚点。规范写法是 ["事", 分数]，其他写法原样当成文字。"""
    if isinstance(value, (list, tuple)) and len(value) == 2 and isinstance(value[0], str):
        return {"tier": tier, "what": value[0], "points": value[1] if _number(value[1]) else None}
    return {"tier": tier, "what": value if isinstance(value, str) else json.dumps(value, ensure_ascii=False),
            "points": None}


def _anchors(anchors):
    if not isinstance(anchors, dict):
        return []
    out = []
    for key in INDICATORS:
        tiers = anchors.get(key)
        if isinstance(tiers, dict):
            rows = [_tier(str(t), v) for t, v in tiers.items()]
        elif tiers:
            rows = [_tier("", tiers)]
        else:
            rows = []
        if rows:
            out.append({"key": key, "name": INDICATOR_NAMES[key], "tiers": rows})
    return out


def _age_windows(windows, year):
    """只收写成 {"name": ..., "max_age": ...} 的项，其他写法不上页面。"""
    out = []
    for w in windows if isinstance(windows, list) else []:
        if not isinstance(w, dict) or not isinstance(w.get("name"), str) or not _number(w.get("max_age")):
            continue
        last = w.get("last_year") if _number(w.get("last_year")) else None
        out.append({"name": w["name"], "max_age": w["max_age"], "last_year": last,
                    "passed": last is not None and last < year})
    return out


def settings(profile, pvals, today):
    """页面上“初始设置”一块：分数的标尺、权重、锚点和年龄窗口。

    不放年收入的原数和备注。1 分值多少元是页面读分数要用的尺子，所以保留。
    """
    return {
        "point_yuan": _r(float(profile["annual_income"]) / 100.0),
        "point_hours": profile["hours_per_point"],
        "health_year_points": profile["health_year_points"],
        "birth_year": profile.get("birth_year"),
        "base_year": profile.get("base_year"),
        "saving_rate": profile.get("saving_rate"),
        "cadence": profile.get("cadence"),
        "allocation": [{"name": money.BUCKET_NAMES.get(b, b), "share": share}
                       for b, share in (profile.get("allocation") or {}).items()],
        "weights": {k: profile["weights"][k] for k in INDICATORS},
        "anchors": _anchors(profile.get("anchors")),
        "age_windows": _age_windows(pvals.get("age_windows"), int(today[:4])),
    }


def build_data(decisions, snapshots, profile, pvals, today, fork=None, runs=RENDER_RUNS):
    """网页要用的全部数据。fork 是要画成岔路口的那个选择，不给就自动挑。"""
    total = ledger.total(decisions, profile, pvals, today)
    chosen = [d for d in decisions if d.get("chosen")]
    rows = {id(d): row for d, row in zip(chosen, total["decisions"])}
    if fork is None:
        fork = pick_fork(decisions)

    start = min([d["date"] for d in decisions] or [today])
    past = []
    if start < today:
        past.append({"t": _days(start, today), "v": 0.0})
        past += [{"t": _days(s["date"], today), "v": _r(s["total"])}
                 for s in sorted(snapshots, key=lambda s: s["date"]) if start < s["date"] < today]
    past.append({"t": 0, "v": _r(total["total"])})

    signs = []
    for d in chosen:
        if d is fork:
            continue
        row = rows[id(d)]
        signs.append({
            "t": _days(d["date"], today), "title": row["title"], "date": row["date"],
            "chosen": row["chosen"], "value": _r(row["value"]), "reviews": row["reviews"],
            "by_indicator": {k: _r(row["by_indicator"][k]) for k in INDICATORS},
            "not_taken": [{"name": n["name"], "value": _r(n["value"])} for n in row["not_taken"]],
        })

    fork_data = None
    if fork is not None:
        own = rows[id(fork)]["value"] if id(fork) in rows else 0.0
        fork_data = _fork(fork, profile, pvals, today, total["total"] - own, runs)

    return {
        "version": __version__,
        "today": today,
        "indicators": [{"key": k, "name": INDICATOR_NAMES[k]} for k in INDICATORS],
        "horizons": simulate.horizon_months(profile),
        "total": _r(total["total"]),
        "by_indicator": {k: _r(total["by_indicator"][k]) for k in INDICATORS},
        "past": past,
        "signs": signs,
        "pending": [d["title"] for d in decisions if not d.get("chosen") and d is not fork],
        "fork": fork_data,
        "settings": settings(profile, pvals, today),
    }


def page(data):
    """把数据嵌进模板，得到一个不引用任何外部资源的网页。"""
    with open(TEMPLATE, encoding="utf-8") as f:
        template = f.read()
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return template.replace(MARK, blob)
