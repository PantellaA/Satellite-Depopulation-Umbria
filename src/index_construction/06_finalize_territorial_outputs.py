from pathlib import Path

import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm


ROOT = Path(__file__).resolve().parents[2]

INDEX_FILE = (
    ROOT / "DATASET" / "processed"
    / "depopulation_composite_indices_2018_2024.csv"
)

BOUNDARY_FILE = (
    ROOT / "DATASET" / "processed"
    / "umbria_municipalities_2026.geojson"
)

TABLES = ROOT / "outputs" / "tables"
FIGURES = ROOT / "outputs" / "figures"

TABLES.mkdir(parents=True, exist_ok=True)
FIGURES.mkdir(parents=True, exist_ok=True)


# =========================================================
# LOAD
# =========================================================

df = pd.read_csv(
    INDEX_FILE,
    dtype={"codice_comune": str}
)

geo = gpd.read_file(BOUNDARY_FILE)

df["codice_comune"] = df["codice_comune"].str.zfill(6)
geo["codice_comune"] = geo["codice_comune"].astype(str).str.zfill(6)

latest = df[df["anno"] == 2024].copy()


# =========================================================
# 2024 RANKING + EO EFFECT
# =========================================================

latest["eo_rank_shift"] = (
    latest["rank_dri"]
    - latest["rank_core"]
)

top_vulnerable = (
    latest.sort_values("rank_core")
    .head(10)
    .copy()
)

top_up = (
    latest.sort_values(
        "eo_rank_shift",
        ascending=False
    )
    .head(10)
    .copy()
)

top_down = (
    latest.sort_values(
        "eo_rank_shift",
        ascending=True
    )
    .head(10)
    .copy()
)


# =========================================================
# 2018 -> 2024 RELATIVE CHANGE
# =========================================================

d2018 = df[df["anno"] == 2018][
    [
        "codice_comune",
        "comune",
        "rank_core",
        "index_core"
    ]
].copy()

d2024 = df[df["anno"] == 2024][
    [
        "codice_comune",
        "rank_core",
        "index_core"
    ]
].copy()

evolution = d2018.merge(
    d2024,
    on="codice_comune",
    suffixes=("_2018", "_2024")
)

evolution["rank_change"] = (
    evolution["rank_core_2018"]
    - evolution["rank_core_2024"]
)

top_relative_increase = (
    evolution.sort_values(
        "rank_change",
        ascending=False
    )
    .head(10)
    .copy()
)

top_relative_decrease = (
    evolution.sort_values(
        "rank_change",
        ascending=True
    )
    .head(10)
    .copy()
)


# =========================================================
# FINAL SUMMARY TABLE
# =========================================================

summary_rows = []

for position, (_, row) in enumerate(
    top_vulnerable.iterrows(),
    start=1
):
    summary_rows.append({
        "category": "Highest vulnerability 2024",
        "position": position,
        "codice_comune": row["codice_comune"],
        "comune": row["comune"],
        "value": row["index_core"],
        "detail_1": row["rank_core"],
        "detail_2": row["rank_dri"]
    })

for position, (_, row) in enumerate(
    top_up.iterrows(),
    start=1
):
    summary_rows.append({
        "category": "Largest upward EO shift 2024",
        "position": position,
        "codice_comune": row["codice_comune"],
        "comune": row["comune"],
        "value": row["eo_rank_shift"],
        "detail_1": row["rank_dri"],
        "detail_2": row["rank_core"]
    })

for position, (_, row) in enumerate(
    top_down.iterrows(),
    start=1
):
    summary_rows.append({
        "category": "Largest downward EO shift 2024",
        "position": position,
        "codice_comune": row["codice_comune"],
        "comune": row["comune"],
        "value": row["eo_rank_shift"],
        "detail_1": row["rank_dri"],
        "detail_2": row["rank_core"]
    })

for position, (_, row) in enumerate(
    top_relative_increase.iterrows(),
    start=1
):
    summary_rows.append({
        "category": "Largest relative increase 2018-2024",
        "position": position,
        "codice_comune": row["codice_comune"],
        "comune": row["comune"],
        "value": row["rank_change"],
        "detail_1": row["rank_core_2018"],
        "detail_2": row["rank_core_2024"]
    })

for position, (_, row) in enumerate(
    top_relative_decrease.iterrows(),
    start=1
):
    summary_rows.append({
        "category": "Largest relative decrease 2018-2024",
        "position": position,
        "codice_comune": row["codice_comune"],
        "comune": row["comune"],
        "value": row["rank_change"],
        "detail_1": row["rank_core_2018"],
        "detail_2": row["rank_core_2024"]
    })

summary = pd.DataFrame(summary_rows)

summary.to_csv(
    TABLES / "territorial_summary_final.csv",
    index=False,
    encoding="utf-8-sig"
)


# =========================================================
# MAP DATA
# =========================================================

map2024 = geo.merge(
    latest[
        [
            "codice_comune",
            "comune",
            "index_core",
            "rank_core",
            "eo_rank_shift"
        ]
    ],
    on="codice_comune",
    how="left"
)

if map2024["index_core"].isna().any():
    raise ValueError(
        "Some municipalities did not match."
    )


# =========================================================
# MAP 1
# EO-ENHANCED VULNERABILITY
# =========================================================

max_abs_index = abs(
    map2024["index_core"]
).max()

norm_index = TwoSlopeNorm(
    vmin=-max_abs_index,
    vcenter=0,
    vmax=max_abs_index
)

fig, ax = plt.subplots(figsize=(8, 10))

map2024.plot(
    column="index_core",
    cmap="RdBu_r",
    norm=norm_index,
    edgecolor="white",
    linewidth=0.5,
    legend=True,
    ax=ax,
    legend_kwds={
        "label":
            "Relative vulnerability score\n"
            "(0 = annual regional mean)",
        "shrink": 0.75
    }
)

# Label top 5 only
top5_codes = set(
    top_vulnerable[
        "codice_comune"
    ].head(5)
)

for _, row in map2024.iterrows():

    if row["codice_comune"] in top5_codes:

        point = row.geometry.representative_point()

        ax.annotate(
            row["comune"],
            xy=(point.x, point.y),
            xytext=(3, 3),
            textcoords="offset points",
            fontsize=7
        )

ax.set_title(
    "EO-Enhanced Demographic Vulnerability\n"
    "Umbria, 2024",
    fontsize=14
)

ax.axis("off")

fig.tight_layout()

fig.savefig(
    FIGURES
    / "map_eo_enhanced_index_2024_final.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)


# =========================================================
# MAP 2
# RANKING EFFECT OF VIIRS
# =========================================================

max_abs_shift = abs(
    map2024["eo_rank_shift"]
).max()

norm_shift = TwoSlopeNorm(
    vmin=-max_abs_shift,
    vcenter=0,
    vmax=max_abs_shift
)

fig, ax = plt.subplots(figsize=(8, 10))

map2024.plot(
    column="eo_rank_shift",
    cmap="RdBu_r",
    norm=norm_shift,
    edgecolor="white",
    linewidth=0.5,
    legend=True,
    ax=ax,
    legend_kwds={
        "label":
            "Change in vulnerability rank\n"
            "(positive = higher risk after EO)",
        "shrink": 0.75
    }
)

ax.set_title(
    "How VIIRS Changes the Demographic Vulnerability Ranking\n"
    "Umbria, 2024",
    fontsize=14
)

ax.axis("off")

fig.tight_layout()

fig.savefig(
    FIGURES
    / "map_eo_rank_shift_2024_final.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)


# =========================================================
# OPTIONAL BAR CHART
# Biggest EO ranking changes
# =========================================================

plot_data = pd.concat([
    top_up[
        ["comune", "eo_rank_shift"]
    ].head(5),
    top_down[
        ["comune", "eo_rank_shift"]
    ].head(5)
]).sort_values("eo_rank_shift")

fig, ax = plt.subplots(figsize=(8, 6))

ax.barh(
    plot_data["comune"],
    plot_data["eo_rank_shift"]
)

ax.axvline(
    0,
    linewidth=1
)

ax.set_xlabel(
    "Change in vulnerability ranking"
)

ax.set_title(
    "Largest Ranking Changes After Adding VIIRS — 2024"
)

fig.tight_layout()

fig.savefig(
    FIGURES
    / "eo_rank_shift_top_municipalities_2024.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)


# =========================================================
# PRINT FINAL TABLES
# =========================================================

print("=" * 65)
print("FINAL TERRITORIAL OUTPUTS")
print("=" * 65)


print("\nTOP 10 VULNERABLE — 2024")

print(
    top_vulnerable[
        [
            "rank_core",
            "comune",
            "index_core"
        ]
    ]
    .round(3)
    .to_string(index=False)
)


print("\nTOP 10 UPWARD EO SHIFTS — 2024")

print(
    top_up[
        [
            "comune",
            "rank_dri",
            "rank_core",
            "eo_rank_shift"
        ]
    ]
    .to_string(index=False)
)


print("\nTOP 10 DOWNWARD EO SHIFTS — 2024")

print(
    top_down[
        [
            "comune",
            "rank_dri",
            "rank_core",
            "eo_rank_shift"
        ]
    ]
    .to_string(index=False)
)


print("\nLARGEST RELATIVE INCREASES — 2018 TO 2024")

print(
    top_relative_increase[
        [
            "comune",
            "rank_core_2018",
            "rank_core_2024",
            "rank_change"
        ]
    ]
    .to_string(index=False)
)


print("\nLARGEST RELATIVE DECREASES — 2018 TO 2024")

print(
    top_relative_decrease[
        [
            "comune",
            "rank_core_2018",
            "rank_core_2024",
            "rank_change"
        ]
    ]
    .to_string(index=False)
)


print("\nSaved:")
print("- territorial_summary_final.csv")
print("- map_eo_enhanced_index_2024_final.png")
print("- map_eo_rank_shift_2024_final.png")
print("- eo_rank_shift_top_municipalities_2024.png")