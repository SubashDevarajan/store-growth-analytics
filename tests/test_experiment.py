import json
from pathlib import Path

import numpy as np
import pytest
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportions_ztest

from experiment import stats


def test_rates_match_statsmodels():
    control = np.repeat([1, 0], [120, 880])
    treatment = np.repeat([1, 0], [160, 840])
    effect = stats.compare_rates(control, treatment)
    _, expected = proportions_ztest([160, 120], [1000, 1000])
    assert effect.difference == pytest.approx(0.04)
    assert effect.p_value == pytest.approx(expected)
    assert effect.ci_low < 0.04 < effect.ci_high


def test_holm_matches_statsmodels():
    p_values = [0.04, 0.001, 0.03, 0.2]
    assert stats.holm(p_values) == pytest.approx(multipletests(p_values, method="holm")[1])


def test_uneven_split_is_detected():
    assert stats.sample_ratio_p_value([10_000, 10_020, 9_980]) > 0.05
    assert stats.sample_ratio_p_value([10_000, 10_600, 9_400]) < 0.001


def test_bootstrap_agrees_with_welch_on_ordinary_data():
    rng = np.random.default_rng(1)
    control, treatment = rng.normal(10, 3, 4000), rng.normal(10.5, 3, 4000)
    welch = stats.compare_means(control, treatment)
    low, high = stats.bootstrap_mean_difference(control, treatment)
    assert (low, high) == pytest.approx((welch.ci_low, welch.ci_high), abs=0.02)


def test_false_alarm_rate_is_about_5_percent():
    """With no real difference, about 1 test in 20 should come out significant."""
    rng = np.random.default_rng(2)
    p_values = [
        stats.compare_rates(rng.random(2000) < 0.1, rng.random(2000) < 0.1).p_value for _ in range(2000)
    ]
    assert np.mean(np.array(p_values) < 0.05) == pytest.approx(0.05, abs=0.015)


def test_detectable_effect_is_caught_80_percent_of_the_time():
    rng = np.random.default_rng(3)
    base, n = 0.1, 5000
    lift = stats.minimum_detectable_effect(base, n)
    hits = [
        stats.compare_rates(rng.random(n) < base, rng.random(n) < base + lift).p_value < 0.05
        for _ in range(1000)
    ]
    assert np.mean(hits) == pytest.approx(0.8, abs=0.05)


def test_saved_results_support_the_written_findings():
    results = json.loads((Path(__file__).parent.parent / "experiment" / "results.json").read_text())
    assert results["sample_ratio_p_value"] > 0.05
    assert all(e["p_value_holm"] < 0.05 and e["ci_low"] > 0 for e in results["effects"])
    assert results["segment_interactions"]["Women's email"]["p_value"] < 0.001
    assert results["segment_interactions"]["Men's email"]["p_value"] > 0.05
