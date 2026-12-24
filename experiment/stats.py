"""The statistics behind the email test, one small function per idea."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats


@dataclass(frozen=True)
class Effect:
    control: float
    treatment: float
    difference: float
    ci_low: float
    ci_high: float
    p_value: float

    @property
    def relative_lift(self) -> float:
        return self.difference / self.control


def sample_ratio_p_value(counts: list[int]) -> float:
    """Did the split into groups come out as planned (equal)? A tiny p-value means no."""
    return float(stats.chisquare(counts).pvalue)


def compare_rates(control: np.ndarray, treatment: np.ndarray) -> Effect:
    """Two-proportion z-test for yes/no outcomes, with a 95% interval."""
    n0, n1 = len(control), len(treatment)
    p0, p1 = control.mean(), treatment.mean()
    pooled = (control.sum() + treatment.sum()) / (n0 + n1)
    se_test = np.sqrt(pooled * (1 - pooled) * (1 / n0 + 1 / n1))
    se_interval = np.sqrt(p0 * (1 - p0) / n0 + p1 * (1 - p1) / n1)
    diff = p1 - p0
    margin = stats.norm.ppf(0.975) * se_interval
    p_value = 2 * stats.norm.sf(abs(diff / se_test))
    return Effect(*map(float, (p0, p1, diff, diff - margin, diff + margin, p_value)))


def compare_means(control: np.ndarray, treatment: np.ndarray) -> Effect:
    """Welch's t-test for amounts such as spend, with a 95% interval."""
    result = stats.ttest_ind(treatment, control, equal_var=False)
    interval = result.confidence_interval(0.95)
    return Effect(
        *map(
            float,
            (
                control.mean(),
                treatment.mean(),
                treatment.mean() - control.mean(),
                interval.low,
                interval.high,
                result.pvalue,
            ),
        )
    )


def bootstrap_mean_difference(
    control: np.ndarray, treatment: np.ndarray, rounds: int = 5000, seed: int = 7
) -> tuple[float, float]:
    """95% interval for a difference in means that does not assume a bell curve.

    Over 99% of customers spend nothing, so this checks that Welch's t-test can be
    trusted. Resampling counts per distinct value is the same as resampling
    customers one by one, only much faster.
    """
    rng = np.random.default_rng(seed)

    def resampled_means(values: np.ndarray) -> np.ndarray:
        distinct, counts = np.unique(values, return_counts=True)
        draws = rng.multinomial(len(values), counts / len(values), size=rounds)
        return draws @ distinct / len(values)

    differences = resampled_means(treatment) - resampled_means(control)
    low, high = np.percentile(differences, [2.5, 97.5])
    return float(low), float(high)


def holm(p_values: list[float]) -> list[float]:
    """Holm's correction: testing several things raises the chance of a lucky result."""
    order = np.argsort(p_values)
    adjusted = np.empty(len(p_values))
    running_max = 0.0
    for rank, index in enumerate(order):
        running_max = max(running_max, (len(p_values) - rank) * p_values[index])
        adjusted[index] = min(running_max, 1.0)
    return adjusted.tolist()


def minimum_detectable_effect(
    base_rate: float, n_per_group: int, power: float = 0.8, alpha: float = 0.05
) -> float:
    """Smallest true difference in a rate this test would catch `power` of the time."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return float(z * np.sqrt(2 * base_rate * (1 - base_rate) / n_per_group))


def interaction(effect_a: Effect, effect_b: Effect) -> tuple[float, float]:
    """Is the effect really different between two separate segments? (difference, p-value)"""

    def standard_error(effect: Effect) -> float:
        return (effect.ci_high - effect.ci_low) / (2 * stats.norm.ppf(0.975))

    diff = effect_a.difference - effect_b.difference
    se = np.hypot(standard_error(effect_a), standard_error(effect_b))
    return float(diff), float(2 * stats.norm.sf(abs(diff / se)))
