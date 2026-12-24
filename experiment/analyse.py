"""Analyse the email test and write experiment/results.json.

The test: 64,000 past customers were split at random into three equal groups.
One got an email about men's products, one about women's products, one got no
email. Visits, purchases and spend were recorded for the next two weeks.

The dataset came with no test plan, so this is the plan used here:
  main measure     spend per customer (what the business wants)
  other measures   conversion rate, visit rate
  comparisons      each email against no email; Holm correction across all six
  segments         exploratory only, by what the customer bought before
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pandas as pd
from scipy.stats import chi2_contingency

from experiment import stats

ROOT = Path(__file__).resolve().parent.parent
CONTROL = "No E-Mail"
EMAILS = {"Mens E-Mail": "Men's email", "Womens E-Mail": "Women's email"}
MEASURES = {
    "spend": stats.compare_means,
    "conversion": stats.compare_rates,
    "visit": stats.compare_rates,
}
TRAITS = ["recency", "history_segment", "mens", "womens", "zip_code", "newbie", "channel"]


def analyse(df: pd.DataFrame) -> dict:
    groups = {name: rows for name, rows in df.groupby("segment")}
    control = groups[CONTROL]
    sizes = {name: len(rows) for name, rows in groups.items()}

    effects = []
    for segment, label in EMAILS.items():
        for measure, compare in MEASURES.items():
            effect = compare(control[measure].to_numpy(), groups[segment][measure].to_numpy())
            effects.append(
                {
                    "email": label,
                    "measure": measure,
                    **asdict(effect),
                    "relative_lift": effect.relative_lift,
                }
            )
    for row, p in zip(effects, stats.holm([e["p_value"] for e in effects]), strict=True):
        row["p_value_holm"] = p

    bootstrap = {
        label: stats.bootstrap_mean_difference(
            control["spend"].to_numpy(), groups[segment]["spend"].to_numpy()
        )
        for segment, label in EMAILS.items()
    }

    head_to_head = stats.compare_means(
        groups["Womens E-Mail"]["spend"].to_numpy(), groups["Mens E-Mail"]["spend"].to_numpy()
    )

    # Customers who bought from only one side, so the two segments do not overlap.
    history = {
        "Bought men's only": (df.mens == 1) & (df.womens == 0),
        "Bought women's only": (df.mens == 0) & (df.womens == 1),
    }
    segments, interactions = [], {}
    for segment, label in EMAILS.items():
        by_history = {}
        for name, mask in history.items():
            effect = stats.compare_rates(
                df[mask & (df.segment == CONTROL)]["visit"].to_numpy(),
                df[mask & (df.segment == segment)]["visit"].to_numpy(),
            )
            by_history[name] = effect
            segments.append({"email": label, "history": name, "measure": "visit", **asdict(effect)})
        difference, p_value = stats.interaction(*by_history.values())
        interactions[label] = {"difference": difference, "p_value": p_value}

    return {
        "customers": len(df),
        "group_sizes": sizes,
        "sample_ratio_p_value": stats.sample_ratio_p_value(list(sizes.values())),
        "balance_p_values": {
            trait: float(chi2_contingency(pd.crosstab(df.segment, df[trait])).pvalue) for trait in TRAITS
        },
        "share_with_no_spend": float((df.spend == 0).mean()),
        "minimum_detectable_conversion_change": stats.minimum_detectable_effect(
            control["conversion"].mean(), len(control)
        ),
        "effects": effects,
        "spend_bootstrap_ci": bootstrap,
        "mens_vs_womens_spend": asdict(head_to_head),
        "segments": segments,
        "segment_interactions": interactions,
    }


def main() -> None:
    df = pd.read_csv(ROOT / "data" / "raw" / "email_experiment.csv")
    results = analyse(df)
    (ROOT / "experiment" / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    for e in results["effects"]:
        print(
            f"{e['email']:14} {e['measure']:11} {e['control']:.4f} -> {e['treatment']:.4f}  "
            f"diff {e['difference']:+.4f} [{e['ci_low']:+.4f}, {e['ci_high']:+.4f}]  "
            f"Holm p {e['p_value_holm']:.2g}"
        )


if __name__ == "__main__":
    main()
