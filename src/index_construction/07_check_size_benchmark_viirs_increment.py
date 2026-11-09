from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score


ROOT = Path(__file__).resolve().parents[2]

INPUT = ROOT / "DATASET" / "processed" / "depopulation_composite_indices_2018_2024.csv"
OUTPUT_DIR = ROOT / "outputs" / "tables"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def residualize(y, controls):
    X = np.column_stack([np.ones(len(controls)), np.asarray(controls, dtype=float)])
    beta = np.linalg.lstsq(X, np.asarray(y, dtype=float), rcond=None)[0]
    return np.asarray(y, dtype=float) - X @ beta


def correlation(x, y):
    return np.corrcoef(x, y)[0, 1]


def ols_r2(y, predictors):
    X = np.column_stack([np.ones(len(predictors)), np.asarray(predictors, dtype=float)])
    y = np.asarray(y, dtype=float)
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    fitted = X @ beta
    ss_res = np.sum((y - fitted) ** 2)
    ss_tot = np.sum((y - y.mean()) ** 2)
    return 1 - ss_res / ss_tot


def main():
    df = pd.read_csv(INPUT)
    df = df[df["sample_type"] == "core"].copy()

    target = df["target_log_growth_2y"]
    decline = (target < 0).astype(int)

    indicators = {
        "Population size only": "demographic_structural_fragility",
        "Age structure only": "demographic_age_structure",
        "DRI base (size + momentum)": "dri_base",
        "DRI": "dri",
        "Core": "index_core",
        "Extended": "index_extended",
    }

    benchmark = pd.DataFrame([
        {
            "indicator": name,
            "pearson": df[column].corr(target, method="pearson"),
            "spearman": df[column].corr(target, method="spearman"),
            "auc_decline": roc_auc_score(decline, df[column]),
        }
        for name, column in indicators.items()
    ])
    benchmark.to_csv(OUTPUT_DIR / "size_only_index_benchmark.csv", index=False)

    viirs = df["viirs_rad_annual_weighted_mean_lag1"]
    log_pop = df["log_pop"]
    year_dummies = pd.get_dummies(df["anno"].astype(str), drop_first=True, dtype=float)

    controls = np.column_stack([log_pop.to_numpy(), year_dummies.to_numpy()])
    partial_pearson = correlation(residualize(viirs, controls), residualize(target, controls))

    rank_controls = np.column_stack([
        log_pop.rank(method="average").to_numpy(),
        year_dummies.to_numpy(),
    ])
    partial_rank = correlation(
        residualize(viirs.rank(method="average"), rank_controls),
        residualize(target.rank(method="average"), rank_controls),
    )

    r2_size = ols_r2(target, controls)
    r2_size_viirs = ols_r2(
        target,
        np.column_stack([log_pop.to_numpy(), viirs.to_numpy(), year_dummies.to_numpy()]),
    )

    # Same test, conditioning on the full demographic block used by the DRI
    # (size, momentum, age structure) and using log VIIRS as in the index.
    log_viirs = np.log(viirs)
    full_controls = np.column_stack([
        log_pop.to_numpy(),
        df["demographic_momentum"].to_numpy(),
        df["demographic_age_structure"].to_numpy(),
        year_dummies.to_numpy(),
    ])
    full_rank_controls = np.column_stack([
        log_pop.rank(method="average").to_numpy(),
        df["demographic_momentum"].rank(method="average").to_numpy(),
        df["demographic_age_structure"].rank(method="average").to_numpy(),
        year_dummies.to_numpy(),
    ])
    r2_full = ols_r2(target, full_controls)
    r2_full_viirs = ols_r2(
        target, np.column_stack([full_controls, log_viirs.to_numpy()])
    )
    full_results = pd.DataFrame([{
        "partial_pearson_logviirs_target":
            correlation(residualize(log_viirs, full_controls),
                        residualize(target, full_controls)),
        "partial_rank_correlation_logviirs_target":
            correlation(residualize(log_viirs.rank(method="average"), full_rank_controls),
                        residualize(target.rank(method="average"), full_rank_controls)),
        "r2_full_demography_year": r2_full,
        "r2_full_demography_logviirs_year": r2_full_viirs,
        "delta_r2_logviirs": r2_full_viirs - r2_full,
    }])
    full_results.to_csv(
        OUTPUT_DIR / "viirs_increment_beyond_full_demography.csv", index=False
    )

    viirs_results = pd.DataFrame([{
        "viirs_logpop_pearson": viirs.corr(log_pop, method="pearson"),
        "viirs_logpop_spearman": viirs.corr(log_pop, method="spearman"),
        "partial_pearson_viirs_target": partial_pearson,
        "partial_rank_correlation_viirs_target": partial_rank,
        "r2_population_size_year": r2_size,
        "r2_population_size_viirs_year": r2_size_viirs,
        "delta_r2_viirs": r2_size_viirs - r2_size,
    }])
    viirs_results.to_csv(OUTPUT_DIR / "viirs_increment_beyond_population_size.csv", index=False)

    print("\nPopulation-size benchmark")
    print(benchmark.round(4).to_string(index=False))
    print("\nVIIRS conditional on population size")
    print(viirs_results.round(4).to_string(index=False))
    print("\nLog VIIRS conditional on full demographic block")
    print(full_results.round(4).to_string(index=False))


if __name__ == "__main__":
    main()
