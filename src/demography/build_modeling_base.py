from pathlib import Path
import numpy as np
import pandas as pd


# =========================================================
# PATHS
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

INPUT_FILE = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
    / "umbria_population_2014_2026.csv"
)

OUTPUT_DIR = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
)

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True
)

OUTPUT_FILE = (
    OUTPUT_DIR
    / "modeling_base_2017_2024.csv"
)


# =========================================================
# MAIN
# =========================================================

def main():

    print("Reading demographic panel...")

    df = pd.read_csv(
        INPUT_FILE,
        dtype={
            "codice_comune": str
        }
    )

    print("\nColumns:")
    print(df.columns.tolist())

    # -----------------------------------------------------
    # Basic formatting
    # -----------------------------------------------------

    df["codice_comune"] = (
        df["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )

    df["anno"] = df["anno"].astype(int)

    df["popolazione"] = pd.to_numeric(
        df["popolazione"],
        errors="coerce"
    )

    df = df.sort_values(
        [
            "codice_comune",
            "anno"
        ]
    ).reset_index(drop=True)


    # =====================================================
    # BASIC CHECKS
    # =====================================================

    print()
    print("======================================")
    print("INPUT PANEL CHECK")
    print("======================================")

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
            subset=[
                "codice_comune",
                "anno"
            ]
        )
        .sum()
    )

    print(
        "Duplicate municipality-year rows:",
        duplicates
    )

    if duplicates != 0:
        raise ValueError(
            "Duplicate municipality-year observations found."
        )

    if df["popolazione"].isna().any():
        raise ValueError(
            "Missing population values found."
        )


    # =====================================================
    # LOG POPULATION
    # =====================================================

    if (df["popolazione"] <= 0).any():
        raise ValueError(
            "Population must be strictly positive "
            "to compute logarithms."
        )

    df["log_pop"] = np.log(
        df["popolazione"]
    )


    # =====================================================
    # PAST DEMOGRAPHIC FEATURES
    # =====================================================

    group = df.groupby(
        "codice_comune",
        group_keys=False
    )

    # Population one year before
    df["pop_lag1"] = (
        group["popolazione"]
        .shift(1)
    )

    # Population two years before
    df["pop_lag2"] = (
        group["popolazione"]
        .shift(2)
    )


    # -----------------------------------------------------
    # Past 1-year log growth
    #
    # log(P_t) - log(P_t-1)
    # -----------------------------------------------------

    df["growth_log_past_1y"] = (
        df["log_pop"]
        -
        group["log_pop"].shift(1)
    )


    # -----------------------------------------------------
    # Past 2-year cumulative log growth
    #
    # log(P_t) - log(P_t-2)
    # -----------------------------------------------------

    df["growth_log_past_2y"] = (
        df["log_pop"]
        -
        group["log_pop"].shift(2)
    )


    # =====================================================
    # FUTURE TARGET
    # =====================================================

    # Population two years in the future
    df["pop_t_plus_2"] = (
        group["popolazione"]
        .shift(-2)
    )


    # -----------------------------------------------------
    # PRIMARY TARGET
    #
    # y_i,t = log(P_i,t+2) - log(P_i,t)
    # -----------------------------------------------------

    df["target_log_growth_2y"] = (
        np.log(
            df["pop_t_plus_2"]
        )
        -
        df["log_pop"]
    )


    # -----------------------------------------------------
    # Same target as percentage change
    # for easier interpretation
    # -----------------------------------------------------

    df["target_pct_change_2y"] = (
        (
            df["pop_t_plus_2"]
            /
            df["popolazione"]
        )
        - 1
    ) * 100


    # -----------------------------------------------------
    # Annualized log-growth target
    # -----------------------------------------------------

    df["target_log_growth_annualized"] = (
        df["target_log_growth_2y"]
        / 2
    )


    # =====================================================
    # TARGET YEAR
    # =====================================================

    df["target_year"] = (
        df["anno"] + 2
    )


    # =====================================================
    # FINAL SATELLITE WINDOW
    # =====================================================

    model = df[
        df["anno"].between(
            2017,
            2024
        )
    ].copy()


    # =====================================================
    # CORE / PROVISIONAL FLAG
    # =====================================================

    model["sample_type"] = np.where(
        model["anno"] <= 2023,
        "core",
        "provisional_2026_target"
    )


    # =====================================================
    # TARGET ESTIMATE FLAG
    # =====================================================

    model["target_is_estimated"] = (
        model["target_year"] == 2026
    )


    # =====================================================
    # FINAL COLUMN ORDER
    # =====================================================

    preferred_columns = [
        "codice_comune",
        "comune",
        "provincia",
        "anno",

        "popolazione",
        "log_pop",

        "pop_lag1",
        "pop_lag2",

        "growth_log_past_1y",
        "growth_log_past_2y",

        "target_year",
        "pop_t_plus_2",

        "target_log_growth_2y",
        "target_pct_change_2y",
        "target_log_growth_annualized",

        "sample_type",
        "target_is_estimated"
    ]


    # Keep only columns that actually exist,
    # so the script remains robust if the
    # demographic file has slightly different metadata.
    existing = [
        col
        for col in preferred_columns
        if col in model.columns
    ]

    model = model[
        existing
    ].copy()


    # =====================================================
    # FINAL CHECKS
    # =====================================================

    print()
    print("======================================")
    print("FINAL MODELING BASE CHECK")
    print("======================================")

    print(
        "Rows:",
        len(model)
    )

    print(
        "Expected rows:",
        92 * 8
    )

    print(
        "Municipalities:",
        model["codice_comune"].nunique()
    )

    print(
        "Years:",
        model["anno"].min(),
        "-",
        model["anno"].max()
    )


    rows_per_year = (
        model
        .groupby("anno")
        .size()
    )

    print()
    print("Rows per year:")
    print(rows_per_year)


    print()
    print("Sample type:")
    print(
        model["sample_type"]
        .value_counts()
    )


    # =====================================================
    # MISSING VALUES
    # =====================================================

    required_columns = [
        "log_pop",
        "growth_log_past_1y",
        "growth_log_past_2y",
        "target_log_growth_2y",
        "target_pct_change_2y"
    ]

    print()
    print("Missing values in required variables:")

    print(
        model[
            required_columns
        ]
        .isna()
        .sum()
    )


    if (
        model[required_columns]
        .isna()
        .any()
        .any()
    ):
        raise ValueError(
            "Missing values found in modeling variables."
        )


    # =====================================================
    # TARGET SUMMARY
    # =====================================================

    print()
    print("======================================")
    print("TARGET SUMMARY")
    print("======================================")

    print(
        model[
            "target_pct_change_2y"
        ]
        .describe()
        .round(3)
    )


    # =====================================================
    # CORE SAMPLE
    # =====================================================

    core = model[
        model["sample_type"] == "core"
    ]

    print()
    print("======================================")
    print("CORE SAMPLE")
    print("======================================")

    print(
        "Rows:",
        len(core)
    )

    print(
        "Expected:",
        92 * 7
    )

    print(
        "Years:",
        core["anno"].min(),
        "-",
        core["anno"].max()
    )


    # =====================================================
    # SAVE
    # =====================================================

    model.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    print()
    print("Saved:")
    print(OUTPUT_FILE)


if __name__ == "__main__":
    main()