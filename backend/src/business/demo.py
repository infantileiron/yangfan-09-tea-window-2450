"""Reproduce a sensory panel's historical steeping recipes and candidate card."""

from datetime import date, timedelta
from math import exp
from random import Random


def demo_rows() -> list[dict]:
    rng = Random(119027)
    first_day = date(2026, 11, 8)
    recipes = []
    for day_index in range(16):
        day = (first_day + timedelta(days=day_index)).isoformat()
        for sample_index in range(12):
            family = sample_index % 3
            center = (
                (18, 480, 7),
                (22.8, 646, 5.2),
                (13.5, 347, 9.2),
            )[family]
            dose = round(rng.gauss(center[0], 1), 2)
            steep = round(rng.gauss(center[1], 33), 2)
            water = round(rng.gauss(center[2], 0.82), 2)
            radius = ((dose - 18) / 1.9) ** 2 + ((steep - 480) / 67) ** 2 + ((water - 7) / 1.5) ** 2
            favorable_probability = 0.04 + 0.93 * exp(-radius / 2)
            verdict = "纳入口感窗口" if rng.random() < favorable_probability else "偏离口感窗口"
            recipes.append({
                "sample_id": f"YH-C{day_index + 1:02d}-{sample_index + 1:02d}",
                "cup_day": day,
                "cup_stage": "已杯评",
                "dose_g_l": dose,
                "steep_min": steep,
                "water_c": water,
                "sensory_verdict": verdict,
            })

    candidates = (
        (18, 480, 7),
        (28.5, 842, 13),
        (22.8, 646, 5.2),
        (18.8, 502, 7.3),
        (13.5, 347, 9.2),
        (17.8, 465, 6.8),
        (16.3, 520, 8.4),
        (16.0, 480, 8.3),
    )
    for index, (dose, steep, water) in enumerate(candidates, 1):
        recipes.append({
            "sample_id": f"YH-P{index:02d}",
            "cup_day": "2026-11-25",
            "cup_stage": "待打样",
            "dose_g_l": dose,
            "steep_min": steep,
            "water_c": water,
            "sensory_verdict": None,
        })
    return recipes
