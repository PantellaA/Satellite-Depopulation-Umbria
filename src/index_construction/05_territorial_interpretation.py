from pathlib import Path
import pandas as pd
import geopandas as gpd
import matplotlib.pyplot as plt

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


# ---------------------------------------------------------
# LOAD
# ---------------------------------------------------------

df = pd.read_csv(
    INDEX_FILE,
    dtype={"codice_comune": str}
)

geo = gpd.read_file(BOUNDARY_FILE)

df["codice_comune"] = df["codice_comune"].str.zfill(6)
geo["codice_comune"] = geo["codice_comune"].astype(str).str.zfill(6)

latest = df[df["anno"] == 2024].copy()


# ---------------------------------------------------------
# 1. 2024 RANKING
# ---------------------------------------------------------

ranking = latest[
    [
        "codice_comune",
        "comune",
        "dri",
        "index_core",
        "index_extended",
        "rank_dri",
        "rank_core",
        "rank_extended",
    ]
].copy()

ranking["eo_rank_shift"] = (
    ranking["rank_dri"]
    - ranking["rank_core"]
)

# Positive:
# municipality moves toward HIGHER vulnerability
# after VIIRS is added.

ranking = ranking.sort_values(
    "rank_core"
)

ranking.to_csv(
    TABLES / "territorial_ranking_2024.csv",
    index=False
)


# ---------------------------------------------------------
# 2. BIGGEST EO RANKING SHIFTS
# ---------------------------------------------------------

shifts = ranking.sort_values(
    "eo_rank_shift",
    ascending=False
)

shifts.to_csv(
    TABLES / "territorial_eo_rank_shifts_2024.csv",
    index=False
)


# ---------------------------------------------------------
# 3. 2018 -> 2024 RELATIVE EVOLUTION
# ---------------------------------------------------------

r2018 = df[df["anno"] == 2018][
    ["codice_comune", "comune", "rank_core", "index_core"]
].copy()

r2024 = df[df["anno"] == 2024][
    ["codice_comune", "rank_core", "index_core"]
].copy()

evolution = r2018.merge(
    r2024,
    on="codice_comune",
    suffixes=("_2018", "_2024")
)

evolution["rank_change_2018_2024"] = (
    evolution["rank_core_2018"]
    - evolution["rank_core_2024"]
)

# Positive = moved toward relatively higher vulnerability.

evolution = evolution.sort_values(
    "rank_change_2018_2024",
    ascending=False
)

evolution.to_csv(
    TABLES / "territorial_rank_evolution_2018_2024.csv",
    index=False
)


# ---------------------------------------------------------
# 4. MAP DATA
# ---------------------------------------------------------

map2024 = geo.merge(
    ranking,
    on="codice_comune",
    how="left"
)

if map2024["index_core"].isna().any():
    raise ValueError("Some municipalities did not match the index data.")


# ---------------------------------------------------------
# MAP 1 — 2024 EO-ENHANCED INDEX
# ---------------------------------------------------------

fig, ax = plt.subplots(figsize=(8, 10))

map2024.plot(
    column="index_core",
    legend=True,
    edgecolor="white",
    linewidth=0.4,
    ax=ax,
    legend_kwds={
        "label": "Relative vulnerability score"
    }
)

ax.set_title(
    "EO-Enhanced Demographic Vulnerability — Umbria, 2024"
)

ax.axis("off")

fig.tight_layout()

fig.savefig(
    FIGURES / "map_eo_enhanced_index_2024.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)


# ---------------------------------------------------------
# MAP 2 — EFFECT OF ADDING VIIRS
# ---------------------------------------------------------

fig, ax = plt.subplots(figsize=(8, 10))

map2024.plot(
    column="eo_rank_shift",
    legend=True,
    edgecolor="white",
    linewidth=0.4,
    ax=ax,
    legend_kwds={
        "label": "Ranking shift after adding EO"
    }
)

ax.set_title(
    "Effect of EO Information on Vulnerability Ranking — 2024"
)

ax.axis("off")

fig.tight_layout()

fig.savefig(
    FIGURES / "map_eo_rank_shift_2024.png",
    dpi=300,
    bbox_inches="tight"
)

plt.close(fig)


# ---------------------------------------------------------
# PRINT RESULTS
# ---------------------------------------------------------

print("=" * 60)
print("TERRITORIAL INTERPRETATION")
print("=" * 60)

print("\nTOP 10 VULNERABLE MUNICIPALITIES — 2024")

print(
    ranking[
        [
            "rank_core",
            "comune",
            "index_core"
        ]
    ]
    .head(10)
    .round(3)
    .to_string(index=False)
)


print("\n" + "=" * 60)
print("LARGEST UPWARD SHIFTS AFTER ADDING VIIRS")
print("=" * 60)

print(
    shifts[
        [
            "comune",
            "rank_dri",
            "rank_core",
            "eo_rank_shift"
        ]
    ]
    .head(10)
    .to_string(index=False)
)


print("\n" + "=" * 60)
print("LARGEST DOWNWARD SHIFTS AFTER ADDING VIIRS")
print("=" * 60)

print(
    shifts[
        [
            "comune",
            "rank_dri",
            "rank_core",
            "eo_rank_shift"
        ]
    ]
    .tail(10)
    .sort_values("eo_rank_shift")
    .to_string(index=False)
)


print("\n" + "=" * 60)
print("LARGEST RELATIVE VULNERABILITY INCREASES: 2018 -> 2024")
print("=" * 60)

print(
    evolution[
        [
            "comune",
            "rank_core_2018",
            "rank_core_2024",
            "rank_change_2018_2024"
        ]
    ]
    .head(10)
    .to_string(index=False)
)


print("\nFigures saved in:")
print(FIGURES)

print("\nTables saved in:")
print(TABLES)