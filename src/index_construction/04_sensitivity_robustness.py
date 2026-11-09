from pathlib import Path
import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]

INPUT = (
    ROOT / "DATASET" / "processed"
    / "depopulation_composite_indices_2018_2024.csv"
)

OUT = ROOT / "outputs" / "tables"
OUT.mkdir(parents=True, exist_ok=True)

TARGET = "target_log_growth_2y"

POP = "log_pop"
G1 = "growth_log_past_1y"
G2 = "growth_log_past_2y"

VIIRS = "viirs_rad_annual_weighted_mean_lag1"
NDVI = "s2_ndvi_summer_mean_lag1"
VH = "s1_vh_annual_mean_lag1"

# Age-structure inputs created in 02_build_composite_indices.py
OLD_AGE = "log_old_age_index"
YOUNG = "share_young_adults"


def z_by_year(df, col):
    mean = df.groupby("anno")[col].transform("mean")
    sd = df.groupby("anno")[col].transform("std")
    return (df[col] - mean) / sd


def minmax_by_year(df, col):
    low = df.groupby("anno")[col].transform("min")
    high = df.groupby("anno")[col].transform("max")
    return (df[col] - low) / (high - low)


def standardize_derived(df, x):
    temp = pd.DataFrame({
        "anno": df["anno"],
        "x": x
    })

    mean = temp.groupby("anno")["x"].transform("mean")
    sd = temp.groupby("anno")["x"].transform("std")

    return (x - mean) / sd


def build_indices(df, normalization="z", demo_weight=0.5, viirs_scale="log"):
    """
    Returns:
        core index
        extended index

    The primary specification uses annual z-scores, 50/50 weights and log VIIRS.
    The demographic block always has three equally weighted dimensions:
    population size, demographic momentum and age structure.
    """

    eo_weight = 1 - demo_weight

    work = df.copy()
    work["_viirs"] = (
        np.log(work[VIIRS]) if viirs_scale == "log" else work[VIIRS]
    )

    if normalization == "z":

        # Orientation: higher = higher vulnerability
        pop = -z_by_year(work, POP)
        g1 = -z_by_year(work, G1)
        g2 = -z_by_year(work, G2)
        old = z_by_year(work, OLD_AGE)
        young = -z_by_year(work, YOUNG)

        viirs = -z_by_year(work, "_viirs")
        ndvi = z_by_year(work, NDVI)
        vh = z_by_year(work, VH)

        momentum = standardize_derived(work, (g1 + g2) / 2)
        age = standardize_derived(work, (old + young) / 2)
        dri = standardize_derived(work, (pop + momentum + age) / 3)

        eoi_core = viirs
        eoi_extended = standardize_derived(work, (viirs + ndvi + vh) / 3)

        core = standardize_derived(
            work, demo_weight * dri + eo_weight * eoi_core
        )
        extended = standardize_derived(
            work, demo_weight * dri + eo_weight * eoi_extended
        )

    elif normalization == "minmax":

        # All components between 0 and 1.
        # Higher = higher vulnerability.
        pop = 1 - minmax_by_year(work, POP)
        g1 = 1 - minmax_by_year(work, G1)
        g2 = 1 - minmax_by_year(work, G2)
        old = minmax_by_year(work, OLD_AGE)
        young = 1 - minmax_by_year(work, YOUNG)

        viirs = 1 - minmax_by_year(work, "_viirs")

        # Empirical orientation for extended version
        ndvi = minmax_by_year(work, NDVI)
        vh = minmax_by_year(work, VH)

        momentum = (g1 + g2) / 2
        age = (old + young) / 2
        dri = (pop + momentum + age) / 3

        eoi_core = viirs
        eoi_extended = (viirs + ndvi + vh) / 3

        core = demo_weight * dri + eo_weight * eoi_core
        extended = demo_weight * dri + eo_weight * eoi_extended

    else:
        raise ValueError("Unknown normalization.")

    return core, extended


def yearly_rank_correlation(df, a, b):
    values = []

    for _, d in df.groupby("anno"):
        values.append(
            d[a].corr(
                d[b],
                method="spearman"
            )
        )

    return np.mean(values)


def yearly_top20_overlap(df, a, b):
    overlaps = []

    for _, d in df.groupby("anno"):

        n = int(np.ceil(len(d) * 0.20))

        top_a = set(
            d.nlargest(n, a)["codice_comune"]
        )

        top_b = set(
            d.nlargest(n, b)["codice_comune"]
        )

        overlaps.append(
            len(top_a & top_b) / n
        )

    return np.mean(overlaps)


df = pd.read_csv(
    INPUT,
    dtype={"codice_comune": str}
)

df["codice_comune"] = (
    df["codice_comune"]
    .str.zfill(6)
)

print("=" * 55)
print("INDEX SENSITIVITY AND ROBUSTNESS")
print("=" * 55)

print("Observations:", len(df))
print("Municipalities:", df["codice_comune"].nunique())
print("Years:", df["anno"].min(), "-", df["anno"].max())


specifications = [
    ("z", 0.50, "log"),
    ("z", 0.70, "log"),
    ("z", 0.30, "log"),
    ("minmax", 0.50, "log"),
    ("z", 0.50, "raw"),
]

variant_names = []

for norm, demo_w, viirs_scale in specifications:

    core, extended = build_indices(
        df,
        normalization=norm,
        demo_weight=demo_w,
        viirs_scale=viirs_scale,
    )

    tag = f"{norm}_{int(demo_w*100)}_{int((1-demo_w)*100)}"
    if viirs_scale != "log":
        tag += f"_{viirs_scale}viirs"

    core_name = f"core_{tag}"
    ext_name = f"extended_{tag}"

    df[core_name] = core
    df[ext_name] = extended

    variant_names.extend([
        core_name,
        ext_name
    ])


BASE_CORE = "core_z_50_50"
BASE_EXT = "extended_z_50_50"


# Can use 2018-2024 because target is not involved.

robustness_rows = []

for variant in variant_names:

    base = (
        BASE_CORE
        if variant.startswith("core")
        else BASE_EXT
    )

    robustness_rows.append({
        "variant": variant,
        "baseline": base,

        "mean_yearly_rank_correlation":
            yearly_rank_correlation(
                df,
                base,
                variant
            ),

        "mean_top20_overlap":
            yearly_top20_overlap(
                df,
                base,
                variant
            )
    })

robustness = pd.DataFrame(
    robustness_rows
)



# 2018-2023 only.
# This is descriptive sensitivity, NOT model selection

validation = df[
    (df["anno"] <= 2023)
    & (df["sample_type"] == "core")
].copy()

performance_rows = []

for variant in variant_names:

    rho = validation[variant].corr(
        validation[TARGET],
        method="spearman"
    )

    # Year-specific quintiles
    percentile = (
        validation.groupby("anno")[variant]
        .rank(pct=True)
    )

    validation["_q"] = (
        np.ceil(percentile * 5)
        .clip(1, 5)
        .astype(int)
    )

    qmeans = (
        validation.groupby("_q")[TARGET]
        .mean()
    )

    # Q5 - Q1:
    # More negative means better separation in expected direction
    q5_q1 = (
        qmeans.loc[5]
        - qmeans.loc[1]
    )

    performance_rows.append({
        "variant": variant,
        "spearman_target": rho,
        "q1_mean_growth": qmeans.loc[1],
        "q5_mean_growth": qmeans.loc[5],
        "q5_minus_q1": q5_q1
    })

performance = pd.DataFrame(
    performance_rows
)



top_rows = []

for year, d in df.groupby("anno"):

    n = int(np.ceil(len(d) * 0.20))

    for variant in variant_names:

        base = (
            BASE_CORE
            if variant.startswith("core")
            else BASE_EXT
        )

        base_top = set(
            d.nlargest(n, base)["codice_comune"]
        )

        variant_top = set(
            d.nlargest(n, variant)["codice_comune"]
        )

        top_rows.append({
            "year": year,
            "variant": variant,
            "overlap": len(
                base_top & variant_top
            ) / n
        })

top_stability = pd.DataFrame(
    top_rows
)


robustness.to_csv(
    OUT / "index_robustness_rankings.csv",
    index=False
)

performance.to_csv(
    OUT / "index_robustness_target_sensitivity.csv",
    index=False
)

top_stability.to_csv(
    OUT / "index_robustness_top20_by_year.csv",
    index=False
)


print("\n" + "=" * 55)
print("RANKING ROBUSTNESS")
print("=" * 55)

print(
    robustness
    .round(3)
    .to_string(index=False)
)

print("\n" + "=" * 55)
print("TARGET SENSITIVITY — 2018-2023")
print("=" * 55)

print(
    performance
    .round(4)
    .to_string(index=False)
)

print("\nInterpretation:")
print("- Rank correlation close to 1 = rankings are stable.")
print("- Top20 overlap close to 1 = same high-risk municipalities.")
print("- Negative target Spearman = expected direction.")
print("- Negative Q5-Q1 = high-risk municipalities decline more.")
print()
print("IMPORTANT:")
print("Alternative specifications are sensitivity checks.")
print("They are NOT used to choose the best-performing index.")