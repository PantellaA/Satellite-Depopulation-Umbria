from pathlib import Path
import pandas as pd


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()

INPUT_FILE = (
    ROOT / "DATASET" / "processed"
    / "final_modeling_dataset_2017_2024.csv"
)

OUTPUT_FILE = (
    ROOT / "DATASET" / "processed"
    / "modeling_dataset_lagged_eo.csv"
)


EO_FEATURES = [
    "s2_ndvi_annual_mean",
    "s2_ndvi_annual_median",
    "s2_ndvi_summer_mean",
    "s2_ndvi_summer_median",
    "s1_vv_annual_mean",
    "s1_vv_annual_median",
    "s1_vh_annual_mean",
    "s1_vh_annual_median",
    "s1_vv_minus_vh_annual_mean",
    "s1_vv_minus_vh_annual_median",
    "viirs_rad_annual_weighted_mean",
    "viirs_rad_annual_weighted_median",
]


def main():
    df = pd.read_csv(
        INPUT_FILE,
        dtype={"codice_comune": str},
    )

    df["codice_comune"] = (
        df["codice_comune"].astype(str).str.zfill(6)
    )

    df = (
        df
        .sort_values(["codice_comune", "anno"])
        .reset_index(drop=True)
    )

    for feature in EO_FEATURES:
        df[f"{feature}_lag1"] = (
            df.groupby("codice_comune")[feature].shift(1)
        )

    df["eo_feature_year"] = df["anno"] - 1

    lagged_columns = [
        f"{feature}_lag1"
        for feature in EO_FEATURES
    ]

    print("=" * 38)
    print("LAGGED EO FEATURE CHECK")
    print("=" * 38)

    print("\nMissing lagged EO values by year:")
    print(
        df.groupby("anno")[lagged_columns]
        .apply(lambda x: x.isna().sum().max())
    )

    modeling = df[
        df[lagged_columns].notna().all(axis=1)
    ].copy()

    print("\n" + "=" * 38)
    print("MODELING SAMPLE")
    print("=" * 38)

    print("Rows:", len(modeling))
    print(
        "Municipalities:",
        modeling["codice_comune"].nunique(),
    )
    print(
        "Years:",
        modeling["anno"].min(),
        "-",
        modeling["anno"].max(),
    )

    print("\nSample types:")
    print(modeling["sample_type"].value_counts())

    core = modeling[
        modeling["sample_type"] == "core"
    ]

    print("\nCore observations:", len(core))
    print(
        "Core years:",
        core["anno"].min(),
        "-",
        core["anno"].max(),
    )
    print(
        "Core municipalities:",
        core["codice_comune"].nunique(),
    )

    expected_core = 92 * 6

    if len(core) != expected_core:
        raise ValueError(
            f"Expected {expected_core} core observations, "
            f"found {len(core)}."
        )

    modeling.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    print("\n" + "=" * 38)
    print("LAGGED EO DATASET COMPLETED")
    print("=" * 38)
    print(OUTPUT_FILE)


if __name__ == "__main__":
    main()