"""What do night lights measure? A check against population density.

The VIIRS variable is the mean radiance over each municipality, i.e. light per
unit of area, so it should be closely related to population density, which can
be computed from official statistics alone:

    density = residents on 1 January / municipal area (2026 ISTAT boundaries)

This script compares the two:
- Spearman correlation between lagged VIIRS radiance and density;
- a Core-type index built with density instead of night lights;
- incremental R² of log VIIRS and log density over the full demographic block;
- 2024 DRI -> Core rank shifts against municipal area and density.
"""

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score


ROOT = Path(__file__).resolve().parents[2]

INDICES = ROOT / "DATASET" / "processed" / "depopulation_composite_indices_2018_2024.csv"
BOUNDARIES = ROOT / "DATASET" / "processed" / "umbria_municipalities_2026.geojson"
RANKING_2024 = ROOT / "outputs" / "tables" / "territorial_ranking_2024.csv"
OUTPUT_DIR = ROOT / "outputs" / "tables"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TARGET = "target_log_growth_2y"
VIIRS = "viirs_rad_annual_weighted_mean_lag1"


def zscore_by_year(df, values):
    values = pd.Series(np.asarray(values, dtype=float), index=df.index)
    grouped = values.groupby(df["anno"])
    return (values - grouped.transform("mean")) / grouped.transform("std")


def ols_r2(y, predictors):
    X = np.column_stack([np.ones(len(y)), np.asarray(predictors, dtype=float)])
    y = np.asarray(y, dtype=float)
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    fitted = X @ beta
    return 1 - np.sum((y - fitted) ** 2) / np.sum((y - y.mean()) ** 2)


def main():
    df = pd.read_csv(INDICES, dtype={"codice_comune": str})
    df["codice_comune"] = df["codice_comune"].str.zfill(6)

    boundaries = gpd.read_file(BOUNDARIES)
    if boundaries.crs is None or not boundaries.crs.is_projected:
        raise ValueError("Boundaries must be in a projected CRS to compute areas.")
    boundaries["codice_comune"] = boundaries["codice_comune"].astype(str).str.zfill(6)
    boundaries["area_km2"] = boundaries.geometry.area / 1e6

    df = df.merge(boundaries[["codice_comune", "area_km2"]], on="codice_comune",
                  how="left", validate="m:1")
    if df["area_km2"].isna().any():
        raise ValueError("Municipalities without boundary area.")

    df["density"] = df["popolazione"] / df["area_km2"]
    df["log_density"] = np.log(df["density"])

    # Density enters exactly like night lights in the Core index:
    # lower density -> higher vulnerability, standardized within year.
    df["risk_density"] = -zscore_by_year(df, df["log_density"])
    df["index_core_density"] = zscore_by_year(df, (df["dri"] + df["risk_density"]) / 2)

    core = df[df["sample_type"] == "core"].copy()
    target = core[TARGET]
    decline = (target < 0).astype(int)

    # 1. correlations with density, pooled and by year
    rows = []
    for label, d in [("2018-2023 pooled", core)] + [(str(y), g) for y, g in df.groupby("anno")]:
        rows.append({
            "sample": label,
            "spearman_viirs_density": d[VIIRS].corr(d["density"], method="spearman"),
            "spearman_viirs_population": d[VIIRS].corr(d["popolazione"], method="spearman"),
            "n": len(d),
        })
    correlations = pd.DataFrame(rows)

    # 2. index comparison on the main validation sample
    indicators = {
        "DRI": "dri",
        "Core (DRI + night lights)": "index_core",
        "Core with density instead of night lights": "index_core_density",
        "Night lights alone": "risk_viirs",
        "Density alone": "risk_density",
    }
    comparison = pd.DataFrame([{
        "indicator": name,
        "pearson": core[col].corr(target, method="pearson"),
        "spearman": core[col].corr(target, method="spearman"),
        "auc_decline": roc_auc_score(decline, core[col]),
    } for name, col in indicators.items()])

    # 3. incremental R² over the full demographic block (with year effects)
    year_dummies = pd.get_dummies(core["anno"].astype(str), drop_first=True, dtype=float).to_numpy()
    demography = np.column_stack([
        core["log_pop"].to_numpy(),
        core["demographic_momentum"].to_numpy(),
        core["demographic_age_structure"].to_numpy(),
        year_dummies,
    ])
    log_viirs = np.log(core[VIIRS].to_numpy())
    log_density = core["log_density"].to_numpy()
    r2_base = ols_r2(target, demography)
    r2_viirs = ols_r2(target, np.column_stack([demography, log_viirs]))
    r2_density = ols_r2(target, np.column_stack([demography, log_density]))
    r2_both = ols_r2(target, np.column_stack([demography, log_density, log_viirs]))
    increment = pd.DataFrame([
        {"specification": "full demography + year", "r2": r2_base, "delta_r2": np.nan},
        {"specification": "+ log VIIRS", "r2": r2_viirs, "delta_r2": r2_viirs - r2_base},
        {"specification": "+ log density", "r2": r2_density, "delta_r2": r2_density - r2_base},
        {"specification": "+ log density + log VIIRS", "r2": r2_both, "delta_r2": r2_both - r2_density},
    ])

    # 4. 2024 rank shifts (DRI -> Core) against area and density
    ranking = pd.read_csv(RANKING_2024, dtype={"codice_comune": str})
    ranking["codice_comune"] = ranking["codice_comune"].str.zfill(6)
    d24 = df[df["anno"] == 2024][["codice_comune", "area_km2", "density"]]
    ranking = ranking.merge(d24, on="codice_comune", how="left", validate="1:1")
    shifts = pd.DataFrame([{
        "spearman_shift_area": ranking["eo_rank_shift"].corr(ranking["area_km2"], method="spearman"),
        "spearman_shift_density": ranking["eo_rank_shift"].corr(ranking["density"], method="spearman"),
        "n": len(ranking),
    }])

    correlations.to_csv(OUTPUT_DIR / "viirs_density_correlations.csv", index=False)
    comparison.to_csv(OUTPUT_DIR / "viirs_density_index_comparison.csv", index=False)
    increment.to_csv(OUTPUT_DIR / "viirs_density_increment.csv", index=False)
    shifts.to_csv(OUTPUT_DIR / "viirs_density_rank_shift_2024.csv", index=False)

    print("=" * 60)
    print("NIGHT LIGHTS VERSUS POPULATION DENSITY")
    print("=" * 60)
    print("\nSpearman correlations")
    print(correlations.round(4).to_string(index=False))
    print("\nIndex comparison, 2018-2023")
    print(comparison.round(4).to_string(index=False))
    print("\nIncremental R² over the full demographic block")
    print(increment.round(4).to_string(index=False))
    print("\n2024 DRI -> Core rank shifts")
    print(shifts.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
