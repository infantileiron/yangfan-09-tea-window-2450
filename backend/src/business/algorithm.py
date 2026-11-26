"""Recommend repeat blends only in supported regions with favorable sensory enrichment."""

import math

from .density_window import BANDWIDTH, fit_window
from .recipe_data import partition
from .scheduling import ELIGIBLE


def standardise(window, recipes):
    return window.scale.transform([recipe.conditions for recipe in recipes])


def cell_of(point) -> tuple[int, int, int]:
    """Grid cell of a standardised process triple; the side is one kernel bandwidth."""
    return tuple(math.floor(float(value) / BANDWIDTH) for value in point)


def process_key(conditions) -> str:
    """One canonical key per process, so a blind-code alias never occupies a second seat."""
    return ",".join(repr(float(value)) for value in conditions)


def analyze(rows: list[dict], parameter: float) -> dict:
    if not 1.0 <= parameter <= 2.5:
        raise ValueError("目标口感富集门槛应在 1.00 至 2.50 倍之间。")
    train, calibration, candidates = partition(rows)
    window = fit_window(train, calibration)
    support, enrichment = window.score(candidates)
    tasted_cells = {
        cell_of(point) for point in standardise(window, train + calibration)
    }
    points = standardise(window, candidates)
    result_rows = []

    for recipe, point, log_support, ratio in zip(candidates, points, support, enrichment):
        gap = float(log_support) - window.support_floor
        if gap < 0:
            disposition = ELIGIBLE
            reason = "历史配方覆盖偏低，先获得盲评证据"
        elif ratio >= parameter:
            disposition = "优先复配"
            reason = "历史支持充足，目标口感在附近更集中"
        else:
            disposition = "留作对照"
            reason = "已有同区历史，附近目标口感富集未达门槛"
        dose, steep, temp = recipe.conditions
        cell = cell_of(point)
        result_rows.append({
            "sample_id": recipe.sample_id,
            "dose_g_l": dose,
            "steep_min": steep,
            "water_c": temp,
            "support_delta_log": round(gap, 3),
            "enrichment": round(float(ratio), 3),
            "disposition": disposition,
            "reason": reason,
            "process": process_key(recipe.conditions),
            "standardised": [round(float(value), 4) for value in point],
            "cell": list(cell),
            "blank": cell not in tasted_cells,
        })
    order = {"优先复配": 0, "补做杯评": 1, "留作对照": 2}
    result_rows.sort(key=lambda row: (
        order[row["disposition"]],
        row["support_delta_log"] if row["disposition"] == "补做杯评" else -row["enrichment"],
        row["sample_id"],
    ))
    counts = {
        outcome: sum(row["disposition"] == outcome for row in result_rows)
        for outcome in order
    }
    eligible_blanks = {
        tuple(row["cell"])
        for row in result_rows
        if row["disposition"] == ELIGIBLE and row["blank"]
    }
    favorable_count = sum(recipe.favorable for recipe in train)
    return {
        "summary": f"{len(result_rows)} 个待打样配方中，{counts['优先复配']} 个优先复配，{counts['补做杯评']} 个补做杯评，{counts['留作对照']} 个留作对照。",
        "metrics": [
            {"label": "拟合杯评记录", "value": len(train)},
            {"label": "拟合目标口感数", "value": favorable_count},
            {"label": "近期校准记录", "value": len(calibration)},
            {"label": "对数支持下限", "value": round(window.support_floor, 3)},
            {"label": "优先复配配方", "value": counts["优先复配"]},
            {"label": "补评空白工艺区", "value": len(eligible_blanks)},
        ],
        "rows": result_rows,
        "notes": [
            "支持度为全体较早试样的三维核密度，展示值是对数密度与近期杯评第 10 百分位之差。负值优先补杯评。",
            "富集倍数为目标口感试样的密度除以全部试样密度，使用同一组标准化参数与高斯带宽 0.48。",
            "富集度描述口感结论在相邻历史配方中的相对集中程度，远离已测条件时优先采用支持度判断。",
            "补评空白把标准化后的三项工艺划成边长 0.48 的网格，格内没有任何已杯评试样即为空白。",
            "杯评负责人根据排序占用下一轮盲评席位，按评审记录决定是否收录配方。",
        ],
    }
