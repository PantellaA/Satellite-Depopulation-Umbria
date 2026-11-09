from pathlib import Path

import numpy as np
import pandas as pd


POP = "log_pop"
GROWTH_1Y = "growth_log_past_1y"
GROWTH_2Y = "growth_log_past_2y"

VIIRS = "viirs_rad_annual_weighted_mean_lag1"
NDVI = "s2_ndvi_summer_mean_lag1"
VH = "s1_vh_annual_mean_lag1"

OLD_AGE_INDEX = "old_age_index"
YOUNG_ADULTS = "share_young_adults"

TARGET = "target_log_growth_2y"


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()

INPUT_FILE = (
    ROOT / "DATASET" / "processed"
    / "modeling_dataset_lagged_eo.csv"
)

AGE_FILE = (
    ROOT / "DATASET" / "processed"
    / "umbria_age_structure_2014_2026.csv"
)

OUTPUT_FILE = (
    ROOT / "DATASET" / "processed"
    / "depopulation_composite_indices_2018_2024.csv"
)

TABLE_DIR = ROOT / "outputs" / "tables"


def zscore_by_year(df, column):
    mean = df.groupby("anno")[column].transform("mean")
    sd = df.groupby("anno")[column].transform("std")

    if (sd == 0).any():
        raise ValueError(
            f"Zero annual standard deviation for {column}."
        )

    return (df[column] - mean) / sd


def standardize_series_by_year(df, series):
    temp = pd.DataFrame({
        "anno": df["anno"],
        "value": series,
    })

    mean = temp.groupby("anno")["value"].transform("mean")
    sd = temp.groupby("anno")["value"].transform("std")

    if (sd == 0).any():
        raise ValueError(
            "Zero annual standard deviation "
            "in derived index component."
        )

    return (temp["value"] - mean) / sd


def rank_high_risk(df, column):
    return (
        df.groupby("anno")[column]
        .rank(
            ascending=False,
            method="min",
        )
        .astype(int)
    )


def percentile_high_risk(df, column):
    return (
        df.groupby("anno")[column]
        .rank(
            pct=True,
            ascending=True,
        )
        * 100
    )


def main():
    TABLE_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(
        INPUT_FILE,
        dtype={"codice_comune": str},
    )

    df["codice_comune"] = (
        df["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )

    # ISTAT age structure on 1 January of the origin year t.
    age = pd.read_csv(
        AGE_FILE,
        dtype={"codice_comune": str},
    )
    df = df.merge(
        age[["codice_comune", "anno", OLD_AGE_INDEX, YOUNG_ADULTS]],
        on=["codice_comune", "anno"],
        how="left",
        validate="1:1",
    )

    # Both indicators are strongly right-skewed (VIIRS skewness ~3.5;
    # old-age index up to ~1900 in the smallest municipalities), so they
    # enter the index in logs before annual standardization.
    df["log_old_age_index"] = np.log(df[OLD_AGE_INDEX])
    df["log_viirs_lag1"] = np.log(df[VIIRS])

    df = (
        df.sort_values(["anno", "codice_comune"])
        .reset_index(drop=True)
    )

    print("=" * 38)
    print("COMPOSITE INDEX CONSTRUCTION")
    print("=" * 38)
    print("Observations:", len(df))
    print("Municipalities:", df["codice_comune"].nunique())
    print(
        "Years:",
        df["anno"].min(),
        "-",
        df["anno"].max(),
    )

    required = [
        POP,
        GROWTH_1Y,
        GROWTH_2Y,
        VIIRS,
        NDVI,
        VH,
        "log_old_age_index",
        YOUNG_ADULTS,
        TARGET,
        "anno",
        "codice_comune",
        "comune",
        "sample_type",
        "eo_feature_year",
    ]

    missing_columns = [
        col for col in required
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            "Missing required columns: "
            + str(missing_columns)
        )

    predictors = [
        POP,
        GROWTH_1Y,
        GROWTH_2Y,
        VIIRS,
        NDVI,
        VH,
        "log_old_age_index",
        YOUNG_ADULTS,
    ]

    missing_values = df[predictors].isna().sum()

    if missing_values.sum() > 0:
        print(missing_values[missing_values > 0])
        raise ValueError(
            "Missing predictor values detected."
        )

    observations_per_year = (
        df.groupby("anno").size()
    )

    print("\nObservations per year:")
    print(observations_per_year.to_string())

    if not (observations_per_year == 92).all():
        raise ValueError(
            "Expected 92 municipalities per year."
        )

    # Annual z-scores
    df["z_log_pop"] = zscore_by_year(df, POP)
    df["z_growth_1y"] = zscore_by_year(df, GROWTH_1Y)
    df["z_growth_2y"] = zscore_by_year(df, GROWTH_2Y)
    df["z_viirs"] = zscore_by_year(df, "log_viirs_lag1")
    df["z_old_age_index"] = zscore_by_year(df, "log_old_age_index")
    df["z_young_adults"] = zscore_by_year(df, YOUNG_ADULTS)
    df["z_ndvi"] = zscore_by_year(df, NDVI)
    df["z_vh"] = zscore_by_year(df, VH)

    # All risk components are oriented so that high = higher vulnerability.
    df["risk_population_size"] = -df["z_log_pop"]
    df["risk_growth_1y"] = -df["z_growth_1y"]
    df["risk_growth_2y"] = -df["z_growth_2y"]
    df["risk_viirs"] = -df["z_viirs"]
    df["risk_old_age_index"] = df["z_old_age_index"]
    df["risk_young_adults"] = -df["z_young_adults"]

    # Exploratory territorial-context orientations.
    df["risk_ndvi_context"] = df["z_ndvi"]
    df["risk_vh_context"] = df["z_vh"]

    df["demographic_structural_fragility"] = (
        df["risk_population_size"]
    )

    momentum_raw = (
        df["risk_growth_1y"]
        + df["risk_growth_2y"]
    ) / 2

    df["demographic_momentum"] = (
        standardize_series_by_year(
            df,
            momentum_raw,
        )
    )

    age_structure_raw = (
        df["risk_old_age_index"]
        + df["risk_young_adults"]
    ) / 2

    df["demographic_age_structure"] = (
        standardize_series_by_year(
            df,
            age_structure_raw,
        )
    )

    # Previous two-dimension DRI (size + momentum), kept as a benchmark.
    dri_base_raw = (
        df["demographic_structural_fragility"]
        + df["demographic_momentum"]
    ) / 2

    df["dri_base"] = standardize_series_by_year(
        df,
        dri_base_raw,
    )

    # Primary DRI: three equally weighted demographic dimensions.
    dri_raw = (
        df["demographic_structural_fragility"]
        + df["demographic_momentum"]
        + df["demographic_age_structure"]
    ) / 3

    df["dri"] = standardize_series_by_year(
        df,
        dri_raw,
    )

    # Primary EO block: VIIRS only.
    df["eoi_core"] = df["risk_viirs"]

    eoi_extended_raw = (
        df["risk_viirs"]
        + df["risk_ndvi_context"]
        + df["risk_vh_context"]
    ) / 3

    df["eoi_extended"] = (
        standardize_series_by_year(
            df,
            eoi_extended_raw,
        )
    )

    index_core_raw = (
        df["dri"]
        + df["eoi_core"]
    ) / 2

    df["index_core"] = (
        standardize_series_by_year(
            df,
            index_core_raw,
        )
    )

    index_extended_raw = (
        df["dri"]
        + df["eoi_extended"]
    ) / 2

    df["index_extended"] = (
        standardize_series_by_year(
            df,
            index_extended_raw,
        )
    )

    for name in [
        "dri",
        "index_core",
        "index_extended",
    ]:
        suffix = name.replace("index_", "")

        df[f"rank_{suffix}"] = (
            rank_high_risk(df, name)
        )


    for name in [
        "dri",
        "index_core",
        "index_extended",
    ]:
        suffix = name.replace("index_", "")

        df[f"percentile_{suffix}"] = (
            percentile_high_risk(df, name)
        )

    check_columns = [
        "dri",
        "eoi_core",
        "eoi_extended",
        "index_core",
        "index_extended",
    ]

    check = (
        df.groupby("anno")[check_columns]
        .agg(["mean", "std"])
    )

    print("\n" + "=" * 38)
    print("STANDARDIZATION CHECK")
    print("=" * 38)
    print(check.round(4).to_string())

    correlations = []

    for year, d in df.groupby("anno"):
        correlations.append({
            "year": year,
            "corr_dri_core": d["dri"].corr(
                d["index_core"],
                method="spearman",
            ),
            "corr_dri_extended": d["dri"].corr(
                d["index_extended"],
                method="spearman",
            ),
            "corr_core_extended": d["index_core"].corr(
                d["index_extended"],
                method="spearman",
            ),
            "corr_core_target": d["index_core"].corr(
                d[TARGET],
                method="spearman",
            ),
            "corr_extended_target": d["index_extended"].corr(
                d[TARGET],
                method="spearman",
            ),
        })

    correlation_table = pd.DataFrame(
        correlations
    )

    summary = (
        df.groupby("anno")[
            [
                "dri",
                "eoi_core",
                "eoi_extended",
                "index_core",
                "index_extended",
            ]
        ]
        .agg([
            "mean",
            "std",
            "min",
            "median",
            "max",
        ])
    )

    top_rows = []

    for year, d in df.groupby("anno"):
        for index_name in [
            "dri",
            "index_core",
            "index_extended",
        ]:
            top = (
                d.sort_values(
                    index_name,
                    ascending=False,
                )
                .head(10)
            )

            for position, (_, row) in enumerate(
                top.iterrows(),
                start=1,
            ):
                top_rows.append({
                    "year": year,
                    "index": index_name,
                    "position": position,
                    "codice_comune": row["codice_comune"],
                    "comune": row["comune"],
                    "score": row[index_name],
                })

    top_table = pd.DataFrame(
        top_rows
    )

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    correlation_table.to_csv(
        TABLE_DIR
        / "composite_index_correlations_by_year.csv",
        index=False,
        encoding="utf-8-sig",
    )

    summary.to_csv(
        TABLE_DIR
        / "composite_index_summary_by_year.csv",
        encoding="utf-8-sig",
    )

    top_table.to_csv(
        TABLE_DIR
        / "composite_index_top10_by_year.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print("\n" + "=" * 38)
    print("INDEX CORRELATIONS BY YEAR")
    print("=" * 38)

    print(
        correlation_table
        .round(3)
        .to_string(index=False)
    )

    latest_year = df["anno"].max()

    latest = top_table[
        (top_table["year"] == latest_year)
        & (top_table["index"] == "index_core")
    ]

    print("\n" + "=" * 38)
    print("TOP 10 HIGHEST-RISK MUNICIPALITIES")
    print("LATEST YEAR")
    print("=" * 38)

    print(
        latest[
            [
                "position",
                "comune",
                "score",
            ]
        ]
        .round(3)
        .to_string(index=False)
    )

    print("\n" + "=" * 38)
    print("COMPOSITE INDEX CONSTRUCTION COMPLETED")
    print("=" * 38)

    print("Dataset saved:")
    print(OUTPUT_FILE)

    print("\nTables saved:")
    print(TABLE_DIR)

    print("\nInterpretation:")
    print(
        "- Higher scores = higher relative "
        "depopulation vulnerability."
    )
    print(
        "- DRI = population size + demographic momentum "
        "+ age structure."
    )
    print(
        "- Core index = DRI + log VIIRS."
    )
    print(
        "- Extended index additionally includes "
        "NDVI and Sentinel-1 VH territorial context."
    )
    print(
        "- Extended EO orientations are exploratory "
        "and empirically informed."
    )
    print(
        "- 2024 is retained but remains provisional "
        "because its population target ends in 2026."
    )


if __name__ == "__main__":
    main()