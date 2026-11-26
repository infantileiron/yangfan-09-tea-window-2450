"""Recommend repeat blends only in supported regions with favorable sensory enrichment."""

from .density_window import fit_window
from .recipe_data import partition


def analyze(rows: list[dict], parameter: float) -> dict:
    if not 1.0 <= parameter <= 2.5:
        raise ValueError("目标口感富集门槛应在 1.00 至 2.50 倍之间。")
    train, calibration, candidates = partition(rows)
    window = fit_window(train, calibration)
    support, enrichment = window.score(candidates)
    result_rows = []

    for recipe, log_support, ratio in zip(candidates, support, enrichment):
        gap = float(log_support) - window.support_floor
        if gap < 0:
            disposition = "补做杯评"
            reason = "历史配方覆盖偏低，先获得盲评证据"
        elif ratio >= parameter:
            disposition = "优先复配"
            reason = "历史支持充足，目标口感在附近更集中"
        else:
            disposition = "留作对照"
            reason = "已有同区历史，附近目标口感富集未达门槛"
        dose, steep, temp = recipe.conditions
        result_rows.append({
            "sample_id": recipe.sample_id,
            "dose_g_l": dose,
            "steep_min": steep,
            "water_c": temp,
            "support_delta_log": round(gap, 3),
            "enrichment": round(float(ratio), 3),
            "disposition": disposition,
            "reason": reason,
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
    favorable_count = sum(recipe.favorable for recipe in train)
    return {
        "summary": f"{len(result_rows)} 个待打样配方中，{counts['优先复配']} 个优先复配，{counts['补做杯评']} 个补做杯评，{counts['留作对照']} 个留作对照。",
        "metrics": [
            {"label": "拟合杯评记录", "value": len(train)},
            {"label": "拟合目标口感数", "value": favorable_count},
            {"label": "近期校准记录", "value": len(calibration)},
            {"label": "对数支持下限", "value": round(window.support_floor, 3)},
            {"label": "优先复配配方", "value": counts["优先复配"]},
        ],
        "rows": result_rows,
        "notes": [
            "支持度为全体较早试样的三维核密度，展示值是对数密度与近期杯评第 10 百分位之差。负值优先补杯评。",
            "富集倍数为目标口感试样的密度除以全部试样密度，使用同一组标准化参数与高斯带宽 0.48。",
            "富集度描述口感结论在相邻历史配方中的相对集中程度，远离已测条件时优先采用支持度判断。",
            "杯评负责人根据排序占用下一轮盲评席位，按评审记录决定是否收录配方。",
        ],
    }
