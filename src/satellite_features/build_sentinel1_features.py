from pathlib import Path

import ee
import geemap
import geopandas as gpd
import pandas as pd


PROJECT_ID = "satellite-depopulation-umbria"
START_YEAR = 2017
END_YEAR = 2024
SCALE = 100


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
    ROOT / "DATASET" / "processed" / "sentinel1_features_2017_2024.csv"
)

SUMMARY_FILE = (
    ROOT / "outputs" / "tables" / "sentinel1_features_summary.csv"
)


def add_s1_features(image):
    vv = image.select("VV")
    vh = image.select("VH")

    valid = vv.gt(-30)

    vv = vv.updateMask(valid).rename("VV")
    vh = vh.updateMask(valid).rename("VH")

    vv_minus_vh = (
        vv.subtract(vh)
        .rename("VV_minus_VH")
    )

    return (
        vv
        .addBands(vh)
        .addBands(vv_minus_vh)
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


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    gdf, municipalities = load_municipalities()

    print(f"Municipalities loaded: {len(gdf)}")
    print(f"Final aggregation scale: {SCALE} m")

    sentinel1 = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(municipalities.geometry())
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(
            ee.Filter.listContains(
                "transmitterReceiverPolarisation",
                "VV",
            )
        )
        .filter(
            ee.Filter.listContains(
                "transmitterReceiverPolarisation",
                "VH",
            )
        )
    )

    existing, completed_years = load_existing_checkpoint()

    if not existing.empty:
        results = existing.to_dict(orient="records")
        print("\nExisting checkpoint found.")
        print("Completed years:", sorted(completed_years))
    else:
        results = []
        print("\nNo previous checkpoint found.")

    print("\n" + "=" * 42)
    print("FINAL SENTINEL-1 FEATURE EXTRACTION")
    print("=" * 42)

    for year in range(START_YEAR, END_YEAR + 1):

        if year in completed_years:
            print(f"\n{year} already completed. Skipping.")
            continue

        print(f"\nProcessing {year}...")

        collection = sentinel1.filterDate(
            f"{year}-01-01",
            f"{year + 1}-01-01",
        )

        n_images = collection.size().getInfo()

        if n_images == 0:
            raise RuntimeError(
                f"No Sentinel-1 images found for {year}."
            )

        annual_composite = (
            collection
            .map(add_s1_features)
            .median()
            .select(["VV", "VH", "VV_minus_VH"])
        )

        stats = extract_stats(
            annual_composite,
            municipalities,
        )

        values = {}

        for feature in stats:
            p = feature["properties"]
            code = str(p["codice_comune"]).zfill(6)

            values[code] = {
                "vv_mean": p.get("VV_mean"),
                "vv_median": p.get("VV_median"),
                "vh_mean": p.get("VH_mean"),
                "vh_median": p.get("VH_median"),
                "vv_minus_vh_mean": p.get("VV_minus_VH_mean"),
                "vv_minus_vh_median": p.get("VV_minus_VH_median"),
            }

        year_results = []

        for _, row in gdf.iterrows():
            code = row["codice_comune"]
            v = values.get(code, {})

            year_results.append({
                "codice_comune": code,
                "comune": row["COMUNE"],
                "anno": year,
                "s1_n_images_annual": n_images,
                "s1_vv_annual_mean": v.get("vv_mean"),
                "s1_vv_annual_median": v.get("vv_median"),
                "s1_vh_annual_mean": v.get("vh_mean"),
                "s1_vh_annual_median": v.get("vh_median"),
                "s1_vv_minus_vh_annual_mean":
                    v.get("vv_minus_vh_mean"),
                "s1_vv_minus_vh_annual_median":
                    v.get("vv_minus_vh_median"),
            })

        results.extend(year_results)

        print(f"{year} completed.")
        print(f"Images used: {n_images}")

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

    print("\n" + "=" * 42)
    print("DATASET CHECK")
    print("=" * 42)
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
            "Duplicate municipality-year observations found."
        )

    feature_cols = [
        "s1_vv_annual_mean",
        "s1_vv_annual_median",
        "s1_vh_annual_mean",
        "s1_vh_annual_median",
        "s1_vv_minus_vh_annual_mean",
        "s1_vv_minus_vh_annual_median",
    ]

    missing = df[feature_cols].isna().sum()

    print("\n" + "=" * 42)
    print("MISSING VALUES")
    print("=" * 42)
    print(missing.to_string())

    if missing.sum() > 0:
        print("\nWARNING: missing Sentinel-1 features detected.")

    print("\n" + "=" * 42)
    print("FEATURE RANGE CHECK")
    print("=" * 42)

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
    print("SENTINEL-1 FEATURES COMPLETED")
    print("=" * 42)
    print("\nFiles saved:")
    print(OUTPUT_FILE)
    print(SUMMARY_FILE)


if __name__ == "__main__":
    main()