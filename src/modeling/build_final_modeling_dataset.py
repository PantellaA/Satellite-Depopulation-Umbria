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

PROCESSED_DIR = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
)

OUTPUT_DIR = (
    PROJECT_DIR
    / "outputs"
    / "tables"
)

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True
)


DEMOGRAPHY_FILE = (
    PROCESSED_DIR
    / "modeling_base_2017_2024.csv"
)

S2_FILE = (
    PROCESSED_DIR
    / "sentinel2_features_2017_2024.csv"
)

S1_FILE = (
    PROCESSED_DIR
    / "sentinel1_features_2017_2024.csv"
)

VIIRS_FILE = (
    PROCESSED_DIR
    / "viirs_features_2017_2024.csv"
)

FINAL_FILE = (
    PROCESSED_DIR
    / "final_modeling_dataset_2017_2024.csv"
)

SUMMARY_FILE = (
    OUTPUT_DIR
    / "final_modeling_dataset_summary.csv"
)


# =========================================================
# CONSTANTS
# =========================================================

KEYS = [
    "codice_comune",
    "anno"
]

EXPECTED_ROWS = 92 * 8


# =========================================================
# LOAD DATA
# =========================================================

def load_csv(path):
    df = pd.read_csv(
        path,
        dtype={
            "codice_comune": str
        }
    )

    df["codice_comune"] = (
        df["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )

    return df


# =========================================================
# VALIDATE INPUT DATASET
# =========================================================

def validate_dataset(
    df,
    name
):

    print()
    print(
        f"Checking {name}..."
    )

    print(
        "Rows:",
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

    duplicates = (
        df
        .duplicated(
            subset=KEYS
        )
        .sum()
    )

    print(
        "Duplicate keys:",
        duplicates
    )

    if duplicates != 0:
        raise ValueError(
            f"{name} contains duplicate "
            f"municipality-year rows."
        )

    if len(df) != EXPECTED_ROWS:
        raise ValueError(
            f"{name}: expected "
            f"{EXPECTED_ROWS} rows, "
            f"found {len(df)}."
        )


# =========================================================
# CHECK IDENTICAL KEY COVERAGE
# =========================================================

def check_key_coverage(
    base,
    other,
    name
):

    base_keys = set(
        map(
            tuple,
            base[KEYS].to_numpy()
        )
    )

    other_keys = set(
        map(
            tuple,
            other[KEYS].to_numpy()
        )
    )

    missing = (
        base_keys
        -
        other_keys
    )

    extra = (
        other_keys
        -
        base_keys
    )

    print()
    print(
        f"{name} key comparison:"
    )

    print(
        "Missing relative to base:",
        len(missing)
    )

    print(
        "Extra relative to base:",
        len(extra)
    )

    if missing or extra:
        raise ValueError(
            f"{name} does not have exactly "
            f"the same municipality-year keys "
            f"as the demographic base."
        )


# =========================================================
# MAIN
# =========================================================

def main():

    print(
        "======================================"
    )
    print(
        "FINAL MODELING DATASET BUILD"
    )
    print(
        "======================================"
    )


    # =====================================================
    # LOAD
    # =====================================================

    demographic = load_csv(
        DEMOGRAPHY_FILE
    )

    s2 = load_csv(
        S2_FILE
    )

    s1 = load_csv(
        S1_FILE
    )

    viirs = load_csv(
        VIIRS_FILE
    )


    # =====================================================
    # INPUT VALIDATION
    # =====================================================

    validate_dataset(
        demographic,
        "Demographic modeling base"
    )

    validate_dataset(
        s2,
        "Sentinel-2"
    )

    validate_dataset(
        s1,
        "Sentinel-1"
    )

    validate_dataset(
        viirs,
        "VIIRS"
    )


    # =====================================================
    # KEY COVERAGE
    # =====================================================

    check_key_coverage(
        demographic,
        s2,
        "Sentinel-2"
    )

    check_key_coverage(
        demographic,
        s1,
        "Sentinel-1"
    )

    check_key_coverage(
        demographic,
        viirs,
        "VIIRS"
    )


    # =====================================================
    # FEATURE SELECTION
    #
    # Municipality names from satellite files are dropped.
    # The demographic file remains the authoritative source
    # for municipality names.
    # =====================================================

    s2_columns = [

        *KEYS,

        "s2_n_images_annual",
        "s2_n_images_summer",

        "s2_ndvi_annual_mean",
        "s2_ndvi_annual_median",

        "s2_ndvi_summer_mean",
        "s2_ndvi_summer_median"
    ]


    s1_columns = [

        *KEYS,

        "s1_n_images_annual",

        "s1_vv_annual_mean",
        "s1_vv_annual_median",

        "s1_vh_annual_mean",
        "s1_vh_annual_median",

        "s1_vv_minus_vh_annual_mean",
        "s1_vv_minus_vh_annual_median"
    ]


    viirs_columns = [

        *KEYS,

        "viirs_n_monthly_images",

        "viirs_rad_annual_weighted_mean",
        "viirs_rad_annual_weighted_median",

        "viirs_cf_cvg_annual_mean",
        "viirs_cf_cvg_annual_median"
    ]


    # =====================================================
    # MERGE
    # =====================================================

    final = demographic.copy()


    final = final.merge(
        s2[s2_columns],
        on=KEYS,
        how="left",
        validate="one_to_one"
    )


    final = final.merge(
        s1[s1_columns],
        on=KEYS,
        how="left",
        validate="one_to_one"
    )


    final = final.merge(
        viirs[viirs_columns],
        on=KEYS,
        how="left",
        validate="one_to_one"
    )


    # =====================================================
    # SORT
    # =====================================================

    final = (
        final
        .sort_values(
            [
                "anno",
                "codice_comune"
            ]
        )
        .reset_index(drop=True)
    )


    # =====================================================
    # FINAL STRUCTURAL CHECK
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "FINAL DATASET CHECK"
    )
    print(
        "======================================"
    )

    print(
        "Rows:",
        len(final)
    )

    print(
        "Columns:",
        len(final.columns)
    )

    print(
        "Municipalities:",
        final[
            "codice_comune"
        ].nunique()
    )

    print(
        "Years:",
        final["anno"].min(),
        "-",
        final["anno"].max()
    )


    duplicates = (
        final
        .duplicated(
            subset=KEYS
        )
        .sum()
    )

    print(
        "Duplicate municipality-year rows:",
        duplicates
    )


    if len(final) != EXPECTED_ROWS:
        raise ValueError(
            "Unexpected final number of rows."
        )

    if duplicates != 0:
        raise ValueError(
            "Duplicate keys detected "
            "after merge."
        )


    # =====================================================
    # SATELLITE FEATURE CHECK
    # =====================================================

    satellite_features = [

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


    print()
    print(
        "======================================"
    )
    print(
        "SATELLITE FEATURE MISSING VALUES"
    )
    print(
        "======================================"
    )

    missing = (
        final[
            satellite_features
        ]
        .isna()
        .sum()
    )

    print(
        missing
    )


    if missing.sum() != 0:
        raise ValueError(
            "Missing satellite features "
            "detected after merge."
        )


    # =====================================================
    # SAMPLE TYPES
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "SAMPLE TYPES"
    )
    print(
        "======================================"
    )

    print(
        final[
            "sample_type"
        ]
        .value_counts(
            dropna=False
        )
    )


    # =====================================================
    # TARGET CHECK
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "TARGET CHECK"
    )
    print(
        "======================================"
    )

    print(
        final[
            "target_log_growth_2y"
        ]
        .describe()
    )


    # =====================================================
    # YEAR COUNTS
    # =====================================================

    year_counts = (
        final
        .groupby("anno")
        .size()
        .reset_index(
            name="n_observations"
        )
    )

    print()
    print(
        "Observations per year:"
    )

    print(
        year_counts
        .to_string(
            index=False
        )
    )


    # =====================================================
    # SUMMARY FILE
    # =====================================================

    summary_rows = [

        {
            "check":
                "rows",

            "value":
                len(final)
        },

        {
            "check":
                "columns",

            "value":
                len(final.columns)
        },

        {
            "check":
                "municipalities",

            "value":
                final[
                    "codice_comune"
                ].nunique()
        },

        {
            "check":
                "start_year",

            "value":
                final[
                    "anno"
                ].min()
        },

        {
            "check":
                "end_year",

            "value":
                final[
                    "anno"
                ].max()
        },

        {
            "check":
                "duplicate_keys",

            "value":
                duplicates
        },

        {
            "check":
                "missing_satellite_features",

            "value":
                int(
                    missing.sum()
                )
        },

        {
            "check":
                "core_observations",

            "value":
                int(
                    (
                        final[
                            "sample_type"
                        ]
                        == "core"
                    ).sum()
                )
        },

        {
            "check":
                "provisional_observations",

            "value":
                int(
                    (
                        final[
                            "sample_type"
                        ]
                        == "provisional_2026_target"
                    ).sum()
                )
        }
    ]


    summary = pd.DataFrame(
        summary_rows
    )


    # =====================================================
    # SAVE
    # =====================================================

    final.to_csv(
        FINAL_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    summary.to_csv(
        SUMMARY_FILE,
        index=False,
        encoding="utf-8-sig"
    )


    print()
    print(
        "======================================"
    )
    print(
        "FINAL MODELING DATASET COMPLETED"
    )
    print(
        "======================================"
    )

    print()
    print(
        "Files saved:"
    )

    print(
        FINAL_FILE
    )

    print(
        SUMMARY_FILE
    )


if __name__ == "__main__":
    main()