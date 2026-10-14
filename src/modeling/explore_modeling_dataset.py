from pathlib import Path

import matplotlib.pyplot as plt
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

TABLE_DIR = (
    PROJECT_DIR
    / "outputs"
    / "tables"
)

FIGURE_DIR = (
    PROJECT_DIR
    / "outputs"
    / "figures"
)

TABLE_DIR.mkdir(
    parents=True,
    exist_ok=True
)

FIGURE_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# =========================================================
# VARIABLES
# =========================================================

TARGET = "target_log_growth_2y"

DEMOGRAPHIC_FEATURES = [
    "log_pop",
    "growth_log_past_1y",
    "growth_log_past_2y"
]

SATELLITE_FEATURES = [

    # Sentinel-2
    "s2_ndvi_annual_mean_lag1",
    "s2_ndvi_annual_median_lag1",
    "s2_ndvi_summer_mean_lag1",
    "s2_ndvi_summer_median_lag1",

    # Sentinel-1
    "s1_vv_annual_mean_lag1",
    "s1_vv_annual_median_lag1",
    "s1_vh_annual_mean_lag1",
    "s1_vh_annual_median_lag1",
    "s1_vv_minus_vh_annual_mean_lag1",
    "s1_vv_minus_vh_annual_median_lag1",

    # VIIRS
    "viirs_rad_annual_weighted_mean_lag1",
    "viirs_rad_annual_weighted_median_lag1"
]


# =========================================================
# MAIN
# =========================================================

def main():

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


    # =====================================================
    # CORE SAMPLE ONLY
    # =====================================================

    core = df[
        df["sample_type"] == "core"
    ].copy()

    print(
        "======================================"
    )
    print(
        "EXPLORATORY DATA ANALYSIS"
    )
    print(
        "======================================"
    )

    print(
        "Core observations:",
        len(core)
    )

    print(
        "Municipalities:",
        core[
            "codice_comune"
        ].nunique()
    )

    print(
        "Prediction years:",
        core["anno"].min(),
        "-",
        core["anno"].max()
    )

    if len(core) != 552:
        raise ValueError(
            f"Expected 552 core observations, "
            f"found {len(core)}."
        )


    # =====================================================
    # TARGET BY YEAR
    # =====================================================

    target_by_year = (
        core
        .groupby("anno")[TARGET]
        .agg(
            [
                "count",
                "mean",
                "median",
                "std",
                "min",
                "max"
            ]
        )
        .reset_index()
    )

    print()
    print(
        "======================================"
    )
    print(
        "TARGET BY YEAR"
    )
    print(
        "======================================"
    )

    print(
        target_by_year
        .round(5)
        .to_string(index=False)
    )


    # =====================================================
    # PREDICTOR SUMMARY
    # =====================================================

    all_predictors = (
        DEMOGRAPHIC_FEATURES
        +
        SATELLITE_FEATURES
    )

    predictor_summary = (
        core[
            all_predictors
        ]
        .describe()
        .T
    )

    print()
    print(
        "======================================"
    )
    print(
        "PREDICTOR SUMMARY"
    )
    print(
        "======================================"
    )

    print(
        predictor_summary
        .round(4)
        .to_string()
    )


    # =====================================================
    # CORRELATION WITH TARGET
    # =====================================================

    target_correlations = (
        core[
            all_predictors
            +
            [TARGET]
        ]
        .corr()[TARGET]
        .drop(TARGET)
        .sort_values(
            key=lambda x: x.abs(),
            ascending=False
        )
        .reset_index()
    )

    target_correlations.columns = [
        "feature",
        "correlation_with_target"
    ]

    print()
    print(
        "======================================"
    )
    print(
        "CORRELATION WITH TARGET"
    )
    print(
        "======================================"
    )

    print(
        target_correlations
        .round(4)
        .to_string(index=False)
    )


    # =====================================================
    # SATELLITE CORRELATION MATRIX
    # =====================================================

    satellite_corr = (
        core[
            SATELLITE_FEATURES
        ]
        .corr()
    )


    # =====================================================
    # HIGH-CORRELATION PAIRS
    # =====================================================

    pairs = []

    for i, feature_a in enumerate(
        SATELLITE_FEATURES
    ):

        for feature_b in (
            SATELLITE_FEATURES[
                i + 1:
            ]
        ):

            correlation = (
                satellite_corr
                .loc[
                    feature_a,
                    feature_b
                ]
            )

            if abs(correlation) >= 0.80:

                pairs.append({

                    "feature_1":
                        feature_a,

                    "feature_2":
                        feature_b,

                    "correlation":
                        correlation,

                    "absolute_correlation":
                        abs(correlation)
                })


    high_corr_pairs = pd.DataFrame(
        pairs
    )

    if not high_corr_pairs.empty:

        high_corr_pairs = (
            high_corr_pairs
            .sort_values(
                "absolute_correlation",
                ascending=False
            )
            .reset_index(drop=True)
        )


    print()
    print(
        "======================================"
    )
    print(
        "HIGHLY CORRELATED SATELLITE FEATURES"
    )
    print(
        "|correlation| >= 0.80"
    )
    print(
        "======================================"
    )

    if high_corr_pairs.empty:

        print(
            "No satellite pairs above threshold."
        )

    else:

        print(
            high_corr_pairs
            .round(4)
            .to_string(index=False)
        )


    # =====================================================
    # FIGURE 1
    # TARGET DISTRIBUTION
    # =====================================================

    plt.figure(
        figsize=(8, 5)
    )

    plt.hist(
        core[TARGET],
        bins=30
    )

    plt.axvline(
        0,
        linestyle="--"
    )

    plt.xlabel(
        "Two-year log population growth"
    )

    plt.ylabel(
        "Number of municipality-year observations"
    )

    plt.title(
        "Distribution of the two-year population-growth target"
    )

    plt.tight_layout()

    plt.savefig(
        FIGURE_DIR
        / "eda_target_distribution.png",
        dpi=300
    )

    plt.close()


    # =====================================================
    # FIGURE 2
    # TARGET BY YEAR
    # =====================================================

    years = sorted(
        core["anno"].unique()
    )

    year_values = [
        core.loc[
            core["anno"] == year,
            TARGET
        ].values
        for year in years
    ]

    plt.figure(
        figsize=(9, 5)
    )

    plt.boxplot(
        year_values,
        tick_labels=years
    )

    plt.axhline(
        0,
        linestyle="--"
    )

    plt.xlabel(
        "Prediction origin year"
    )

    plt.ylabel(
        "Two-year log population growth"
    )

    plt.title(
        "Target distribution by prediction year"
    )

    plt.tight_layout()

    plt.savefig(
        FIGURE_DIR
        / "eda_target_by_year.png",
        dpi=300
    )

    plt.close()


    # =====================================================
    # FIGURE 3
    # SATELLITE CORRELATION MATRIX
    # =====================================================

    short_labels = [

        "S2 annual mean",
        "S2 annual median",
        "S2 summer mean",
        "S2 summer median",

        "S1 VV mean",
        "S1 VV median",
        "S1 VH mean",
        "S1 VH median",
        "S1 VV-VH mean",
        "S1 VV-VH median",

        "VIIRS mean",
        "VIIRS median"
    ]

    plt.figure(
        figsize=(11, 9)
    )

    image = plt.imshow(
        satellite_corr,
        vmin=-1,
        vmax=1
    )

    plt.colorbar(
        image,
        label="Correlation"
    )

    plt.xticks(
        range(
            len(short_labels)
        ),
        short_labels,
        rotation=90
    )

    plt.yticks(
        range(
            len(short_labels)
        ),
        short_labels
    )

    plt.title(
        "Correlation among lagged satellite predictors"
    )

    plt.tight_layout()

    plt.savefig(
        FIGURE_DIR
        / "eda_satellite_correlation_matrix.png",
        dpi=300
    )

    plt.close()


    # =====================================================
    # SAVE TABLES
    # =====================================================

    target_by_year.to_csv(
        TABLE_DIR
        / "eda_target_by_year.csv",
        index=False,
        encoding="utf-8-sig"
    )

    predictor_summary.to_csv(
        TABLE_DIR
        / "eda_predictor_summary.csv",
        encoding="utf-8-sig"
    )

    target_correlations.to_csv(
        TABLE_DIR
        / "eda_target_correlations.csv",
        index=False,
        encoding="utf-8-sig"
    )

    satellite_corr.to_csv(
        TABLE_DIR
        / "eda_satellite_correlation_matrix.csv",
        encoding="utf-8-sig"
    )

    high_corr_pairs.to_csv(
        TABLE_DIR
        / "eda_high_correlation_pairs.csv",
        index=False,
        encoding="utf-8-sig"
    )


    print()
    print(
        "======================================"
    )
    print(
        "EDA COMPLETED"
    )
    print(
        "======================================"
    )

    print(
        "Tables saved in:",
        TABLE_DIR
    )

    print(
        "Figures saved in:",
        FIGURE_DIR
    )


if __name__ == "__main__":
    main()