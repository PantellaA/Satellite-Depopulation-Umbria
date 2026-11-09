"""Re-run the temporal predictive screening against a richer demographic baseline.

The original screening (compare_baseline_satellite_models.py, compare_ridge_models.py,
compare_random_forest_models.py) compares:
    M0 = log population + 1y/2y past growth
    M1 = M0 + lagged EO (NDVI, VH, VIIRS)

Here the demographic baseline also includes the ISTAT age-structure indicators:
    M0_full = M0 + log(old-age index) + share of residents aged 20-39
    M1_full = M0_full + lagged EO

Same temporally ordered design: for test origin t, train only on origins whose
two-year target year is <= t (outcomes observable at the prediction date).
"""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression, RidgeCV
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


TARGET = "target_log_growth_2y"
TEST_YEARS = [2020, 2021, 2022, 2023]

COMPACT = ["log_pop", "growth_log_past_1y", "growth_log_past_2y"]
AGE = ["log_old_age_index", "share_young_adults"]
EO = [
    "s2_ndvi_summer_mean_lag1",
    "s1_vh_annual_mean_lag1",
    "viirs_rad_annual_weighted_mean_lag1",
]

FEATURE_SETS = {
    "M0_compact": COMPACT,
    "M1_compact": COMPACT + EO,
    "M0_full": COMPACT + AGE,
    "M1_full": COMPACT + AGE + EO,
}


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()
PROCESSED = ROOT / "DATASET" / "processed"
TABLE_DIR = ROOT / "outputs" / "tables"


def models():
    return {
        "OLS": lambda: Pipeline([("s", StandardScaler()), ("m", LinearRegression())]),
        "Ridge": lambda: Pipeline([("s", StandardScaler()),
                                   ("m", RidgeCV(alphas=np.logspace(-3, 3, 25)))]),
        "RandomForest": lambda: RandomForestRegressor(
            n_estimators=500, min_samples_leaf=5, random_state=42, n_jobs=-1),
    }


def load():
    df = pd.read_csv(PROCESSED / "modeling_dataset_lagged_eo.csv",
                     dtype={"codice_comune": str})
    age = pd.read_csv(PROCESSED / "umbria_age_structure_2014_2026.csv",
                      dtype={"codice_comune": str})
    age["log_old_age_index"] = np.log(age["old_age_index"])
    df = df.merge(age[["codice_comune", "anno", "log_old_age_index", "share_young_adults"]],
                  on=["codice_comune", "anno"], how="left", validate="1:1")
    core = df[df["sample_type"] == "core"].copy()
    needed = sorted(set(sum(FEATURE_SETS.values(), [])) | {TARGET})
    if core[needed].isna().any().any():
        raise ValueError("Missing values in modeling variables.")
    return core


def main():
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    core = load()

    preds = []
    for test_year in TEST_YEARS:
        train = core[core["target_year"] <= test_year]
        test = core[core["anno"] == test_year]
        assert len(test) == 92
        for model_name, make in models().items():
            for set_name, feats in FEATURE_SETS.items():
                m = make().fit(train[feats], train[TARGET])
                preds.append(pd.DataFrame({
                    "test_year": test_year, "model": model_name, "feature_set": set_name,
                    "codice_comune": test["codice_comune"].values,
                    "y_true": test[TARGET].values, "y_pred": m.predict(test[feats]),
                }))
    preds = pd.concat(preds, ignore_index=True)

    rows = []
    for (model_name, set_name), d in preds.groupby(["model", "feature_set"]):
        rows.append({
            "model": model_name, "feature_set": set_name,
            "mae": mean_absolute_error(d.y_true, d.y_pred),
            "rmse": np.sqrt(mean_squared_error(d.y_true, d.y_pred)),
        })
    perf = pd.DataFrame(rows)

    wide = perf.pivot(index="model", columns="feature_set", values="mae")
    summary = pd.DataFrame({
        "mae_M0_compact": wide["M0_compact"],
        "mae_M0_full": wide["M0_full"],
        "mae_M1_full": wide["M1_full"],
        "age_gain_pct": 100 * (wide["M0_compact"] - wide["M0_full"]) / wide["M0_compact"],
        "eo_gain_vs_compact_pct": 100 * (wide["M0_compact"] - wide["M1_compact"]) / wide["M0_compact"],
        "eo_gain_vs_full_pct": 100 * (wide["M0_full"] - wide["M1_full"]) / wide["M0_full"],
    }).reset_index()

    perf.to_csv(TABLE_DIR / "full_demographic_baseline_performance.csv", index=False)
    summary.to_csv(TABLE_DIR / "full_demographic_baseline_summary.csv", index=False)

    print("=" * 60)
    print("PREDICTIVE SCREENING WITH FULL DEMOGRAPHIC BASELINE")
    print("=" * 60)
    print(summary.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
