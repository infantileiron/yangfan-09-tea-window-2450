"""Estimate where favorable sensory outcomes concentrate on the tested recipe grid."""

from dataclasses import dataclass

import numpy as np
from sklearn.neighbors import KernelDensity
from sklearn.preprocessing import StandardScaler

from .recipe_data import Recipe


BANDWIDTH = 0.48
SUPPORT_QUANTILE = 0.1


@dataclass(frozen=True)
class DensityWindow:
    scale: StandardScaler
    all_trials: KernelDensity
    favorable_trials: KernelDensity
    support_floor: float

    def score(self, recipes: list[Recipe]) -> tuple[np.ndarray, np.ndarray]:
        inputs = self.scale.transform([recipe.conditions for recipe in recipes])
        support = self.all_trials.score_samples(inputs)
        log_ratio = self.favorable_trials.score_samples(inputs) - support
        return support, np.exp(log_ratio)


def fit_window(train: list[Recipe], calibration: list[Recipe]) -> DensityWindow:
    scale = StandardScaler()
    train_x = scale.fit_transform([recipe.conditions for recipe in train])
    if np.any(scale.var_ == 0):
        raise ValueError("训练试样的投茶量、冷浸时间和入壶水温都需有变化。")
    favorable = [recipe.favorable for recipe in train]
    all_kde = KernelDensity(kernel="gaussian", bandwidth=BANDWIDTH).fit(train_x)
    favorable_kde = KernelDensity(kernel="gaussian", bandwidth=BANDWIDTH).fit(train_x[favorable])
    calibrated_x = scale.transform([recipe.conditions for recipe in calibration])
    calibration_support = all_kde.score_samples(calibrated_x)
    floor = float(np.quantile(calibration_support, SUPPORT_QUANTILE))
    return DensityWindow(scale, all_kde, favorable_kde, floor)
