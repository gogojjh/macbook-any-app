"""命令行入口。由 Claude 调用，用户不需要记这些命令。"""

import argparse
import datetime
import json
import math
import os
import shutil
import sys

from . import COPYRIGHT, __version__, ledger, params, preview, render, simulate, validate
from .effects import INDICATOR_NAMES, INDICATORS, SHAPE_NAMES
from .params import MissingParam

DEFAULTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "defaults")


class Invalid(Exception):
    """数据没通过校验，errors 是逐条的中文说明。"""

    def __init__(self, errors):
        self.errors = list(errors)
        super().__init__("；".join(self.errors))


def _check(errors):
    if errors:
        raise Invalid(errors)


def _num(x):
    text = "%+.1f" % x
    return "0.0" if text in ("+0.0", "-0.0") else text


def _span(months):
    return "%d 年" % (months // 12) if months % 12 == 0 else "%d 个月" % months


def _dump(doc):
    print(json.dumps(doc, ensure_ascii=False, indent=2))


def _load_profile(home_dir):
    profile = ledger.load(ledger.profile_path(home_dir))
    _check(validate.profile_errors(profile))
    return profile


def _load_params(home_dir):
    """读参数库并校验，不通过时抛 Invalid。"""
    pdoc = ledger.load(ledger.params_path(home_dir))
    _check(validate.params_errors(pdoc))
    return pdoc


def _stale_line(pdoc, today):
    stale = params.stale(pdoc, today)
    if not stale:
        return None
    return "提醒：以下参数已过期，结果仍按旧值计算：" + "、".join(
        "%s（%s 查，有效 %d 天）" % (s["key"], s["checked"], s["valid_days"]) for s in stale)


def _breakdown(by_indicator):
    parts = ["%s %s" % (INDICATOR_NAMES[k], _num(by_indicator[k]))
             for k in INDICATORS if abs(by_indicator[k]) >= 0.05]
    return "，".join(parts) if parts else "全部为 0"


# ---------- init ----------

def cmd_init(args):
    home_dir = ledger.home()
    os.makedirs(ledger.decisions_dir(home_dir), exist_ok=True)
    print("数据目录：%s" % home_dir)
    for src, dst in (("params.default.json", ledger.params_path(home_dir)),
                     ("profile.template.json", ledger.profile_path(home_dir))):
        if os.path.exists(dst):
            print("已存在，保持不动：%s" % os.path.basename(dst))
        else:
            shutil.copyfile(os.path.join(DEFAULTS, src), dst)
            print("已创建：%s" % os.path.basename(dst))
    todo = validate.profile_errors(ledger.load(ledger.profile_path(home_dir)))
    if todo:
        print("个人资料还要补：" + "；".join(todo))
    empty = params.unfilled(_load_params(home_dir))
    if empty:
        print("参数库里还没填：" + "、".join(empty))
    return 0


# ---------- params ----------

def cmd_params_check(args):
    pdoc = _load_params(ledger.home())
    stale = params.stale(pdoc, args.today)
    empty = params.unfilled(pdoc)
    if args.json:
        _dump({"stale": stale, "unfilled": empty})
        return 0
    if stale:
        print("已过期：")
        for s in stale:
            print("  %s：%s 查，有效 %d 天，已过 %d 天" % (
                s["key"], s["checked"], s["valid_days"], s["age_days"]))
    if empty:
        print("还没填：" + "、".join(empty))
    if not stale and not empty:
        print("参数都在有效期内。")
    return 0


def cmd_params_show(args):
    table = _load_params(ledger.home())["params"]
    if args.key:
        if args.key not in table:
            raise ledger.LedgerError("参数库里没有 %s" % args.key)
        _dump({args.key: table[args.key]})
    else:
        _dump(table)
    return 0


def cmd_params_set(args):
    path = ledger.params_path(ledger.home())
    pdoc = ledger.load(path)
    # 这是修好坏参数的手段：写入前只要求结构是对象，写入后的整份文档必须通过校验。
    if not isinstance(pdoc, dict) or not isinstance(pdoc.get("params"), dict):
        _check(validate.params_errors(pdoc))
    if args.valid_days is not None and args.valid_days <= 0:
        raise ledger.LedgerError("--valid-days 要是正整数，现在是 %d" % args.valid_days)
    try:
        value = json.loads(args.value)
    except ValueError:
        raise ledger.LedgerError("数值要写成 JSON，例如 0.0125 或 [0,0.015,0.03]")
    old = pdoc["params"].get(args.key)
    before = (json.dumps(old["value"], ensure_ascii=False)
              if isinstance(old, dict) and "value" in old else "（新参数）")
    params.set_value(pdoc, args.key, value, args.source, args.today,
                     unit=args.unit, valid_days=args.valid_days, note=args.note)
    _check(validate.params_errors(pdoc))
    ledger.write_json(path, pdoc)
    print("已更新 %s：%s → %s" % (args.key, before, json.dumps(value, ensure_ascii=False)))
    return 0


# ---------- points ----------

def cmd_points(args):
    bad = [raw for raw in args.values if not math.isfinite(raw)]
    if bad:
        raise ledger.LedgerError("数值要是有限的数，不能是 %g" % bad[0])
    profile = _load_profile(ledger.home())
    times = 52 if args.per_week else 12 if args.per_month else 1
    period = "每周 " if args.per_week else "每月 " if args.per_month else ""
    suffix = " 分每年" if times > 1 else " 分"
    for raw in args.values:
        if args.hours:
            points = raw * times / float(profile["hours_per_point"])
            print("%s%g 小时 = %.2f%s" % (period, raw, points, suffix))
        else:
            points = raw * times / float(profile["annual_income"]) * 100.0
            print("%s%g 元 = %.2f%s" % (period, raw, points, suffix))
    return 0


# ---------- preview ----------

def _yuan(x):
    text = "%+.0f" % x
    return "0" if text in ("+0", "-0") else text


def cmd_preview(args):
    pdoc = _load_params(ledger.home())
    result = preview.run(params.values(pdoc), args.amount, buckets=args.bucket,
                         runs=args.runs, seed=args.seed)
    result["stale"] = params.stale(pdoc, args.today)
    if args.json:
        _dump(result)
    else:
        print(_format_preview(result, _stale_line(pdoc, args.today)))
    return 0


def _format_preview(result, stale_line):
    lines = [
        "一年预估 · %g 元 · 模拟 %d 次" % (result["amount"], result["runs"]),
        "单位是元，是一年后比今天多出来的钱。“账面”不扣通胀，“实际购买力”扣掉通胀。",
        "  去向 | 口径 | 期望 | 中位数 | 最差一成 | 最好一成 | 亏本概率",
    ]
    for row in result["rows"]:
        for key, label in (("nominal", "账面"), ("real", "实际购买力"), ("no_fx", "不含汇率")):
            if key not in row:
                continue
            s = row[key]
            lines.append("  %s | %s | %s | %s | %s | %s | %d%%" % (
                row["name"], label, _yuan(s["mean"]), _yuan(s["median"]), _yuan(s["p10"]),
                _yuan(s["p90"]), round(s["loss_prob"] * 100)))
    if any("no_fx" in row for row in result["rows"]):
        lines.append("外币定存和指数的“账面”和“实际购买力”按换回人民币计，已经算上汇率变动。")
        lines.append("“不含汇率”是按外币本身计的账面数，用今天的汇率折成元，适合不打算换回人民币的钱。")
    lines.append("这是按参数库里的假设算出的情景区间，不是预测，也不是投资建议。")
    if stale_line:
        lines.append("")
        lines.append(stale_line)
    return "\n".join(lines)


# ---------- decide ----------

def cmd_decide(args):
    if args.runs is not None and args.runs <= 0:
        raise ledger.LedgerError("--runs 要是正整数，现在是 %d" % args.runs)
    home_dir = ledger.home()
    path = ledger.resolve_decision(home_dir, args.file)
    decision = ledger.load(path)
    _check(validate.decision_errors(decision))
    profile = _load_profile(home_dir)
    pdoc = _load_params(home_dir)
    changed = False
    if not decision.get("chosen"):
        # 定下来之前，按最新的对账校准决定哪些指标的区间要放宽。
        # 内存里先改（模拟要用），模拟成功之后才写回文件。
        factors = ledger.widen_factors([d for _, d in ledger.list_decisions(home_dir)])
        if factors != (decision.get("widen") or {}):
            if factors:
                decision["widen"] = factors
            else:
                decision.pop("widen", None)
            changed = True
    result = simulate.run(decision, profile, params.values(pdoc), runs=args.runs)
    if changed:
        ledger.write_json(path, decision)
    result["title"] = decision["title"]
    result["date"] = decision["date"]
    result["widen"] = decision.get("widen") or {}
    result["stale"] = params.stale(pdoc, args.today)
    if args.json:
        _dump(result)
    else:
        print(_format_decide(decision, result, _stale_line(pdoc, args.today)))
    return 0


def _format_decide(decision, result, stale_line):
    rank_span = _span(result["rank_month"])
    lines = [
        "%s · %s · 模拟 %d 次" % (decision["title"], decision["date"], result["runs"]),
        "单位是分，1 分 = 今天年收入的 1%%，按今天的购买力计。按 %s期望排序。" % rank_span,
    ]
    notes = {o["name"]: o.get("notes") or [] for o in decision["options"]}
    for opt in sorted(result["options"], key=lambda o: o["rank"]):
        lines.append("")
        lines.append("第 %d 名 「%s」" % (opt["rank"], opt["name"]))
        lines.append("  时点 | 期望 | 中位数 | 最差一成 | 最好一成")
        for h in opt["horizons"]:
            lines.append("  %s | %s | %s | %s | %s" % (
                _span(h["month"]), _num(h["mean"]), _num(h["median"]), _num(h["p10"]), _num(h["p90"])))
        lines.append("  %s分项：%s" % (rank_span, _breakdown(opt["by_indicator"])))
        ranked = [h for h in opt["horizons"] if h["month"] == result["rank_month"]][0]
        if abs(opt["mean_no_extremes"] - ranked["mean"]) >= 0.05:
            lines.append("  去掉极端情况后的 %s期望：%s" % (rank_span, _num(opt["mean_no_extremes"])))
        for name in opt["dominated_by"]:
            lines.append("  被压制：每个指标的%s期望都不高于「%s」，不参与推荐" % (rank_span, name))
        for note in notes[opt["name"]]:
            lines.append("  备注：%s" % note)
    names = [o["name"] for o in result["options"]]
    if len(names) > 1:
        lines.append("")
        lines.append("%s胜出概率：" % rank_span)
        order = sorted(range(len(names)), key=lambda i: result["options"][i]["rank"])
        for x, a in enumerate(order):
            for b in order[x + 1:]:
                lines.append("  「%s」胜「%s」：%d%%" % (
                    names[a], names[b], round(result["win_prob"][a][b] * 100)))
    if result["widen"]:
        lines.append("")
        lines.append("区间已自动放宽（对账记录显示以往给的区间偏窄）：" + "、".join(
            "%s ×%g" % (INDICATOR_NAMES[k], v) for k, v in sorted(result["widen"].items())))
    if stale_line:
        lines.append("")
        lines.append(stale_line)
    return "\n".join(lines)


# ---------- choose ----------

def cmd_choose(args):
    home_dir = ledger.home()
    path = ledger.resolve_decision(home_dir, args.file)
    decision = ledger.load(path)
    _check(validate.decision_errors(decision))
    ledger.choose(decision, args.option, args.today)
    ledger.write_json(path, decision)
    print("已记录：「%s」选了「%s」（%s）" % (decision["title"], args.option, args.today))
    return 0


# ---------- review ----------

def _parse_actuals(pairs):
    actuals = {}
    for pair in pairs or []:
        try:
            num, value = pair.split("=", 1)
            actuals[int(num)] = float(value)
        except ValueError:
            raise ledger.LedgerError("实际值要写成 序号=分数，例如 --actual 2=-4.5")
        if not math.isfinite(actuals[int(num)]):
            raise ledger.LedgerError("实际值要是有限的数，不能是 %s" % pair)
    return actuals


def cmd_review(args):
    home_dir = ledger.home()
    path = ledger.resolve_decision(home_dir, args.file)
    decision = ledger.load(path)
    _check(validate.decision_errors(decision))
    profile = _load_profile(home_dir)
    pdoc = _load_params(home_dir)
    pvals = params.values(pdoc)
    actuals = _parse_actuals(args.actual)
    if not actuals:
        rows = ledger.review_preview(decision, profile, pvals, args.today)
        if args.json:
            _dump(rows)
            return 0
        month = ledger.months_between(decision["date"], args.today)
        print("「%s」选了「%s」，已过 %d 个月。各条影响预测到今天的累计值：" % (
            decision["title"], decision["chosen"], month))
        print("  序号 | 指标 | 形状 | 期望 | 最差一成 | 最好一成 | 说明")
        for r in rows:
            print("  %d | %s | %s | %s | %s | %s | %s" % (
                r["effect"], INDICATOR_NAMES[r["indicator"]], SHAPE_NAMES[r["shape"]],
                _num(r["mean"]), _num(r["p10"]), _num(r["p90"]), r["natural"]))
        if not rows:
            print("  这个选项没有影响，不需要对账。")
        return 0
    record = ledger.add_review(decision, profile, pvals, args.today, actuals, args.note or "")
    ledger.write_json(path, decision)
    if args.json:
        _dump(record)
        return 0
    print("已写入「%s」%s 的对账记录：" % (decision["title"], args.today))
    for item in record["items"]:
        inside = item["pred_p10"] - 1e-9 <= item["actual"] <= item["pred_p90"] + 1e-9
        where = "" if item["pred_p90"] - item["pred_p10"] <= 1e-9 else (
            "，在区间内" if inside else "，在区间外")
        print("  第 %d 条 %s：实际 %s，当初预测中位数 %s%s" % (
            item["effect"], INDICATOR_NAMES[item["indicator"]],
            _num(item["actual"]), _num(item["pred_median"]), where))
    return 0


# ---------- total ----------

def cmd_total(args):
    home_dir = ledger.home()
    profile = _load_profile(home_dir)
    pdoc = _load_params(home_dir)
    decisions = [d for _, d in ledger.list_decisions(home_dir)]
    for d in decisions:
        _check(["%s：%s" % (d.get("title", "?"), e) for e in validate.decision_errors(d)])
    result = ledger.total(decisions, profile, params.values(pdoc), args.today)
    result["stale"] = params.stale(pdoc, args.today)
    if args.snapshot:
        ledger.write_snapshot(home_dir, result)
    if args.json:
        _dump(result)
    else:
        print(_format_total(result, _stale_line(pdoc, args.today), args.snapshot))
    return 0


def _format_total(result, stale_line, snapshot):
    lines = ["累计总分：%s（%s）" % (_num(result["total"]), result["today"]),
             "分项：" + "，".join("%s %s" % (INDICATOR_NAMES[k], _num(result["by_indicator"][k]))
                               for k in INDICATORS)]
    if result["decisions"]:
        lines.append("")
        lines.append("各个选择按今天估值：")
    for row in result["decisions"]:
        reviewed = "已对账 %d 次" % row["reviews"] if row["reviews"] else "还没对账，用的是预测"
        lines.append("  %s %s，选了「%s」：%s（%s）" % (
            row["date"], row["title"], row["chosen"], _num(row["value"]), reviewed))
        for other in row["not_taken"]:
            lines.append("    没走的路「%s」：按当初的预测现在是 %s" % (other["name"], _num(other["value"])))
    if result["pending"]:
        lines.append("")
        lines.append("还没定的选择：" + "、".join(result["pending"]))
    if result["calibration"]:
        lines.append("")
        lines.append("校准（对账记录）：")
        for key in INDICATORS:
            s = result["calibration"].get(key)
            if not s:
                continue
            parts = ["%d 条" % s["records"]]
            if s["ratio"] is not None:
                parts.append("实际值是预测中位数的 %.2f 倍" % s["ratio"])
            if s["coverage"] is not None:
                parts.append("%d%% 落在低到高之间" % round(s["coverage"] * 100))
            if s["widen"]:
                parts.append("以后这个指标的区间自动放宽 %g 倍" % ledger.WIDEN_FACTOR)
            lines.append("  %s：%s" % (INDICATOR_NAMES[key], "，".join(parts)))
    if result["review"]["due"]:
        lines.append("")
        lines.append("提醒：距离上次对账（%s）已经超过一个周期。" % result["review"]["last"])
    if snapshot:
        lines.append("")
        lines.append("已记入快照。")
    if stale_line:
        lines.append("")
        lines.append(stale_line)
    return "\n".join(lines)


# ---------- render ----------

def cmd_render(args):
    home_dir = ledger.home()
    profile = _load_profile(home_dir)
    pdoc = _load_params(home_dir)
    listed = ledger.list_decisions(home_dir)
    for _, d in listed:
        _check(["%s：%s" % (d.get("title", "?"), e) for e in validate.decision_errors(d)])
    fork = None
    if args.decision:
        wanted = os.path.realpath(ledger.resolve_decision(home_dir, args.decision))
        for path, d in listed:
            if os.path.realpath(path) == wanted:
                fork = d
        if fork is None:
            raise ledger.LedgerError("人生路线只能画数据目录里的选择：%s" % args.decision)
    data = render.build_data([d for _, d in listed], ledger.read_snapshots(home_dir), profile,
                             params.values(pdoc), args.today, fork)
    out = os.path.join(home_dir, "route.html")
    ledger.write_text(out, render.page(data))
    title = data["fork"]["title"] if data["fork"] else None
    if args.json:
        _dump({"path": out, "fork": title})
        return 0
    print("人生路线已生成：%s" % out)
    print("岔路口：%s" % title if title else "还没有选择，页面上只有起点。")
    stale_line = _stale_line(pdoc, args.today)
    if stale_line:
        print(stale_line)
    return 0


# ---------- 入口 ----------

def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--today", default=datetime.date.today().isoformat(),
                        help="把今天当作哪一天（YYYY-MM-DD），默认是系统日期")
    common.add_argument("--json", action="store_true", help="输出 JSON")

    parser = argparse.ArgumentParser(prog="lc", description="LifeCompound 人生复利计算器")
    parser.add_argument("--version", action="version",
                        version="LifeCompound %s · %s" % (__version__, COPYRIGHT))
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("init", parents=[common], help="建数据目录，复制默认参数")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("params", help="参数库")
    p.set_defaults(help_parser=p)
    psub = p.add_subparsers(dest="params_command")
    q = psub.add_parser("check", parents=[common], help="列出过期和没填的参数")
    q.set_defaults(func=cmd_params_check)
    q = psub.add_parser("show", parents=[common], help="显示参数")
    q.add_argument("key", nargs="?")
    q.set_defaults(func=cmd_params_show)
    q = psub.add_parser("set", parents=[common], help="更新一个参数，旧值留档")
    q.add_argument("key")
    q.add_argument("value", help="JSON 写法的数值")
    q.add_argument("--source", required=True, help="来源（网址或出处）")
    q.add_argument("--unit")
    q.add_argument("--valid-days", type=int)
    q.add_argument("--note")
    q.set_defaults(func=cmd_params_set)

    p = sub.add_parser("points", parents=[common], help="把钱或小时换算成分")
    p.add_argument("values", nargs="+", type=float)
    p.add_argument("--hours", action="store_true", help="数值是小时，不是元")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--per-week", action="store_true")
    group.add_argument("--per-month", action="store_true")
    p.set_defaults(func=cmd_points)

    p = sub.add_parser("preview", parents=[common], help="一年预估：一笔钱放一年多出多少元，只算不写")
    p.add_argument("amount", type=float, help="金额（元）")
    p.add_argument("--bucket", action="append", metavar="桶",
                   help="只看哪个资产桶，可以写多次，默认列出参数库里能算的全部")
    p.add_argument("--runs", type=int, help="模拟次数，默认 %d" % simulate.DEFAULT_RUNS)
    p.add_argument("--seed", type=int, default=0, help="随机数种子，默认 0")
    p.set_defaults(func=cmd_preview)

    p = sub.add_parser("decide", parents=[common], help="计算一个选择")
    p.add_argument("file")
    p.add_argument("--runs", type=int, help="模拟次数，默认 %d" % simulate.DEFAULT_RUNS)
    p.set_defaults(func=cmd_decide)

    p = sub.add_parser("choose", parents=[common], help="记录选了哪个")
    p.add_argument("file")
    p.add_argument("option")
    p.set_defaults(func=cmd_choose)

    p = sub.add_parser("review", parents=[common], help="对账：不带 --actual 时只列出预测")
    p.add_argument("file")
    p.add_argument("--actual", action="append", metavar="序号=分数")
    p.add_argument("--note")
    p.set_defaults(func=cmd_review)

    p = sub.add_parser("total", parents=[common], help="累计总分")
    p.add_argument("--snapshot", action="store_true", help="把这次的总分记入快照")
    p.set_defaults(func=cmd_total)

    p = sub.add_parser("render", parents=[common], help="生成人生路线网页")
    p.add_argument("--decision", metavar="文件", help="岔路口画哪个选择，默认是最近一个还没定的")
    p.set_defaults(func=cmd_render)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        # 只写了 lc params 时打印 params 自己的帮助
        getattr(args, "help_parser", parser).print_help()
        return 1
    today = getattr(args, "today", None)
    if today is not None and not validate.is_date(today):
        print("错误：--today 要写成 YYYY-MM-DD，例如 2026-12-06，现在是 %s" % today, file=sys.stderr)
        return 1
    try:
        return args.func(args)
    except Invalid as e:
        for msg in e.errors:
            print("错误：%s" % msg, file=sys.stderr)
        return 2
    except (ledger.LedgerError, MissingParam, ValueError) as e:
        print("错误：%s" % e, file=sys.stderr)
        return 1
    except OSError as e:
        print("错误：读写文件失败：%s" % e, file=sys.stderr)
        return 1
