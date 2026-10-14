from pathlib import Path

import numpy as np
import pandas as pd


# =========================================================
# PROJECT ROOT
# =========================================================

def find_project_root():
    current = Path(__file__).resolve().parent

    for parent in [current, *current.parents]:
        if (
            (parent / "src").exists()
            and (parent / "requirements.txt").exists()
        ):
            return parent

    raise RuntimeError("Project root not found.")


PROJECT_DIR = find_project_root()


# =========================================================
# PATHS
# =========================================================

INPUT_FILE = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
    / "modeling_dataset_lagged_eo.csv"
)

OUTPUT_FILE = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
    / "depopulation_composite_indices_2018_2024.csv"
)

TABLE_DIR = (
    PROJECT_DIR
    / "outputs"
    / "tables"
)

TABLE_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# =========================================================
# VARIABLES
# =========================================================

POP = "log_pop"

GROWTH_1Y = "growth_log_past_1y"

GROWTH_2Y = "growth_log_past_2y"

VIIRS = "viirs_rad_annual_weighted_mean_lag1"

NDVI = "s2_ndvi_summer_mean_lag1"

VH = "s1_vh_annual_mean_lag1"

TARGET = "target_log_growth_2y"


# =========================================================
# HELPERS
# =========================================================

def zscore_by_year(
    df,
    column
):
    """
    Standardize one variable separately within each year.

    z_it = (x_it - annual mean) / annual sd
    """

    annual_mean = (
        df.groupby("anno")[column]
        .transform("mean")
    )

    annual_sd = (
        df.groupby("anno")[column]
        .transform("std")
    )

    if (annual_sd == 0).any():
        raise ValueError(
            f"Zero annual standard deviation for {column}."
        )

    return (
        df[column]
        -
        annual_mean
    ) / annual_sd


def standardize_series_by_year(
    df,
    series
):
    """
    Year-wise standardization for a derived Series.
    """

    temp = pd.DataFrame({
        "anno": df["anno"],
        "value": series
    })

    annual_mean = (
        temp.groupby("anno")["value"]
        .transform("mean")
    )

    annual_sd = (
        temp.groupby("anno")["value"]
        .transform("std")
    )

    if (annual_sd == 0).any():
        raise ValueError(
            "Zero annual standard deviation "
            "in derived index component."
        )

    return (
        temp["value"]
        -
        annual_mean
    ) / annual_sd


def rank_high_risk(
    df,
    column
):
    """
    Rank 1 = highest vulnerability.
    """

    return (
        df.groupby("anno")[column]
        .rank(
            ascending=False,
            method="min"
        )
        .astype(int)
    )


def percentile_high_risk(
    df,
    column
):
    """
    Higher values = higher relative risk.

    Returns approximately 0-100.
    """

    return (
        df.groupby("anno")[column]
        .rank(
            pct=True,
            ascending=True
        )
        *
        100
    )


# =========================================================
# MAIN
# =========================================================

def main():

    # =====================================================
    # LOAD
    # =====================================================

    df = pd.read_csv(
        INPUT_FILE,
        dtype={
            "codice_comune": str
        }
    )

    df["codice_comune"] = (
        df["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )

    df = (
        df.sort_values(
            [
                "anno",
                "codice_comune"
            ]
        )
        .reset_index(drop=True)
    )


    print(
        "======================================"
    )
    print(
        "COMPOSITE INDEX CONSTRUCTION"
    )
    print(
        "======================================"
    )

    print(
        "Observations:",
        len(df)
    )

    print(
        "Municipalities:",
        df["codice_comune"].nunique()
    )

    print(
        "Years:",
        df["anno"].min(),
        "-",
        df["anno"].max()
    )


    # =====================================================
    # CHECK INPUTS
    # =====================================================

    required = [
        POP,
        GROWTH_1Y,
        GROWTH_2Y,
        VIIRS,
        NDVI,
        VH,
        TARGET,
        "anno",
        "codice_comune",
        "comune",
        "sample_type",
        "eo_feature_year",
    ]

    missing_columns = [
        column
        for column in required
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            "Missing required columns: "
            + str(missing_columns)
        )

    missing_values = (
        df[
            [
                POP,
                GROWTH_1Y,
                GROWTH_2Y,
                VIIRS,
                NDVI,
                VH,
            ]
        ]
        .isna()
        .sum()
    )

    if missing_values.sum() > 0:

        print(
            missing_values[
                missing_values > 0
            ]
        )

        raise ValueError(
            "Missing predictor values detected."
        )


    # =====================================================
    # CHECK BALANCED PANEL
    # =====================================================

    observations_per_year = (
        df.groupby("anno")
        .size()
    )

    print()
    print(
        "Observations per year:"
    )

    print(
        observations_per_year.to_string()
    )

    if not (
        observations_per_year == 92
    ).all():

        raise ValueError(
            "Expected 92 municipalities per year."
        )


    # =====================================================
    # 1. YEAR-WISE STANDARDIZATION
    # =====================================================

    df["z_log_pop"] = (
        zscore_by_year(
            df,
            POP
        )
    )

    df["z_growth_1y"] = (
        zscore_by_year(
            df,
            GROWTH_1Y
        )
    )

    df["z_growth_2y"] = (
        zscore_by_year(
            df,
            GROWTH_2Y
        )
    )

    df["z_viirs"] = (
        zscore_by_year(
            df,
            VIIRS
        )
    )

    df["z_ndvi"] = (
        zscore_by_year(
            df,
            NDVI
        )
    )

    df["z_vh"] = (
        zscore_by_year(
            df,
            VH
        )
    )


    # =====================================================
    # 2. ORIENTATION
    #
    # Every component:
    #
    # HIGH = HIGHER DEPOPULATION VULNERABILITY
    # =====================================================

    # Smaller municipality -> higher structural vulnerability
    df["risk_population_size"] = (
        -df["z_log_pop"]
    )

    # More negative previous growth -> higher vulnerability
    df["risk_growth_1y"] = (
        -df["z_growth_1y"]
    )

    df["risk_growth_2y"] = (
        -df["z_growth_2y"]
    )

    # Lower nighttime activity -> higher vulnerability
    df["risk_viirs"] = (
        -df["z_viirs"]
    )

    # -----------------------------------------------------
    # EXTENDED EO INDICATORS
    #
    # IMPORTANT:
    #
    # These orientations are empirical, not universal.
    #
    # Higher NDVI and higher VH showed a stable negative
    # cross-sectional association with future demographic
    # growth in the development sample.
    #
    # They must therefore be interpreted as territorial
    # context indicators, not causal risk factors.
    # -----------------------------------------------------

    df["risk_ndvi_context"] = (
        df["z_ndvi"]
    )

    df["risk_vh_context"] = (
        df["z_vh"]
    )


    # =====================================================
    # 3. DEMOGRAPHIC DIMENSIONS
    # =====================================================

    # -----------------------------------------------------
    # STRUCTURAL FRAGILITY
    # -----------------------------------------------------

    df[
        "demographic_structural_fragility"
    ] = (
        df["risk_population_size"]
    )


    # -----------------------------------------------------
    # DEMOGRAPHIC MOMENTUM
    #
    # 1-year and 2-year growth belong to the same conceptual
    # dimension, therefore we average them first.
    # -----------------------------------------------------

    momentum_raw = (
        (
            df["risk_growth_1y"]
            +
            df["risk_growth_2y"]
        )
        /
        2
    )

    df[
        "demographic_momentum"
    ] = (
        standardize_series_by_year(
            df,
            momentum_raw
        )
    )


    # =====================================================
    # 4. DEMOGRAPHIC RISK INDEX
    #
    # Equal weight:
    #
    # 50% structural fragility
    # 50% demographic momentum
    # =====================================================

    dri_raw = (
        (
            df[
                "demographic_structural_fragility"
            ]
            +
            df[
                "demographic_momentum"
            ]
        )
        /
        2
    )

    df["dri"] = (
        standardize_series_by_year(
            df,
            dri_raw
        )
    )


    # =====================================================
    # 5. CORE EO COMPONENT
    #
    # Theory-oriented specification:
    #
    # VIIRS only.
    # =====================================================

    df["eoi_core"] = (
        df["risk_viirs"]
    )


    # =====================================================
    # 6. EXTENDED EO COMPONENT
    #
    # Equal weight among:
    #
    # VIIRS
    # Sentinel-2 NDVI
    # Sentinel-1 VH
    #
    # Then re-standardized so that the EO block has
    # unit variance within each year.
    # =====================================================

    eoi_extended_raw = (
        (
            df["risk_viirs"]
            +
            df["risk_ndvi_context"]
            +
            df["risk_vh_context"]
        )
        /
        3
    )

    df["eoi_extended"] = (
        standardize_series_by_year(
            df,
            eoi_extended_raw
        )
    )


    # =====================================================
    # 7. CORE COMPOSITE INDEX
    #
    # 50% demographic block
    # 50% EO block
    # =====================================================

    index_core_raw = (
        (
            df["dri"]
            +
            df["eoi_core"]
        )
        /
        2
    )

    df["index_core"] = (
        standardize_series_by_year(
            df,
            index_core_raw
        )
    )


    # =====================================================
    # 8. EXTENDED COMPOSITE INDEX
    #
    # Again:
    #
    # 50% demographic block
    # 50% EO block
    # =====================================================

    index_extended_raw = (
        (
            df["dri"]
            +
            df["eoi_extended"]
        )
        /
        2
    )

    df["index_extended"] = (
        standardize_series_by_year(
            df,
            index_extended_raw
        )
    )


    # =====================================================
    # 9. RANKINGS
    #
    # Rank 1 = highest vulnerability.
    # =====================================================

    df["rank_dri"] = (
        rank_high_risk(
            df,
            "dri"
        )
    )

    df["rank_core"] = (
        rank_high_risk(
            df,
            "index_core"
        )
    )

    df["rank_extended"] = (
        rank_high_risk(
            df,
            "index_extended"
        )
    )


    # =====================================================
    # 10. PERCENTILE SCORES
    #
    # Close to 100 = relatively high vulnerability.
    # =====================================================

    df["percentile_dri"] = (
        percentile_high_risk(
            df,
            "dri"
        )
    )

    df["percentile_core"] = (
        percentile_high_risk(
            df,
            "index_core"
        )
    )

    df["percentile_extended"] = (
        percentile_high_risk(
            df,
            "index_extended"
        )
    )


    # =====================================================
    # CHECK STANDARDIZATION
    # =====================================================

    check_columns = [
        "dri",
        "eoi_core",
        "eoi_extended",
        "index_core",
        "index_extended",
    ]

    check = (
        df.groupby("anno")[
            check_columns
        ]
        .agg(
            ["mean", "std"]
        )
    )

    print()
    print(
        "======================================"
    )
    print(
        "STANDARDIZATION CHECK"
    )
    print(
        "======================================"
    )

    print(
        check.round(4).to_string()
    )


    # =====================================================
    # INDEX CORRELATIONS
    # =====================================================

    correlations = []

    for year, d in df.groupby("anno"):

        correlations.append({

            "year":
                year,

            "corr_dri_core":
                d["dri"].corr(
                    d["index_core"],
                    method="spearman"
                ),

            "corr_dri_extended":
                d["dri"].corr(
                    d["index_extended"],
                    method="spearman"
                ),

            "corr_core_extended":
                d["index_core"].corr(
                    d["index_extended"],
                    method="spearman"
                ),

            "corr_core_target":
                d["index_core"].corr(
                    d[TARGET],
                    method="spearman"
                ),

            "corr_extended_target":
                d["index_extended"].corr(
                    d[TARGET],
                    method="spearman"
                ),
        })


    correlation_table = (
        pd.DataFrame(
            correlations
        )
    )


    # =====================================================
    # IMPORTANT:
    #
    # Target correlations are descriptive diagnostics only.
    #
    # The target was NOT used in constructing the CORE
    # index.
    #
    # NDVI and VH orientation in the EXTENDED version was
    # informed by previous development-sample analyses.
    #
    # Therefore the extended version must not be presented
    # as independently validated on the same years.
    # =====================================================


    # =====================================================
    # SUMMARY BY YEAR
    # =====================================================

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
        .agg(
            [
                "mean",
                "std",
                "min",
                "median",
                "max",
            ]
        )
    )


    # =====================================================
    # TOP-RISK MUNICIPALITIES
    # =====================================================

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
                    ascending=False
                )
                .head(10)
            )

            for position, (_, row) in enumerate(
                top.iterrows(),
                start=1
            ):

                top_rows.append({

                    "year":
                        year,

                    "index":
                        index_name,

                    "position":
                        position,

                    "codice_comune":
                        row[
                            "codice_comune"
                        ],

                    "comune":
                        row[
                            "comune"
                        ],

                    "score":
                        row[
                            index_name
                        ],
                })


    top_table = pd.DataFrame(
        top_rows
    )


    # =====================================================
    # SAVE
    # =====================================================

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    correlation_table.to_csv(
        TABLE_DIR
        / "composite_index_correlations_by_year.csv",
        index=False,
        encoding="utf-8-sig"
    )

    summary.to_csv(
        TABLE_DIR
        / "composite_index_summary_by_year.csv",
        encoding="utf-8-sig"
    )

    top_table.to_csv(
        TABLE_DIR
        / "composite_index_top10_by_year.csv",
        index=False,
        encoding="utf-8-sig"
    )


    # =====================================================
    # PRINT MAIN RESULTS
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "INDEX CORRELATIONS BY YEAR"
    )
    print(
        "======================================"
    )

    print(
        correlation_table
        .round(3)
        .to_string(
            index=False
        )
    )


    print()
    print(
        "======================================"
    )
    print(
        "TOP 10 HIGHEST-RISK MUNICIPALITIES"
    )
    print(
        "LATEST YEAR"
    )
    print(
        "======================================"
    )

    latest_year = (
        df["anno"].max()
    )

    latest = (
        top_table[
            (
                top_table["year"]
                ==
                latest_year
            )
            &
            (
                top_table["index"]
                ==
                "index_core"
            )
        ]
    )

    print(
        latest[
            [
                "position",
                "comune",
                "score",
            ]
        ]
        .round(3)
        .to_string(
            index=False
        )
    )


    print()
    print(
        "======================================"
    )
    print(
        "COMPOSITE INDEX CONSTRUCTION COMPLETED"
    )
    print(
        "======================================"
    )

    print(
        "Dataset saved:"
    )

    print(
        OUTPUT_FILE
    )

    print()

    print(
        "Tables saved:"
    )

    print(
        TABLE_DIR
    )

    print()

    print(
        "Interpretation:"
    )

    print(
        "- Higher scores = higher relative "
        "depopulation vulnerability."
    )

    print(
        "- Core index = demographic vulnerability "
        "+ VIIRS."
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