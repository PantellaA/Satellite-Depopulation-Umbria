from pathlib import Path

import ee
import geemap
import geopandas as gpd
import pandas as pd


PROJECT_ID = "satellite-depopulation-umbria"
START_YEAR = 2017
END_YEAR = 2024
SCALE = 500

VIIRS_COLLECTION = "NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG"


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()

BOUNDARIES = (
    ROOT / "DATASET" / "processed" / "umbria_municipalities_2026.geojson"
)

OUTPUT_FILE = (
    ROOT / "DATASET" / "processed" / "viirs_features_2017_2024.csv"
)

SUMMARY_FILE = (
    ROOT / "outputs" / "tables" / "viirs_features_summary.csv"
)


def load_municipalities():
    gdf = gpd.read_file(BOUNDARIES)

    if len(gdf) != 92:
        raise ValueError(f"Expected 92 municipalities, found {len(gdf)}.")

    gdf = gdf.to_crs(epsg=4326)
    gdf = gdf[["codice_comune", "COMUNE", "geometry"]].copy()

    gdf["codice_comune"] = (
        gdf["codice_comune"].astype(str).str.zfill(6)
    )

    return gdf, geemap.geopandas_to_ee(gdf)


def load_existing_checkpoint():
    if not OUTPUT_FILE.exists():
        return pd.DataFrame(), set()

    existing = pd.read_csv(
        OUTPUT_FILE,
        dtype={"codice_comune": str},
    )

    if existing.empty:
        return pd.DataFrame(), set()

    existing["codice_comune"] = (
        existing["codice_comune"].astype(str).str.zfill(6)
    )

    completed_years = {
        int(year)
        for year, d in existing.groupby("anno")
        if len(d) == 92 and d["codice_comune"].nunique() == 92
    }

    existing = existing[
        existing["anno"].isin(completed_years)
    ].copy()

    return existing, completed_years


def save_checkpoint(results):
    df = pd.DataFrame(results)

    df["codice_comune"] = (
        df["codice_comune"].astype(str).str.zfill(6)
    )

    df = (
        df
        .sort_values(["anno", "codice_comune"])
        .reset_index(drop=True)
    )

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    print(f"Checkpoint saved: {len(df)} rows")


def build_weighted_month(image):
    radiance = image.select("avg_rad")
    coverage = image.select("cf_cvg")
    valid = coverage.gt(0)

    weighted_radiance = (
        radiance
        .multiply(coverage)
        .updateMask(valid)
        .rename("weighted_rad")
    )

    coverage = (
        coverage
        .updateMask(valid)
        .rename("cf_cvg")
    )

    return (
        weighted_radiance
        .addBands(coverage)
        .copyProperties(image, ["system:time_start"])
    )


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    gdf, municipalities = load_municipalities()

    print(f"Municipalities loaded: {len(gdf)}")
    print(f"Aggregation scale: {SCALE} m")

    viirs = (
        ee.ImageCollection(VIIRS_COLLECTION)
        .filterBounds(municipalities.geometry())
    )

    existing, completed_years = load_existing_checkpoint()

    if not existing.empty:
        results = existing.to_dict(orient="records")
        print("\nExisting checkpoint found.")
        print("Completed years:", sorted(completed_years))
    else:
        results = []
        print("\nNo previous checkpoint found.")

    print("\n" + "=" * 38)
    print("FINAL VIIRS FEATURE EXTRACTION")
    print("=" * 38)

    for year in range(START_YEAR, END_YEAR + 1):

        if year in completed_years:
            print(f"\n{year} already completed. Skipping.")
            continue

        print(f"\nProcessing {year}...")

        collection = viirs.filterDate(
            f"{year}-01-01",
            f"{year + 1}-01-01",
        )

        n_months = collection.size().getInfo()

        if n_months == 0:
            raise RuntimeError(
                f"No VIIRS images found for {year}."
            )

        weighted = collection.map(build_weighted_month)

        numerator = (
            weighted
            .select("weighted_rad")
            .sum()
        )

        denominator = (
            weighted
            .select("cf_cvg")
            .sum()
            .rename("viirs_cf_cvg_annual")
        )

        annual_radiance = (
            numerator
            .divide(denominator)
            .updateMask(denominator.gt(0))
            .rename("viirs_rad_annual")
        )

        composite = annual_radiance.addBands(denominator)

        reducer = (
            ee.Reducer.mean()
            .combine(
                reducer2=ee.Reducer.median(),
                sharedInputs=True,
            )
        )

        stats = (
            composite
            .reduceRegions(
                collection=municipalities,
                reducer=reducer,
                scale=SCALE,
                tileScale=8,
            )
            .getInfo()["features"]
        )

        values = {}

        for feature in stats:
            p = feature["properties"]
            code = str(p["codice_comune"]).zfill(6)

            values[code] = {
                "rad_mean":
                    p.get("viirs_rad_annual_mean"),
                "rad_median":
                    p.get("viirs_rad_annual_median"),
                "coverage_mean":
                    p.get("viirs_cf_cvg_annual_mean"),
                "coverage_median":
                    p.get("viirs_cf_cvg_annual_median"),
            }

        year_results = []

        for _, row in gdf.iterrows():
            code = row["codice_comune"]
            v = values.get(code, {})

            year_results.append({
                "codice_comune": code,
                "comune": row["COMUNE"],
                "anno": year,
                "viirs_n_monthly_images": n_months,
                "viirs_rad_annual_weighted_mean":
                    v.get("rad_mean"),
                "viirs_rad_annual_weighted_median":
                    v.get("rad_median"),
                "viirs_cf_cvg_annual_mean":
                    v.get("coverage_mean"),
                "viirs_cf_cvg_annual_median":
                    v.get("coverage_median"),
            })

        results.extend(year_results)

        print(f"{year} completed.")
        print(f"Monthly images used: {n_months}")

        save_checkpoint(results)

    df = pd.DataFrame(results)

    df["codice_comune"] = (
        df["codice_comune"].astype(str).str.zfill(6)
    )

    df = (
        df
        .sort_values(["anno", "codice_comune"])
        .reset_index(drop=True)
    )

    expected = 92 * (END_YEAR - START_YEAR + 1)
    duplicates = df.duplicated(
        ["codice_comune", "anno"]
    ).sum()

    print("\n" + "=" * 38)
    print("DATASET CHECK")
    print("=" * 38)
    print(f"Rows: {len(df)}")
    print(f"Expected: {expected}")
    print(f"Municipalities: {df['codice_comune'].nunique()}")
    print(f"Years: {df['anno'].min()} - {df['anno'].max()}")
    print(f"Duplicate municipality-year rows: {duplicates}")

    if len(df) != expected:
        raise ValueError(
            f"Expected {expected} rows, found {len(df)}."
        )

    if duplicates != 0:
        raise ValueError(
            "Duplicate municipality-year rows detected."
        )

    feature_cols = [
        "viirs_rad_annual_weighted_mean",
        "viirs_rad_annual_weighted_median",
        "viirs_cf_cvg_annual_mean",
        "viirs_cf_cvg_annual_median",
    ]

    missing = df[feature_cols].isna().sum()

    print("\n" + "=" * 38)
    print("MISSING VALUES")
    print("=" * 38)
    print(missing.to_string())

    print("\n" + "=" * 38)
    print("FEATURE RANGE CHECK")
    print("=" * 38)

    for col in feature_cols:
        print(
            f"{col}: "
            f"{df[col].min():.4f} to {df[col].max():.4f}"
        )

    summary = (
        df.groupby("anno")[feature_cols]
        .agg(["mean", "median", "min", "max"])
        .round(4)
    )

    print("\n" + "=" * 38)
    print("YEARLY FEATURE SUMMARY")
    print("=" * 38)
    print(summary)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_FILE.parent.mkdir(parents=True, exist_ok=True)

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    summary.to_csv(SUMMARY_FILE)

    print("\n" + "=" * 38)
    print("VIIRS FEATURES COMPLETED")
    print("=" * 38)
    print("\nFiles saved:")
    print(OUTPUT_FILE)
    print(SUMMARY_FILE)


if __name__ == "__main__":
    main()