"""数据读写、累计总分、快照、对账校准。"""

import datetime
import json
import math
import os

from . import SCHEMA, simulate
from .effects import INDICATORS

TOTAL_RUNS = 2000
WIDEN_FACTOR = 1.5
WIDEN_MIN_RECORDS = 5
WIDEN_COVERAGE = 0.6


class LedgerError(Exception):
    """数据文件或账本操作的问题，信息直接给用户看。"""


def home():
    """数据目录。默认 ~/Documents/LifeCompound，可用环境变量 LIFECOMPOUND_HOME 改。"""
    return os.environ.get("LIFECOMPOUND_HOME") or os.path.join(
        os.path.expanduser("~"), "Documents", "LifeCompound")


def profile_path(home_dir):
    return os.path.join(home_dir, "profile.json")


def params_path(home_dir):
    return os.path.join(home_dir, "params.json")


def decisions_dir(home_dir):
    return os.path.join(home_dir, "decisions")


def snapshots_path(home_dir):
    return os.path.join(home_dir, "snapshots.jsonl")


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        raise LedgerError("找不到文件：%s" % path)
    except ValueError as e:
        raise LedgerError("%s 不是合法的 JSON：%s" % (path, e))
    try:
        json.dumps(doc, ensure_ascii=False).encode("utf-8")
    except UnicodeEncodeError:
        raise LedgerError("%s 里有保存不了的字符，请检查标题和备注" % path)
    if isinstance(doc, dict):
        schema = doc.get("schema", SCHEMA)
        if not isinstance(schema, int) or isinstance(schema, bool):
            raise LedgerError("%s 的 schema 要是整数，现在是 %r" % (path, schema))
        if schema > SCHEMA:
            raise LedgerError("%s 是更新版本的数据（schema %s），请先升级 LifeCompound" % (path, schema))
    return doc


def write_text(path, text):
    """先写临时文件再改名，避免写到一半损坏。"""
    try:
        data = text.encode("utf-8")
    except UnicodeEncodeError:
        raise LedgerError("%s 里有保存不了的字符，请检查标题和备注" % path)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def write_json(path, doc):
    write_text(path, json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


def resolve_decision(home_dir, ref):
    """选择文件可以写路径，也可以只写 decisions/ 里的文件名或编号。"""
    base = decisions_dir(home_dir)
    for candidate in (ref, os.path.join(base, ref), os.path.join(base, ref + ".json")):
        if os.path.isfile(candidate):
            return candidate
    raise LedgerError("找不到选择文件：%s" % ref)


def list_decisions(home_dir):
    """按日期排好的 [(路径, 选择)]。"""
    base = decisions_dir(home_dir)
    if not os.path.isdir(base):
        return []
    out = []
    for name in sorted(os.listdir(base)):
        if name.endswith(".json"):
            path = os.path.join(base, name)
            doc = load(path)
            if not isinstance(doc, dict):
                raise LedgerError("%s 不是一个 JSON 对象" % path)
            out.append((path, doc))

    def key(item):
        date = item[1].get("date")
        return (date if isinstance(date, str) else "", item[0])

    out.sort(key=key)
    return out


def months_between(start, end):
    """从 start 到 end 过了多少个整月，日期写成 YYYY-MM-DD。"""
    a = datetime.date.fromisoformat(start)
    b = datetime.date.fromisoformat(end)
    months = (b.year - a.year) * 12 + (b.month - a.month)
    if b.day < a.day:
        months -= 1
    return max(0, months)


def option_index(decision, name):
    for i, opt in enumerate(decision["options"]):
        if opt["name"] == name:
            return i
    raise LedgerError("没有叫「%s」的选项，可选的有：%s" % (
        name, "、".join(o["name"] for o in decision["options"])))


def _chosen_index(decision):
    if not decision.get("chosen"):
        raise LedgerError("「%s」还没定选哪个" % decision.get("title", ""))
    return option_index(decision, decision["chosen"])


def choose(decision, name, today):
    option_index(decision, name)
    if decision.get("reviews") and decision.get("chosen") != name:
        raise LedgerError("这个选择已经有对账记录，不能改选")
    decision["chosen"] = name
    decision["chosen_date"] = today


def review_preview(decision, profile, pvals, today):
    """已选选项的每条影响预测到今天的累计值，对账时给用户对照。"""
    ci = _chosen_index(decision)
    month = months_between(decision["date"], today)
    effects = decision["options"][ci].get("effects", [])
    forecast = simulate.effect_forecast(decision, ci, profile, pvals, [month]) if effects else []
    rows = []
    for j, effect in enumerate(effects):
        row = {"effect": j + 1, "indicator": effect["indicator"], "shape": effect["shape"],
               "natural": effect.get("natural", ""), "month": month}
        row.update(forecast[j][0])
        rows.append(row)
    return rows


def add_review(decision, profile, pvals, today, actuals, note=""):
    """写入一次对账记录。actuals 是 {第几条影响（从 1 数）: 到今天为止的实际累计分数}。

    同一天已有记录时按影响合并：同一条影响用新的值，备注新的非空才替换。
    """
    rows = review_preview(decision, profile, pvals, today)
    if not actuals:
        raise LedgerError("至少要写一条实际值")
    items = []
    for num in sorted(actuals):
        if not 1 <= num <= len(rows):
            raise LedgerError("已选的选项没有第 %d 条影响" % num)
        row = rows[num - 1]
        items.append({
            "effect": num, "indicator": row["indicator"], "actual": float(actuals[num]),
            "pred_mean": row["mean"], "pred_median": row["median"],
            "pred_p10": row["p10"], "pred_p90": row["p90"],
        })
    old = [r for r in decision.get("reviews", []) if r["date"] == today]
    if old:
        merged = {item["effect"]: item for r in old for item in r["items"]}
        merged.update((item["effect"], item) for item in items)
        items = [merged[k] for k in sorted(merged)]
        if not note:
            note = old[-1].get("note", "")
    record = {"date": today, "month": months_between(decision["date"], today),
              "note": note, "items": items}
    reviews = [r for r in decision.get("reviews", []) if r["date"] != today]
    reviews.append(record)
    reviews.sort(key=lambda r: r["date"])
    decision["reviews"] = reviews
    return record


def _latest_actuals(decision, today):
    """每条影响到 today 为止最近一次对账的 (月份, 实际值)。"""
    latest = {}
    for record in sorted(decision.get("reviews", []), key=lambda r: r["date"]):
        if record["date"] > today:
            continue
        for item in record["items"]:
            latest[item["effect"]] = (record["month"], item["actual"])
    return latest


def decision_value(decision, profile, pvals, today, runs=TOTAL_RUNS):
    """一个已选的选择按今天估值。

    对账过的影响：持续型和一次性是实际值加上对账之后那一段的预测增量；
    复利型按预测的增长比例继续，即实际值 × 今天的预测均值 ÷ 对账那个月的预测均值，
    对账那个月的预测均值接近 0（比如还没开始）时退回加法。没对账的用期望。
    """
    ci = _chosen_index(decision)
    month = months_between(decision["date"], today)
    latest = _latest_actuals(decision, today)
    months = sorted({month} | {m for m, _ in latest.values() if m < month})
    result = simulate.run(decision, profile, pvals, months=months, runs=runs)
    now = months.index(month)
    weights = profile.get("weights", {})
    by_indicator = dict.fromkeys(INDICATORS, 0.0)
    chosen = result["options"][ci]
    for j, effect in enumerate(decision["options"][ci].get("effects", [])):
        means = chosen["effect_means"][j]
        value = means[now]
        if j + 1 in latest:
            review_month, actual = latest[j + 1]
            value = actual
            if review_month < month:
                then = means[months.index(review_month)]
                if effect["shape"] == "compound" and abs(then) >= 1e-9:
                    value *= means[now] / then
                else:
                    value += means[now] - then
        by_indicator[effect["indicator"]] += float(weights.get(effect["indicator"], 1)) * value
    return {
        "id": decision.get("id", ""), "title": decision["title"], "date": decision["date"],
        "chosen": decision["chosen"], "month": month,
        "value": sum(by_indicator.values()), "by_indicator": by_indicator,
        "reviews": len([r for r in decision.get("reviews", []) if r["date"] <= today]),
        "not_taken": [{"name": o["name"], "value": o["horizons"][now]["mean"]}
                      for i, o in enumerate(result["options"]) if i != ci],
    }


def total(decisions, profile, pvals, today, runs=TOTAL_RUNS):
    """累计总分：所有已选选项按今天估值后相加。"""
    rows = [decision_value(d, profile, pvals, today, runs) for d in decisions if d.get("chosen")]
    by_indicator = {k: sum(r["by_indicator"][k] for r in rows) for k in INDICATORS}
    return {
        "today": today,
        "total": sum(r["value"] for r in rows),
        "by_indicator": by_indicator,
        "decisions": rows,
        "pending": [d["title"] for d in decisions if not d.get("chosen")],
        "calibration": calibration(decisions),
        "review": review_due(decisions, profile, today),
    }


def calibration(decisions):
    """按指标统计对账记录：实际值与预测中位数之比，实际值落在低到高之间的比例。

    同一条影响对账多次时只取最近一次，免得一条影响被当成多条独立记录。
    """
    stats = {}
    for decision in decisions:
        latest = {}
        for record in sorted(decision.get("reviews", []), key=lambda r: r["date"]):
            for item in record["items"]:
                latest[item["effect"]] = item
        for _, item in sorted(latest.items()):
            s = stats.setdefault(item["indicator"], {
                "records": 0, "with_range": 0, "inside": 0, "actual": 0.0, "median": 0.0})
            s["records"] += 1
            s["actual"] += item["actual"]
            s["median"] += item["pred_median"]
            if item["pred_p90"] - item["pred_p10"] > 1e-9:
                s["with_range"] += 1
                if item["pred_p10"] - 1e-9 <= item["actual"] <= item["pred_p90"] + 1e-9:
                    s["inside"] += 1
    out = {}
    for indicator in INDICATORS:
        s = stats.get(indicator)
        if not s:
            continue
        coverage = s["inside"] / float(s["with_range"]) if s["with_range"] else None
        out[indicator] = {
            "records": s["records"],
            "with_range": s["with_range"],
            "ratio": s["actual"] / s["median"] if abs(s["median"]) > 1e-9 else None,
            "coverage": coverage,
            "widen": bool(s["with_range"] >= WIDEN_MIN_RECORDS and coverage < WIDEN_COVERAGE),
        }
    return out


def widen_factors(decisions):
    """区间需要自动放宽的指标：{指标: 倍数}。"""
    return {k: WIDEN_FACTOR for k, s in calibration(decisions).items() if s["widen"]}


def review_due(decisions, profile, today):
    """距离上次对账是否超过了一个节奏周期。"""
    chosen = [d for d in decisions if d.get("chosen")]
    if not chosen:
        return {"due": False, "last": None}
    dates = [r["date"] for d in chosen for r in d.get("reviews", [])]
    last = max(dates) if dates else min(d.get("chosen_date") or d["date"] for d in chosen)
    period = 12 if profile.get("cadence") == "year" else 1
    return {"due": months_between(last, today) >= period, "last": last}


def _is_iso_date(value):
    if not isinstance(value, str):
        return False
    try:
        return datetime.date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def read_snapshots(home_dir):
    path = snapshots_path(home_dir)
    if not os.path.isfile(path):
        return []
    rows = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError as e:
                raise LedgerError("%s 第 %d 行不是合法的 JSON：%s" % (path, n, e))
            if not isinstance(row, dict):
                raise LedgerError("%s 第 %d 行不是一个 JSON 对象" % (path, n))
            if not _is_iso_date(row.get("date")):
                raise LedgerError("%s 第 %d 行的 date 要是 YYYY-MM-DD 的日期" % (path, n))
            total = row.get("total")
            if (not isinstance(total, (int, float)) or isinstance(total, bool)
                    or not math.isfinite(total)):
                raise LedgerError("%s 第 %d 行的 total 要是一个数" % (path, n))
            rows.append(row)
    return rows


def write_snapshot(home_dir, result):
    """把一次累计总分记进快照，同一天只留最后一条。"""
    snap = {"date": result["today"], "total": result["total"], "by_indicator": result["by_indicator"]}
    rows = [r for r in read_snapshots(home_dir) if r["date"] != snap["date"]] + [snap]
    rows.sort(key=lambda r: r["date"])
    write_text(snapshots_path(home_dir),
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return snap
