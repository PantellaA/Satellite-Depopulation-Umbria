from pathlib import Path

import ee
import geemap
import geopandas as gpd
import pandas as pd


PROJECT_ID = "satellite-depopulation-umbria"
YEAR = 2023
SCALES = [50, 100, 250]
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
    ROOT / "outputs" / "tables" / "sentinel2_scale_sensitivity_2023.csv"
)

SUMMARY_FILE = (
    ROOT / "outputs" / "tables"
    / "sentinel2_scale_sensitivity_summary_2023.csv"
)


def add_ndvi(image):
    """Compute NDVI using only terrestrial SCL classes 4 and 5."""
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


def extract_scale(composite, municipalities, scale):
    stats = composite.reduceRegions(
        collection=municipalities,
        reducer=ee.Reducer.mean(),
        scale=scale,
        tileScale=4,
    )

    values = {}

    for feature in stats.getInfo()["features"]:
        p = feature["properties"]
        code = str(p["codice_comune"]).zfill(6)
        values[code] = p.get("mean")

    return values


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    gdf, municipalities = load_municipalities()
    print(f"Municipalities loaded: {len(gdf)}")

    collection = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(municipalities.geometry())
        .filterDate(f"{YEAR}-06-01", f"{YEAR}-09-01")
        .filter(
            ee.Filter.lt(
                "CLOUDY_PIXEL_PERCENTAGE",
                MAX_CLOUD_PERCENTAGE,
            )
        )
        .select(["B4", "B8", "SCL"])
    )

    n_images = collection.size().getInfo()

    print("\n" + "=" * 38)
    print("SENTINEL-2 SCALE SENSITIVITY TEST")
    print("=" * 38)
    print(f"Year: {YEAR}")
    print("Period: June-August")
    print(f"Images used: {n_images}")

    composite = (
        collection
        .map(add_ndvi)
        .median()
        .rename("NDVI")
    )

    results = {}

    for scale in SCALES:
        print(f"\nProcessing scale {scale} m...")
        results[scale] = extract_scale(
            composite,
            municipalities,
            scale,
        )
        print(f"Scale {scale} m completed.")

    rows = []

    for _, row in gdf.iterrows():
        code = row["codice_comune"]

        rows.append({
            "codice_comune": code,
            "comune": row["COMUNE"],
            "ndvi_50m": results[50].get(code),
            "ndvi_100m": results[100].get(code),
            "ndvi_250m": results[250].get(code),
        })

    df = pd.DataFrame(rows)

    df["diff_50_100"] = df["ndvi_50m"] - df["ndvi_100m"]
    df["diff_100_250"] = df["ndvi_100m"] - df["ndvi_250m"]
    df["diff_50_250"] = df["ndvi_50m"] - df["ndvi_250m"]

    print("\n" + "=" * 38)
    print("DATASET CHECK")
    print("=" * 38)
    print(f"Rows: {len(df)}")
    print(f"Municipalities: {df['codice_comune'].nunique()}")

    print("\nMissing values:")
    print(
        df[["ndvi_50m", "ndvi_100m", "ndvi_250m"]]
        .isna()
        .sum()
        .to_string()
    )

    comparisons = [
        ("50m_vs_100m", "ndvi_50m", "ndvi_100m", "diff_50_100"),
        ("100m_vs_250m", "ndvi_100m", "ndvi_250m", "diff_100_250"),
        ("50m_vs_250m", "ndvi_50m", "ndvi_250m", "diff_50_250"),
    ]

    summary = pd.DataFrame([
        {
            "comparison": name,
            "correlation": df[a].corr(df[b]),
            "mean_absolute_difference": df[diff].abs().mean(),
            "max_absolute_difference": df[diff].abs().max(),
        }
        for name, a, b, diff in comparisons
    ])

    print("\n" + "=" * 38)
    print("SCALE COMPARISON")
    print("=" * 38)
    print(summary.round(6).to_string(index=False))

    print("\n" + "=" * 38)
    print("LARGEST 50m vs 250m DIFFERENCES")
    print("=" * 38)

    largest = (
        df.assign(abs_diff_50_250=df["diff_50_250"].abs())
        .sort_values("abs_diff_50_250", ascending=False)
        .head(15)
    )

    print(
        largest[
            [
                "codice_comune",
                "comune",
                "ndvi_50m",
                "ndvi_100m",
                "ndvi_250m",
                "diff_50_250",
            ]
        ]
        .round(5)
        .to_string(index=False)
    )

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    summary.to_csv(
        SUMMARY_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    print("\nFiles saved:")
    print(OUTPUT_FILE)
    print(SUMMARY_FILE)


if __name__ == "__main__":
    main()