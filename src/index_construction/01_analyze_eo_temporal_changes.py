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

OUTPUT_DATASET = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
    / "modeling_dataset_with_eo_changes.csv"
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
# TARGET
# =========================================================

TARGET = "target_log_growth_2y"


# =========================================================
# EARTH OBSERVATION LEVEL FEATURES
#
# These are already lagged:
# for prediction origin t they refer to EO_(t-1)
# =========================================================

LEVEL_FEATURES = {

    "Sentinel-2 NDVI":
        "s2_ndvi_summer_mean_lag1",

    "Sentinel-1 VH":
        "s1_vh_annual_mean_lag1",

    "VIIRS":
        "viirs_rad_annual_weighted_mean_lag1",
}


# =========================================================
# CHANGE FEATURES
#
# delta EO_(t-1) =
# EO_(t-1) - EO_(t-2)
# =========================================================

CHANGE_FEATURES = {

    "Sentinel-2 NDVI":
        "delta_s2_ndvi_summer_mean",

    "Sentinel-1 VH":
        "delta_s1_vh_annual_mean",

    "VIIRS":
        "delta_viirs_rad_annual_weighted_mean",
}


# =========================================================
# CORRELATION HELPERS
# =========================================================

def safe_corr(x, y, method="pearson"):

    pair = pd.DataFrame({
        "x": x,
        "y": y
    }).dropna()

    if len(pair) < 3:
        return np.nan

    if (
        pair["x"].std() == 0
        or pair["y"].std() == 0
    ):
        return np.nan

    return pair[
        ["x", "y"]
    ].corr(
        method=method
    ).iloc[0, 1]


# =========================================================
# WITHIN-MUNICIPALITY TRANSFORMATION
#
# Removes time-invariant differences between municipalities.
# =========================================================

def municipality_demean(
    df,
    column
):

    return (
        df[column]
        -
        df.groupby(
            "codice_comune"
        )[column]
        .transform("mean")
    )


# =========================================================
# TWO-WAY FIXED-EFFECT TRANSFORMATION
#
# Removes:
# - permanent municipality differences
# - common differences between years
#
# For a balanced panel:
#
# x_it - x_i. - x_.t + x_..
# =========================================================

def two_way_demean(
    df,
    column
):

    municipality_mean = (
        df.groupby(
            "codice_comune"
        )[column]
        .transform("mean")
    )

    year_mean = (
        df.groupby(
            "anno"
        )[column]
        .transform("mean")
    )

    grand_mean = (
        df[column].mean()
    )

    return (
        df[column]
        -
        municipality_mean
        -
        year_mean
        +
        grand_mean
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
                "codice_comune",
                "anno"
            ]
        )
        .reset_index(drop=True)
    )


    print(
        "======================================"
    )
    print(
        "EO TEMPORAL CHANGE ANALYSIS"
    )
    print(
        "======================================"
    )

    print(
        "Input observations:",
        len(df)
    )

    print(
        "Municipalities:",
        df[
            "codice_comune"
        ].nunique()
    )

    print(
        "Years:",
        df["anno"].min(),
        "-",
        df["anno"].max()
    )


    # =====================================================
    # CHECK REQUIRED FEATURES
    # =====================================================

    required = (
        list(
            LEVEL_FEATURES.values()
        )
        +
        [
            TARGET,
            "anno",
            "sample_type",
            "codice_comune",
            "eo_feature_year",
        ]
    )

    missing_columns = [
        c
        for c in required
        if c not in df.columns
    ]

    if missing_columns:

        raise ValueError(
            "Missing columns: "
            + str(
                missing_columns
            )
        )


    # =====================================================
    # BUILD TEMPORAL DIFFERENCES
    # =====================================================

    for sensor in LEVEL_FEATURES:

        level_col = (
            LEVEL_FEATURES[
                sensor
            ]
        )

        change_col = (
            CHANGE_FEATURES[
                sensor
            ]
        )

        df[change_col] = (
            df.groupby(
                "codice_comune"
            )[level_col]
            .diff()
        )


    # =====================================================
    # EO YEARS ASSOCIATED WITH CHANGE
    #
    # Example:
    #
    # prediction origin = 2020
    # EO lagged level = 2019
    #
    # delta = EO_2019 - EO_2018
    # =====================================================

    change_columns = (
        list(
            CHANGE_FEATURES.values()
        )
    )

    valid_change = (
        df[
            change_columns
        ]
        .notna()
        .all(axis=1)
    )

    df[
        "eo_change_end_year"
    ] = np.where(
        valid_change,
        df["eo_feature_year"],
        np.nan
    )

    df[
        "eo_change_start_year"
    ] = np.where(
        valid_change,
        df["eo_feature_year"] - 1,
        np.nan
    )


    # =====================================================
    # SAVE DATASET WITH CHANGES
    #
    # Includes 2024, but 2024 will NOT be used
    # in the exploratory target analysis below.
    # =====================================================

    df.to_csv(
        OUTPUT_DATASET,
        index=False,
        encoding="utf-8-sig"
    )


    # =====================================================
    # CORE DEVELOPMENT SAMPLE
    #
    # 2018 cannot have an EO temporal difference because
    # reliable EO_2016 is not available.
    #
    # Therefore:
    #
    # 2019-2023
    #
    # 92 municipalities x 5 years = 460 observations.
    #
    # 2024 is intentionally excluded.
    # =====================================================

    analysis = (
        df[
            (df["sample_type"] == "core")
            &
            valid_change
        ]
        .copy()
    )


    print()
    print(
        "======================================"
    )
    print(
        "CHANGE ANALYSIS SAMPLE"
    )
    print(
        "======================================"
    )

    print(
        "Observations:",
        len(analysis)
    )

    print(
        "Municipalities:",
        analysis[
            "codice_comune"
        ].nunique()
    )

    print(
        "Prediction origins:",
        analysis["anno"].min(),
        "-",
        analysis["anno"].max()
    )


    # =====================================================
    # EXPECTED BALANCED PANEL CHECK
    # =====================================================

    expected_years = [
        2019,
        2020,
        2021,
        2022,
        2023
    ]

    if sorted(
        analysis[
            "anno"
        ].unique()
    ) != expected_years:

        raise ValueError(
            "Unexpected analysis years."
        )

    counts_by_year = (
        analysis
        .groupby("anno")
        .size()
    )

    if not (
        counts_by_year == 92
    ).all():

        raise ValueError(
            "Panel is not balanced by year."
        )

    counts_by_municipality = (
        analysis
        .groupby(
            "codice_comune"
        )
        .size()
    )

    if not (
        counts_by_municipality
        ==
        len(expected_years)
    ).all():

        raise ValueError(
            "Panel is not balanced by municipality."
        )


    # =====================================================
    # SUMMARY OF EO CHANGES
    # =====================================================

    summary_rows = []

    for sensor, column in CHANGE_FEATURES.items():

        # Overall
        s = analysis[
            column
        ]

        summary_rows.append({

            "sensor":
                sensor,

            "year":
                "overall",

            "n":
                s.count(),

            "mean":
                s.mean(),

            "std":
                s.std(),

            "min":
                s.min(),

            "q25":
                s.quantile(0.25),

            "median":
                s.median(),

            "q75":
                s.quantile(0.75),

            "max":
                s.max(),
        })


        # By year
        for year in expected_years:

            sy = (
                analysis.loc[
                    analysis["anno"]
                    ==
                    year,
                    column
                ]
            )

            summary_rows.append({

                "sensor":
                    sensor,

                "year":
                    year,

                "n":
                    sy.count(),

                "mean":
                    sy.mean(),

                "std":
                    sy.std(),

                "min":
                    sy.min(),

                "q25":
                    sy.quantile(0.25),

                "median":
                    sy.median(),

                "q75":
                    sy.quantile(0.75),

                "max":
                    sy.max(),
            })


    summary = pd.DataFrame(
        summary_rows
    )


    # =====================================================
    # ASSOCIATION:
    #
    # compare
    #
    # 1. EO level
    # 2. EO temporal change
    #
    # using exactly the SAME 2019-2023 sample.
    # =====================================================

    association_rows = []


    for sensor in LEVEL_FEATURES:

        variables = {

            "level":
                LEVEL_FEATURES[
                    sensor
                ],

            "change":
                CHANGE_FEATURES[
                    sensor
                ],
        }


        for feature_type, column in variables.items():

            # ---------------------------------------------
            # POOLED ASSOCIATION
            # ---------------------------------------------

            pooled_pearson = safe_corr(
                analysis[column],
                analysis[TARGET],
                method="pearson"
            )

            pooled_spearman = safe_corr(
                analysis[column],
                analysis[TARGET],
                method="spearman"
            )


            # ---------------------------------------------
            # WITHIN-MUNICIPALITY ASSOCIATION
            #
            # Removes permanent cross-sectional differences.
            # ---------------------------------------------

            x_within = (
                municipality_demean(
                    analysis,
                    column
                )
            )

            y_within = (
                municipality_demean(
                    analysis,
                    TARGET
                )
            )

            within_municipality_pearson = (
                safe_corr(
                    x_within,
                    y_within,
                    method="pearson"
                )
            )


            # ---------------------------------------------
            # TWO-WAY FIXED-EFFECT ASSOCIATION
            #
            # Removes:
            # municipality fixed effects
            # +
            # common year effects.
            # ---------------------------------------------

            x_tw = (
                two_way_demean(
                    analysis,
                    column
                )
            )

            y_tw = (
                two_way_demean(
                    analysis,
                    TARGET
                )
            )

            two_way_pearson = (
                safe_corr(
                    x_tw,
                    y_tw,
                    method="pearson"
                )
            )


            association_rows.append({

                "sensor":
                    sensor,

                "feature_type":
                    feature_type,

                "feature":
                    column,

                "n":
                    len(analysis),

                "pooled_pearson":
                    pooled_pearson,

                "pooled_spearman":
                    pooled_spearman,

                "within_municipality_pearson":
                    within_municipality_pearson,

                "two_way_fe_pearson":
                    two_way_pearson,
            })


    association = (
        pd.DataFrame(
            association_rows
        )
    )


    # =====================================================
    # ASSOCIATION BY YEAR
    #
    # Important for checking whether the sign is stable.
    # =====================================================

    by_year_rows = []

    for sensor in LEVEL_FEATURES:

        variables = {

            "level":
                LEVEL_FEATURES[
                    sensor
                ],

            "change":
                CHANGE_FEATURES[
                    sensor
                ],
        }


        for feature_type, column in variables.items():

            for year in expected_years:

                d = (
                    analysis[
                        analysis["anno"]
                        ==
                        year
                    ]
                )

                by_year_rows.append({

                    "sensor":
                        sensor,

                    "feature_type":
                        feature_type,

                    "feature":
                        column,

                    "year":
                        year,

                    "n":
                        len(d),

                    "pearson":
                        safe_corr(
                            d[column],
                            d[TARGET],
                            method="pearson"
                        ),

                    "spearman":
                        safe_corr(
                            d[column],
                            d[TARGET],
                            method="spearman"
                        ),
                })


    by_year = pd.DataFrame(
        by_year_rows
    )


    # =====================================================
    # SIGN STABILITY FOR CHANGE FEATURES
    # =====================================================

    stability_rows = []

    change_by_year = (
        by_year[
            by_year[
                "feature_type"
            ]
            ==
            "change"
        ]
    )

    for sensor in LEVEL_FEATURES:

        d = (
            change_by_year[
                change_by_year[
                    "sensor"
                ]
                ==
                sensor
            ]
        )

        positive_years = (
            d["pearson"]
            >
            0
        ).sum()

        negative_years = (
            d["pearson"]
            <
            0
        ).sum()

        stability_rows.append({

            "sensor":
                sensor,

            "positive_years":
                positive_years,

            "negative_years":
                negative_years,

            "n_years":
                len(d),
        })


    stability = pd.DataFrame(
        stability_rows
    )


    # =====================================================
    # SAVE TABLES
    # =====================================================

    summary.to_csv(
        TABLE_DIR
        / "eo_temporal_changes_summary.csv",
        index=False,
        encoding="utf-8-sig"
    )

    association.to_csv(
        TABLE_DIR
        / "eo_level_vs_change_associations.csv",
        index=False,
        encoding="utf-8-sig"
    )

    by_year.to_csv(
        TABLE_DIR
        / "eo_level_vs_change_associations_by_year.csv",
        index=False,
        encoding="utf-8-sig"
    )

    stability.to_csv(
        TABLE_DIR
        / "eo_change_sign_stability.csv",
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
        "LEVEL VS CHANGE ASSOCIATIONS"
    )
    print(
        "======================================"
    )

    display_columns = [

        "sensor",
        "feature_type",
        "pooled_pearson",
        "within_municipality_pearson",
        "two_way_fe_pearson",
    ]

    print(
        association[
            display_columns
        ]
        .round(4)
        .to_string(
            index=False
        )
    )


    print()
    print(
        "======================================"
    )
    print(
        "CHANGE SIGN STABILITY"
    )
    print(
        "======================================"
    )

    print(
        stability.to_string(
            index=False
        )
    )


    print()
    print(
        "Important:"
    )

    print(
        "- These associations are descriptive."
    )

    print(
        "- They do NOT automatically determine "
        "the polarity of the final index."
    )

    print(
        "- 2024 was not used in this analysis."
    )

    print()
    print(
        "Dataset saved:"
    )

    print(
        OUTPUT_DATASET
    )

    print()
    print(
        "Tables saved:"
    )

    print(
        TABLE_DIR
    )


if __name__ == "__main__":
    main()