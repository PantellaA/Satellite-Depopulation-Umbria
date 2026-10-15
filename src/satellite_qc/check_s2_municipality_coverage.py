from pathlib import Path
import ee
import geemap
import geopandas as gpd
import pandas as pd

PROJECT_ID = "satellite-depopulation-umbria"
YEARS = range(2016, 2025)


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()
BOUNDARIES = (
    ROOT / "DATASET" / "processed" / "umbria_municipalities_2026.geojson"
)
OUT_DIR = ROOT / "outputs" / "tables"


def mask_s2(image):
    """Remove bad/cloudy Sentinel-2 pixels using the SCL band."""
    scl = image.select("SCL")

    valid = (
        scl.neq(1)
        .And(scl.neq(3))
        .And(scl.neq(7))
        .And(scl.neq(8))
        .And(scl.neq(9))
        .And(scl.neq(10))
        .And(scl.neq(11))
    )

    return image.select("B4").updateMask(valid).rename("valid")


def load_municipalities():
    gdf = gpd.read_file(BOUNDARIES)

    if len(gdf) != 92:
        raise ValueError(f"Expected 92 municipalities, found {len(gdf)}.")

    gdf = gdf.to_crs(epsg=4326)
    gdf = gdf[["codice_comune", "COMUNE", "geometry"]].copy()

    print(f"Municipalities loaded: {len(gdf)}")

    return geemap.geopandas_to_ee(gdf)


def analyze_year(year, municipalities, sentinel2):
    start = f"{year}-01-01"
    end = f"{year + 1}-01-01"

    yearly = (
        sentinel2
        .filterDate(start, end)
        .filterBounds(municipalities.geometry())
    )

    valid_count = (
        yearly
        .map(mask_s2)
        .count()
        .rename("valid_obs")
        .unmask(0)
    )

    metrics = (
        valid_count
        .addBands(valid_count.gt(0).rename("covered"))
        .addBands(valid_count.gte(5).rename("obs_ge_5"))
        .addBands(valid_count.gte(10).rename("obs_ge_10"))
    )

    stats = metrics.reduceRegions(
        collection=municipalities,
        reducer=ee.Reducer.mean(),
        scale=100,
        tileScale=4,
    )

    rows = []

    for feature in stats.getInfo()["features"]:
        p = feature["properties"]

        rows.append({
            "codice_comune": str(p["codice_comune"]).zfill(6),
            "comune": p["COMUNE"],
            "anno": year,
            "mean_valid_obs": p.get("valid_obs", 0),
            "coverage_pct": p.get("covered", 0) * 100,
            "pct_pixels_ge5": p.get("obs_ge_5", 0) * 100,
            "pct_pixels_ge10": p.get("obs_ge_10", 0) * 100,
        })

    return rows


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    municipalities = load_municipalities()
    sentinel2 = ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")

    results = []

    print("\n" + "=" * 42)
    print("SENTINEL-2 MUNICIPALITY COVERAGE")
    print("=" * 42)

    for year in YEARS:
        print(f"Processing {year}...")
        results.extend(analyze_year(year, municipalities, sentinel2))

    df = pd.DataFrame(results)

    print("\n" + "=" * 42)
    print("DATASET CHECK")
    print("=" * 42)
    print(f"Rows: {len(df)}")
    print(f"Expected rows: {92 * len(YEARS)}")
    print(f"Municipalities: {df['codice_comune'].nunique()}")

    if len(df) != 92 * len(YEARS):
        raise ValueError("Unexpected number of municipality-year rows.")

    summary = (
        df.groupby("anno", as_index=False)
        .agg(
            municipalities=("codice_comune", "nunique"),
            min_coverage_pct=("coverage_pct", "min"),
            mean_coverage_pct=("coverage_pct", "mean"),
            min_mean_valid_obs=("mean_valid_obs", "min"),
            median_valid_obs=("mean_valid_obs", "median"),
            min_pct_pixels_ge5=("pct_pixels_ge5", "min"),
            min_pct_pixels_ge10=("pct_pixels_ge10", "min"),
        )
    )

    print("\n" + "=" * 42)
    print("YEARLY SUMMARY")
    print("=" * 42)
    print(summary.round(2).to_string(index=False))

    worst_2016 = (
        df[df["anno"].eq(2016)]
        .sort_values(["pct_pixels_ge10", "mean_valid_obs"])
        .head(15)
    )

    print("\n" + "=" * 42)
    print("15 WORST MUNICIPALITIES - 2016")
    print("=" * 42)

    print(
        worst_2016[
            [
                "codice_comune",
                "comune",
                "coverage_pct",
                "mean_valid_obs",
                "pct_pixels_ge5",
                "pct_pixels_ge10",
            ]
        ]
        .round(2)
        .to_string(index=False)
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    detail_file = OUT_DIR / "sentinel2_municipality_coverage_2016_2024.csv"
    summary_file = OUT_DIR / "sentinel2_municipality_coverage_summary.csv"

    df.to_csv(detail_file, index=False, encoding="utf-8-sig")
    summary.to_csv(summary_file, index=False, encoding="utf-8-sig")

    print("\nFiles saved:")
    print(detail_file)
    print(summary_file)


if __name__ == "__main__":
    main()