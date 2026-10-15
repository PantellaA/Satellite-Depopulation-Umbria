from pathlib import Path

import ee
import geemap
import geopandas as gpd
import pandas as pd


PROJECT_ID = "satellite-depopulation-umbria"
START_YEAR = 2017
END_YEAR = 2024
SCALE = 100
MAX_CLOUD_PERCENTAGE = 20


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
    ROOT / "DATASET" / "processed" / "sentinel2_features_2017_2024.csv"
)

SUMMARY_FILE = (
    ROOT / "outputs" / "tables" / "sentinel2_features_summary.csv"
)


def add_ndvi(image):
    """Compute NDVI keeping only terrestrial SCL classes 4 and 5."""
    scl = image.select("SCL")
    terrestrial = scl.eq(4).Or(scl.eq(5))

    return (
        image.normalizedDifference(["B8", "B4"])
        .rename("NDVI")
        .updateMask(terrestrial)
        .copyProperties(image, ["system:time_start"])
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


def extract_stats(composite, municipalities):
    reducer = (
        ee.Reducer.mean()
        .combine(
            reducer2=ee.Reducer.median(),
            sharedInputs=True,
        )
    )

    return (
        composite.reduceRegions(
            collection=municipalities,
            reducer=reducer,
            scale=SCALE,
            tileScale=8,
        )
        .getInfo()["features"]
    )


def save_checkpoint(results):
    df = (
        pd.DataFrame(results)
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


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    gdf, municipalities = load_municipalities()

    print(f"Municipalities loaded: {len(gdf)}")
    print(f"Final aggregation scale: {SCALE} m")

    sentinel2 = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(municipalities.geometry())
        .filter(
            ee.Filter.lt(
                "CLOUDY_PIXEL_PERCENTAGE",
                MAX_CLOUD_PERCENTAGE,
            )
        )
        .select(["B4", "B8", "SCL"])
    )

    results = []

    print("\n" + "=" * 42)
    print("FINAL SENTINEL-2 FEATURE EXTRACTION")
    print("=" * 42)

    for year in range(START_YEAR, END_YEAR + 1):
        print(f"\nProcessing {year}...")

        annual = sentinel2.filterDate(
            f"{year}-01-01",
            f"{year + 1}-01-01",
        )

        summer = sentinel2.filterDate(
            f"{year}-06-01",
            f"{year}-09-01",
        )

        n_annual = annual.size().getInfo()
        n_summer = summer.size().getInfo()

        if n_annual == 0:
            raise RuntimeError(f"No annual images for {year}.")

        if n_summer == 0:
            raise RuntimeError(f"No summer images for {year}.")

        annual_composite = (
            annual
            .map(add_ndvi)
            .median()
            .rename("ndvi_annual")
        )

        summer_composite = (
            summer
            .map(add_ndvi)
            .median()
            .rename("ndvi_summer")
        )

        composite = annual_composite.addBands(
            summer_composite
        )

        stats = extract_stats(
            composite,
            municipalities,
        )

        values = {}

        for feature in stats:
            p = feature["properties"]
            code = str(p["codice_comune"]).zfill(6)

            values[code] = {
                "annual_mean": p.get("ndvi_annual_mean"),
                "annual_median": p.get("ndvi_annual_median"),
                "summer_mean": p.get("ndvi_summer_mean"),
                "summer_median": p.get("ndvi_summer_median"),
            }

        for _, row in gdf.iterrows():
            code = row["codice_comune"]
            v = values.get(code, {})

            results.append({
                "codice_comune": code,
                "comune": row["COMUNE"],
                "anno": year,
                "s2_n_images_annual": n_annual,
                "s2_n_images_summer": n_summer,
                "s2_ndvi_annual_mean": v.get("annual_mean"),
                "s2_ndvi_annual_median": v.get("annual_median"),
                "s2_ndvi_summer_mean": v.get("summer_mean"),
                "s2_ndvi_summer_median": v.get("summer_median"),
            })

        print(f"{year} completed.")
        print(f"Annual scenes: {n_annual}")
        print(f"Summer scenes: {n_summer}")

        save_checkpoint(results)

    df = (
        pd.DataFrame(results)
        .sort_values(["anno", "codice_comune"])
        .reset_index(drop=True)
    )

    expected = 92 * (END_YEAR - START_YEAR + 1)
    duplicates = df.duplicated(
        ["codice_comune", "anno"]
    ).sum()

    print("\n" + "=" * 42)
    print("DATASET CHECK")
    print("=" * 42)
    print(f"Rows: {len(df)}")
    print(f"Expected: {expected}")
    print(f"Municipalities: {df['codice_comune'].nunique()}")
    print(f"Years: {df['anno'].min()} - {df['anno'].max()}")
    print(f"Duplicate municipality-year rows: {duplicates}")

    if len(df) != expected:
        raise ValueError("Unexpected number of rows.")

    if duplicates != 0:
        raise ValueError("Duplicate observations found.")

    feature_cols = [
        "s2_ndvi_annual_mean",
        "s2_ndvi_annual_median",
        "s2_ndvi_summer_mean",
        "s2_ndvi_summer_median",
    ]

    print("\n" + "=" * 42)
    print("MISSING VALUES")
    print("=" * 42)
    print(df[feature_cols].isna().sum().to_string())

    print("\n" + "=" * 42)
    print("NDVI RANGE CHECK")
    print("=" * 42)

    for col in feature_cols:
        minimum = df[col].min()
        maximum = df[col].max()

        print(f"{col}: {minimum:.4f} to {maximum:.4f}")

        if minimum < -1 or maximum > 1:
            raise ValueError(
                f"Invalid NDVI values in {col}."
            )

    summary = (
        df.groupby("anno")[feature_cols]
        .agg(["mean", "median", "min", "max"])
        .round(4)
    )

    print("\n" + "=" * 42)
    print("YEARLY FEATURE SUMMARY")
    print("=" * 42)
    print(summary)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_FILE.parent.mkdir(parents=True, exist_ok=True)

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    summary.to_csv(SUMMARY_FILE)

    print("\n" + "=" * 42)
    print("SENTINEL-2 FEATURES COMPLETED")
    print("=" * 42)
    print(OUTPUT_FILE)
    print(SUMMARY_FILE)


if __name__ == "__main__":
    main()