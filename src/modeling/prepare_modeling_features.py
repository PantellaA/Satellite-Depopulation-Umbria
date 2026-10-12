from pathlib import Path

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
    / "final_modeling_dataset_2017_2024.csv"
)

OUTPUT_FILE = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
    / "modeling_dataset_lagged_eo.csv"
)


# =========================================================
# EO FEATURES
# =========================================================

EO_FEATURES = [

    # Sentinel-2
    "s2_ndvi_annual_mean",
    "s2_ndvi_annual_median",
    "s2_ndvi_summer_mean",
    "s2_ndvi_summer_median",

    # Sentinel-1
    "s1_vv_annual_mean",
    "s1_vv_annual_median",
    "s1_vh_annual_mean",
    "s1_vh_annual_median",
    "s1_vv_minus_vh_annual_mean",
    "s1_vv_minus_vh_annual_median",

    # VIIRS
    "viirs_rad_annual_weighted_mean",
    "viirs_rad_annual_weighted_median"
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

    df = (
        df
        .sort_values(
            [
                "codice_comune",
                "anno"
            ]
        )
        .reset_index(drop=True)
    )


    # =====================================================
    # CREATE t-1 EO FEATURES
    # =====================================================

    for feature in EO_FEATURES:

        df[
            f"{feature}_lag1"
        ] = (
            df
            .groupby(
                "codice_comune"
            )[feature]
            .shift(1)
        )


    # Explicit year associated with EO predictors
    df["eo_feature_year"] = (
        df["anno"] - 1
    )


    # =====================================================
    # CHECK 2017
    # =====================================================

    lagged_columns = [
        f"{feature}_lag1"
        for feature in EO_FEATURES
    ]

    print(
        "======================================"
    )
    print(
        "LAGGED EO FEATURE CHECK"
    )
    print(
        "======================================"
    )

    print()
    print(
        "Missing lagged EO values by year:"
    )

    print(
        df
        .groupby("anno")[
            lagged_columns
        ]
        .apply(
            lambda x:
            x.isna().sum().max()
        )
    )


    # =====================================================
    # MODELING SAMPLE
    #
    # 2017 has no previous-year EO features.
    # Main inferential sample therefore begins in 2018.
    # =====================================================

    modeling = df[
        df[
            lagged_columns
        ]
        .notna()
        .all(axis=1)
    ].copy()


    print()
    print(
        "======================================"
    )
    print(
        "MODELING SAMPLE"
    )
    print(
        "======================================"
    )

    print(
        "Rows:",
        len(modeling)
    )

    print(
        "Municipalities:",
        modeling[
            "codice_comune"
        ].nunique()
    )

    print(
        "Years:",
        modeling["anno"].min(),
        "-",
        modeling["anno"].max()
    )

    print()
    print(
        "Sample types:"
    )

    print(
        modeling[
            "sample_type"
        ]
        .value_counts()
    )


    # =====================================================
    # CORE SAMPLE
    # =====================================================

    core = modeling[
        modeling[
            "sample_type"
        ]
        == "core"
    ]


    print()
    print(
        "Core observations:",
        len(core)
    )

    print(
        "Core years:",
        core["anno"].min(),
        "-",
        core["anno"].max()
    )

    print(
        "Core municipalities:",
        core[
            "codice_comune"
        ].nunique()
    )


    expected_core = (
        92 * 6
    )

    if len(core) != expected_core:

        raise ValueError(
            f"Expected {expected_core} "
            f"core observations, "
            f"found {len(core)}."
        )


    # =====================================================
    # SAVE
    # =====================================================

    modeling.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    print()
    print(
        "======================================"
    )
    print(
        "LAGGED EO DATASET COMPLETED"
    )
    print(
        "======================================"
    )

    print(
        OUTPUT_FILE
    )


if __name__ == "__main__":
    main()