from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from sklearn.metrics import roc_auc_score


# ---------------------------------------------------------
# Paths
# ---------------------------------------------------------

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
ID = "codice_comune"

INDICES = {
    "DRI": "dri",
    "Core": "index_core",
    "Extended": "index_extended",
}


# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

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

    municipalities = np.array(list(groups.keys()))
    results = []

    for _ in range(B):

        sampled = rng.choice(
            municipalities,
            size=len(municipalities),
            replace=True
        )

        boot = pd.concat(
            [groups[m] for m in sampled],
            ignore_index=True
        )

        rho = {}
        auc = {}

        decline = (boot[TARGET] < 0).astype(int)

        for name, column in INDICES.items():
            rho[name] = boot[column].corr(
                boot[TARGET],
                method="spearman"
            )

            auc[name] = roc_auc_score(
                decline,
                boot[column]
            )

        results.append({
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


# ---------------------------------------------------------
# Load
# ---------------------------------------------------------

df = pd.read_csv(
    INPUT,
    dtype={ID: str}
)

df[ID] = df[ID].str.zfill(6)

# Main validation:
# only observed targets, 2018-2023
main = df[
    (df["anno"] <= 2023)
    & (df["sample_type"] == "core")
].copy()

# 2024 kept separate
sens2024 = df[df["anno"] == 2024].copy()

print("=" * 50)
print("COMPOSITE INDEX VALIDATION")
print("=" * 50)
print("Main observations:", len(main))
print("Municipalities:", main[ID].nunique())
print(
    "Years:",
    main["anno"].min(),
    "-",
    main["anno"].max()
)


# ---------------------------------------------------------
# 1. Overall validation
# ---------------------------------------------------------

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


# ---------------------------------------------------------
# 2. Validation by year
# ---------------------------------------------------------

year_rows = []

for year, d in main.groupby("anno"):
    for name, column in INDICES.items():

        result = evaluate(d, column)

        year_rows.append({
            "year": year,
            "index": name,
            **result
        })

by_year = pd.DataFrame(year_rows)


# ---------------------------------------------------------
# 3. Quintile validation
# ---------------------------------------------------------

quintile_rows = []

for name, column in INDICES.items():

    temp = main.copy()

    percentile = (
        temp.groupby("anno")[column]
        .rank(pct=True)
    )

    temp["quintile"] = np.ceil(
        percentile * 5
    ).clip(1, 5).astype(int)

    q = (
        temp.groupby("quintile")[TARGET]
        .agg(["mean", "median", "count"])
        .reset_index()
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
    ignore_index=True
)


# ---------------------------------------------------------
# 4. Cluster bootstrap
# ---------------------------------------------------------

print("\nRunning municipality-cluster bootstrap...")

boot = bootstrap_validation(
    main,
    B=1000
)

bootstrap_summary = []

for column in boot.columns:

    values = boot[column].dropna()

    bootstrap_summary.append({
        "comparison": column,
        "estimate": values.mean(),
        "ci_2.5": values.quantile(0.025),
        "ci_97.5": values.quantile(0.975),
        "probability_improvement": (values > 0).mean(),
    })

bootstrap_summary = pd.DataFrame(
    bootstrap_summary
)


# ---------------------------------------------------------
# 5. 2024 sensitivity
# ---------------------------------------------------------

sensitivity = []

for name, column in INDICES.items():

    result = evaluate(
        sens2024,
        column
    )

    result["index"] = name
    sensitivity.append(result)

sensitivity = pd.DataFrame(sensitivity)


# ---------------------------------------------------------
# Save tables
# ---------------------------------------------------------

overall.to_csv(
    TABLES / "index_validation_overall.csv",
    index=False
)

by_year.to_csv(
    TABLES / "index_validation_by_year.csv",
    index=False
)

quintiles.to_csv(
    TABLES / "index_validation_quintiles.csv",
    index=False
)

bootstrap_summary.to_csv(
    TABLES / "index_validation_bootstrap.csv",
    index=False
)

sensitivity.to_csv(
    TABLES / "index_validation_2024_sensitivity.csv",
    index=False
)


# ---------------------------------------------------------
# Quintile figure
# ---------------------------------------------------------

fig, ax = plt.subplots(figsize=(8, 5))

for name in INDICES:

    q = quintiles[
        quintiles["index"] == name
    ]

    ax.plot(
        q["quintile"],
        q["mean"] * 100,
        marker="o",
        label=name
    )

ax.axhline(0, linewidth=1)

ax.set_xlabel("Vulnerability quintile (1 = low, 5 = high)")
ax.set_ylabel("Mean future population change (%)")
ax.set_title("Future population change by vulnerability quintile")
ax.legend()

fig.tight_layout()

fig.savefig(
    FIGURES / "index_validation_quintiles.png",
    dpi=300
)

plt.close(fig)


# ---------------------------------------------------------
# Print
# ---------------------------------------------------------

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