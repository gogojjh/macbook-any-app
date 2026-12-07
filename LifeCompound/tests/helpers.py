"""测试共用的虚构数据。"""

import random

from lifecompound import money


def calm_params(**over):
    """没有任何波动的参数，方便和手算对照。"""
    p = {
        "inflation": 0.0,
        "wage_growth": 0.05,
        "rmb_deposit_rate": 0.02,
        "fx_deposit_rate_now": 0.04,
        "fx_deposit_rate_long": 0.03,
        "fx_volatility": 0.0,
        "index_center": 0.09,
        "index_volatility": 0.0,
        "index_returns": [],
        "rate.honor": 0.09,
        "rate.growth": 0.05,
        "joy_fade_months": 24,
    }
    p.update(over)
    return p


def calm_market(years=10, seed=1, **over):
    return money.Market(random.Random(seed), money.prepare(calm_params(**over), years))


def profile(**over):
    p = {
        "schema": 1,
        "birth_year": 1990,
        "gender": None,
        "annual_income": 300000,
        "base_year": 2026,
        "saving_rate": 0.5,
        "allocation": {"rmb_deposit": 1.0},
        "weights": {"health": 1, "money": 1, "time": 1, "honor": 1,
                    "relation": 1, "joy": 1, "growth": 1, "team": 1},
        "hours_per_point": 20,
        "health_year_points": 100,
        "anchors": {},
        "cadence": "month",
        "horizons": [1, 3, 5, 8, 10],
        "rank_horizon": 10,
    }
    p.update(over)
    return p
