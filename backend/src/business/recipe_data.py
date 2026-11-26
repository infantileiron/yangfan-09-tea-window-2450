"""Separate completed blind tastings from unscored recipes awaiting a bench slot."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date


FEATURES = ("dose_g_l", "steep_min", "water_c")
TASTED = "已杯评"
PROPOSED = "待打样"
FAVORABLE = "纳入口感窗口"
OTHER = "偏离口感窗口"


@dataclass(frozen=True)
class Recipe:
    sample_id: str
    day: date
    conditions: tuple[float, ...]
    favorable: bool


def partition(rows: list[dict]) -> tuple[list[Recipe], list[Recipe], list[Recipe]]:
    sessions = defaultdict(list)
    candidates = []
    for row in rows:
        sample_id = row["sample_id"]
        try:
            day = date.fromisoformat(row["cup_day"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{sample_id} 的杯评日期应使用 YYYY-MM-DD。") from exc
        if row["cup_day"] != day.isoformat():
            raise ValueError(f"{sample_id} 的杯评日期应使用 YYYY-MM-DD。")

        verdict = row.get("sensory_verdict")
        recipe = Recipe(sample_id, day, tuple(float(row[key]) for key in FEATURES), verdict == FAVORABLE)
        if row["cup_stage"] == TASTED and verdict in (FAVORABLE, OTHER):
            sessions[day].append(recipe)
        elif row["cup_stage"] == PROPOSED and verdict in (None, ""):
            candidates.append(recipe)
        else:
            raise ValueError(f"{sample_id} 的已杯评记录必须有口感结论，待打样记录应留空结论。")

    days = sorted(sessions)
    if len(days) < 6 or not candidates:
        raise ValueError("至少需要 6 个杯评日期及 1 个待打样配方。")
    if min(recipe.day for recipe in candidates) <= days[-1]:
        raise ValueError("待打样日期必须晚于最近一次完成的杯评日期。")

    training_days = len(days) * 3 // 4
    train = [recipe for day in days[:training_days] for recipe in sessions[day]]
    calibration = [recipe for day in days[training_days:] for recipe in sessions[day]]
    positives = sum(recipe.favorable for recipe in train)
    if positives < 12 or len(train) - positives < 12 or len(calibration) < 20:
        raise ValueError("较早杯评需至少 12 个目标口感及 12 个其他试样，近期需 20 个独立杯评校准支持度。")
    return train, calibration, candidates
