"""参数库：读取、有效期检查、更新并留档。

文件格式：
{"schema": 1, "params": {"名称": {"value": ..., "unit": "", "source": "",
  "checked": "2026-12-06", "valid_days": 30, "note": "", "history": []}}}
"""

import datetime


class MissingParam(Exception):
    """计算需要的参数在参数库里没有。"""

    def __init__(self, keys):
        self.keys = list(keys)
        super().__init__("参数库里缺少：" + "、".join(self.keys))


def values(doc):
    """取出 {名称: 数值}。"""
    return {key: p["value"] for key, p in doc.get("params", {}).items()}


def is_empty(value):
    """参数还没填：null 或空列表。"""
    return value is None or value == []


def require(vals, keys):
    missing = [k for k in keys if is_empty(vals.get(k))]
    if missing:
        raise MissingParam(missing)


def stale(doc, today):
    """列出超过有效期的参数。today 是 YYYY-MM-DD。"""
    now = datetime.date.fromisoformat(today)
    out = []
    for key in sorted(doc.get("params", {})):
        p = doc["params"][key]
        age = (now - datetime.date.fromisoformat(p["checked"])).days
        if age > p["valid_days"]:
            out.append(
                {"key": key, "checked": p["checked"], "valid_days": p["valid_days"], "age_days": age}
            )
    return out


def unfilled(doc):
    """列出数值还是空的参数（初始化时要联网填入的那些）。"""
    return sorted(
        key for key, p in doc.get("params", {}).items() if is_empty(p["value"])
    )


def set_value(doc, key, value, source, checked, unit=None, valid_days=None, note=None):
    """更新一个参数，旧值移入历史。新参数必须给有效天数。"""
    table = doc.setdefault("params", {})
    old = table.get(key)
    if not isinstance(old, dict):
        # 没有这个参数，或者旧条目坏到不是对象：都按新参数处理。
        old = None
    if old is None:
        if valid_days is None:
            raise ValueError("新参数 %s 要写有效天数" % key)
        entry = {"value": value, "unit": unit or "", "source": source, "checked": checked,
                 "valid_days": valid_days, "note": note or "", "history": []}
    else:
        entry = dict(old)
        # 旧条目缺 value、source 或 checked 时，历史里只记有的字段。
        past = {f: old[f] for f in ("value", "source", "checked") if f in old}
        history = old.get("history")
        entry["history"] = (list(history) if isinstance(history, list) else []) + [past]
        entry["value"] = value
        entry["source"] = source
        entry["checked"] = checked
        if unit is not None:
            entry["unit"] = unit
        if valid_days is not None:
            entry["valid_days"] = valid_days
        if note is not None:
            entry["note"] = note
    table[key] = entry
    return entry
