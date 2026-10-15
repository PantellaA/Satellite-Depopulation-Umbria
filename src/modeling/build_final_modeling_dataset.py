from pathlib import Path
import pandas as pd


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()
PROCESSED = ROOT / "DATASET" / "processed"
OUTPUT_DIR = ROOT / "outputs" / "tables"

DEMOGRAPHY_FILE = PROCESSED / "modeling_base_2017_2024.csv"
S2_FILE = PROCESSED / "sentinel2_features_2017_2024.csv"
S1_FILE = PROCESSED / "sentinel1_features_2017_2024.csv"
VIIRS_FILE = PROCESSED / "viirs_features_2017_2024.csv"

FINAL_FILE = PROCESSED / "final_modeling_dataset_2017_2024.csv"
SUMMARY_FILE = OUTPUT_DIR / "final_modeling_dataset_summary.csv"

KEYS = ["codice_comune", "anno"]
EXPECTED_ROWS = 92 * 8


def load_csv(path):
    df = pd.read_csv(path, dtype={"codice_comune": str})
    df["codice_comune"] = df["codice_comune"].astype(str).str.zfill(6)
    return df


def validate_dataset(df, name):
    print(f"\nChecking {name}...")
    print("Rows:", len(df))
    print("Municipalities:", df["codice_comune"].nunique())
    print("Years:", df["anno"].min(), "-", df["anno"].max())

    duplicates = df.duplicated(KEYS).sum()
    print("Duplicate keys:", duplicates)

    if duplicates != 0:
        raise ValueError(
            f"{name} contains duplicate municipality-year rows."
        )

    if len(df) != EXPECTED_ROWS:
        raise ValueError(
            f"{name}: expected {EXPECTED_ROWS} rows, found {len(df)}."
        )


def check_key_coverage(base, other, name):
    base_keys = set(map(tuple, base[KEYS].to_numpy()))
    other_keys = set(map(tuple, other[KEYS].to_numpy()))

    missing = base_keys - other_keys
    extra = other_keys - base_keys

    print(f"\n{name} key comparison:")
    print("Missing relative to base:", len(missing))
    print("Extra relative to base:", len(extra))

    if missing or extra:
        raise ValueError(
            f"{name} does not have exactly the same "
            f"municipality-year keys as the demographic base."
        )


def main():
    print("=" * 38)
    print("FINAL MODELING DATASET BUILD")
    print("=" * 38)

    demographic = load_csv(DEMOGRAPHY_FILE)
    s2 = load_csv(S2_FILE)
    s1 = load_csv(S1_FILE)
    viirs = load_csv(VIIRS_FILE)

    datasets = [
        (demographic, "Demographic modeling base"),
        (s2, "Sentinel-2"),
        (s1, "Sentinel-1"),
        (viirs, "VIIRS"),
    ]

    for df, name in datasets:
        validate_dataset(df, name)

    for df, name in [
        (s2, "Sentinel-2"),
        (s1, "Sentinel-1"),
        (viirs, "VIIRS"),
    ]:
        check_key_coverage(demographic, df, name)

    s2_columns = [
        *KEYS,
        "s2_n_images_annual",
        "s2_n_images_summer",
        "s2_ndvi_annual_mean",
        "s2_ndvi_annual_median",
        "s2_ndvi_summer_mean",
        "s2_ndvi_summer_median",
    ]

    s1_columns = [
        *KEYS,
        "s1_n_images_annual",
        "s1_vv_annual_mean",
        "s1_vv_annual_median",
        "s1_vh_annual_mean",
        "s1_vh_annual_median",
        "s1_vv_minus_vh_annual_mean",
        "s1_vv_minus_vh_annual_median",
    ]

    viirs_columns = [
        *KEYS,
        "viirs_n_monthly_images",
        "viirs_rad_annual_weighted_mean",
        "viirs_rad_annual_weighted_median",
        "viirs_cf_cvg_annual_mean",
        "viirs_cf_cvg_annual_median",
    ]

    final = demographic.copy()

    for df, cols in [
        (s2, s2_columns),
        (s1, s1_columns),
        (viirs, viirs_columns),
    ]:
        final = final.merge(
            df[cols],
            on=KEYS,
            how="left",
            validate="one_to_one",
        )

    final = (
        final
        .sort_values(["anno", "codice_comune"])
        .reset_index(drop=True)
    )

    duplicates = final.duplicated(KEYS).sum()

    print("\n" + "=" * 38)
    print("FINAL DATASET CHECK")
    print("=" * 38)
    print("Rows:", len(final))
    print("Columns:", len(final.columns))
    print("Municipalities:", final["codice_comune"].nunique())
    print("Years:", final["anno"].min(), "-", final["anno"].max())
    print("Duplicate municipality-year rows:", duplicates)

    if len(final) != EXPECTED_ROWS:
        raise ValueError("Unexpected final number of rows.")

    if duplicates != 0:
        raise ValueError("Duplicate keys detected after merge.")

    satellite_features = [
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

    missing = final[satellite_features].isna().sum()

    print("\n" + "=" * 38)
    print("SATELLITE FEATURE MISSING VALUES")
    print("=" * 38)
    print(missing)

    if missing.sum() != 0:
        raise ValueError(
            "Missing satellite features detected after merge."
        )

    print("\n" + "=" * 38)
    print("SAMPLE TYPES")
    print("=" * 38)
    print(final["sample_type"].value_counts(dropna=False))

    print("\n" + "=" * 38)
    print("TARGET CHECK")
    print("=" * 38)
    print(final["target_log_growth_2y"].describe())

    year_counts = (
        final.groupby("anno")
        .size()
        .reset_index(name="n_observations")
    )

    print("\nObservations per year:")
    print(year_counts.to_string(index=False))

    summary = pd.DataFrame([
        {"check": "rows", "value": len(final)},
        {"check": "columns", "value": len(final.columns)},
        {
            "check": "municipalities",
            "value": final["codice_comune"].nunique(),
        },
        {"check": "start_year", "value": final["anno"].min()},
        {"check": "end_year", "value": final["anno"].max()},
        {"check": "duplicate_keys", "value": duplicates},
        {
            "check": "missing_satellite_features",
            "value": int(missing.sum()),
        },
        {
            "check": "core_observations",
            "value": int((final["sample_type"] == "core").sum()),
        },
        {
            "check": "provisional_observations",
            "value": int(
                (
                    final["sample_type"]
                    == "provisional_2026_target"
                ).sum()
            ),
        },
    ])

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    final.to_csv(
        FINAL_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    summary.to_csv(
        SUMMARY_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    print("\n" + "=" * 38)
    print("FINAL MODELING DATASET COMPLETED")
    print("=" * 38)
    print("\nFiles saved:")
    print(FINAL_FILE)
    print(SUMMARY_FILE)


if __name__ == "__main__":
    main()