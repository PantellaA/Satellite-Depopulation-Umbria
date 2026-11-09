from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score


ROOT = Path(__file__).resolve().parents[2]

INPUT = (
    ROOT / "DATASET" / "processed"
    / "depopulation_composite_indices_2018_2024.csv"
)

TABLES = ROOT / "outputs" / "tables"
FIGURES = ROOT / "outputs" / "figures"

TABLES.mkdir(parents=True, exist_ok=True)
FIGURES.mkdir(parents=True, exist_ok=True)


TARGET = "target_log_growth_2y"
TARGET_PCT = "target_pct_change_2y"
ID = "codice_comune"

INDICES = {
    "DRI base": "dri_base",
    "DRI": "dri",
    "Core": "index_core",
    "Extended": "index_extended",
}


def evaluate(d, column):
    y = d[TARGET]
    decline = (y < 0).astype(int)

    percentile = (
        d.groupby("anno")[column]
        .rank(pct=True)
    )

    top20 = percentile >= 0.80

    return {
        "pearson": d[column].corr(y, method="pearson"),
        "spearman": d[column].corr(y, method="spearman"),
        "auc_decline": roc_auc_score(decline, d[column]),
        "decline_rate_all": decline.mean(),
        "decline_rate_top20": decline[top20].mean(),
    }


def bootstrap_validation(d, B=1000, seed=42):
    rng = np.random.default_rng(seed)

    groups = {
        code: g.copy()
        for code, g in d.groupby(ID)
    }

    municipalities = np.array(list(groups))
    results = []

    for _ in range(B):
        sampled = rng.choice(
            municipalities,
            size=len(municipalities),
            replace=True,
        )

        boot = pd.concat(
            [groups[m] for m in sampled],
            ignore_index=True,
        )

        decline = (boot[TARGET] < 0).astype(int)
        rho = {}
        auc = {}

        for name, column in INDICES.items():
            rho[name] = boot[column].corr(
                boot[TARGET],
                method="spearman",
            )

            auc[name] = roc_auc_score(
                decline,
                boot[column],
            )

        results.append({
            "dri_minus_dri_base_spearman":
                rho["DRI base"] - rho["DRI"],

            "dri_minus_dri_base_auc":
                auc["DRI"] - auc["DRI base"],

            "core_minus_dri_spearman":
                rho["DRI"] - rho["Core"],

            "extended_minus_dri_spearman":
                rho["DRI"] - rho["Extended"],

            "core_minus_dri_auc":
                auc["Core"] - auc["DRI"],

            "extended_minus_dri_auc":
                auc["Extended"] - auc["DRI"],
        })

    return pd.DataFrame(results)


df = pd.read_csv(
    INPUT,
    dtype={ID: str},
)

df[ID] = df[ID].str.zfill(6)

# Main validation:
# observed targets only, 2018-2023
main = df[
    (df["anno"] <= 2023)
    & (df["sample_type"] == "core")
].copy()

# 2024 kept separate because the target uses estimated 2026 population
sens2024 = df[
    df["anno"] == 2024
].copy()


print("=" * 50)
print("COMPOSITE INDEX VALIDATION")
print("=" * 50)
print("Main observations:", len(main))
print("Municipalities:", main[ID].nunique())
print(
    "Years:",
    main["anno"].min(),
    "-",
    main["anno"].max(),
)


# Overall validation

overall = []

for name, column in INDICES.items():
    result = evaluate(main, column)
    result["index"] = name
    overall.append(result)

overall = pd.DataFrame(overall)[
    [
        "index",
        "pearson",
        "spearman",
        "auc_decline",
        "decline_rate_all",
        "decline_rate_top20",
    ]
]


# Validation by year

year_rows = []

for year, d in main.groupby("anno"):
    for name, column in INDICES.items():
        year_rows.append({
            "year": year,
            "index": name,
            **evaluate(d, column),
        })

by_year = pd.DataFrame(year_rows)


# Quintile validation

quintile_rows = []

for name, column in INDICES.items():
    temp = main.copy()

    percentile = (
        temp.groupby("anno")[column]
        .rank(pct=True)
    )

    temp["quintile"] = (
        np.ceil(percentile * 5)
        .clip(1, 5)
        .astype(int)
    )

    q = (
        temp.groupby("quintile")[TARGET]
        .agg(["mean", "median", "count"])
        .reset_index()
    )

    q["mean_pct_change"] = (
        temp.groupby("quintile")[TARGET_PCT]
        .mean()
        .values
    )

    q["median_pct_change"] = (
        temp.groupby("quintile")[TARGET_PCT]
        .median()
        .values
    )

    q["decline_rate"] = (
        temp.assign(
            decline=temp[TARGET] < 0
        )
        .groupby("quintile")["decline"]
        .mean()
        .values
    )

    q["index"] = name

    quintile_rows.append(q)

quintiles = pd.concat(
    quintile_rows,
    ignore_index=True,
)


# Municipality-cluster bootstrap

print("\nRunning municipality-cluster bootstrap...")

boot = bootstrap_validation(
    main,
    B=1000,
)

observed = (
    overall
    .set_index("index")
)

observed_improvements = {
    "dri_minus_dri_base_spearman":
        observed.loc["DRI base", "spearman"]
        - observed.loc["DRI", "spearman"],

    "dri_minus_dri_base_auc":
        observed.loc["DRI", "auc_decline"]
        - observed.loc["DRI base", "auc_decline"],

    "core_minus_dri_spearman":
        observed.loc["DRI", "spearman"]
        - observed.loc["Core", "spearman"],

    "extended_minus_dri_spearman":
        observed.loc["DRI", "spearman"]
        - observed.loc["Extended", "spearman"],

    "core_minus_dri_auc":
        observed.loc["Core", "auc_decline"]
        - observed.loc["DRI", "auc_decline"],

    "extended_minus_dri_auc":
        observed.loc["Extended", "auc_decline"]
        - observed.loc["DRI", "auc_decline"],
}

bootstrap_summary = []

for column in boot.columns:
    values = boot[column].dropna()

    bootstrap_summary.append({
        "comparison": column,
        "estimate": observed_improvements[column],
        "bootstrap_mean": values.mean(),
        "ci_2.5": values.quantile(0.025),
        "ci_97.5": values.quantile(0.975),
        "probability_improvement": (values > 0).mean(),
    })

bootstrap_summary = pd.DataFrame(
    bootstrap_summary
)


# 2024 provisional sensitivity

sensitivity = []

for name, column in INDICES.items():
    result = evaluate(
        sens2024,
        column,
    )

    result["index"] = name
    sensitivity.append(result)

sensitivity = pd.DataFrame(
    sensitivity
)


# Save tables

overall.to_csv(
    TABLES / "index_validation_overall.csv",
    index=False,
)

by_year.to_csv(
    TABLES / "index_validation_by_year.csv",
    index=False,
)

quintiles.to_csv(
    TABLES / "index_validation_quintiles.csv",
    index=False,
)

bootstrap_summary.to_csv(
    TABLES / "index_validation_bootstrap.csv",
    index=False,
)

sensitivity.to_csv(
    TABLES / "index_validation_2024_sensitivity.csv",
    index=False,
)


# Quintile figure

fig, ax = plt.subplots(
    figsize=(8, 5)
)

for name in INDICES:
    q = quintiles[
        quintiles["index"] == name
    ]

    ax.plot(
        q["quintile"],
        q["mean_pct_change"],
        marker="o",
        label=name,
    )

ax.axhline(
    0,
    linewidth=1,
)

ax.set_xlabel(
    "Vulnerability quintile (1 = low, 5 = high)"
)

ax.set_ylabel(
    "Mean future two-year population change (%)"
)

ax.set_title(
    "Future population change by vulnerability quintile"
)

ax.legend()

fig.tight_layout()

fig.savefig(
    FIGURES / "index_validation_quintiles.png",
    dpi=300,
)

plt.close(fig)


# Console output

print("\n" + "=" * 50)
print("OVERALL VALIDATION: 2018-2023")
print("=" * 50)
print(
    overall.round(4).to_string(index=False)
)

print("\n" + "=" * 50)
print("QUINTILES")
print("=" * 50)
print(
    quintiles.round(4).to_string(index=False)
)

print("\n" + "=" * 50)
print("CLUSTER BOOTSTRAP")
print("=" * 50)
print(
    bootstrap_summary.round(4).to_string(index=False)
)

print("\n" + "=" * 50)
print("2024 SENSITIVITY — PROVISIONAL")
print("=" * 50)
print(
    sensitivity.round(4).to_string(index=False)
)

print("\nValidation completed.")