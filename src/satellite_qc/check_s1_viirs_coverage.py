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


def load_municipalities():
    gdf = gpd.read_file(BOUNDARIES)

    if len(gdf) != 92:
        raise ValueError(f"Expected 92 municipalities, found {len(gdf)}.")

    gdf = gdf.to_crs(epsg=4326)
    gdf = gdf[["codice_comune", "COMUNE", "geometry"]].copy()

    print(f"Municipalities loaded: {len(gdf)}")
    return geemap.geopandas_to_ee(gdf)


def mask_s1_edge(image):
    """Remove very low VV values, typically associated with edge noise."""
    vv = image.select("VV")
    return vv.updateMask(vv.gt(-30)).rename("VV")


def analyze_s1(year, municipalities, collection):
    yearly = collection.filterDate(
        f"{year}-01-01",
        f"{year + 1}-01-01",
    )

    valid_count = (
        yearly
        .map(mask_s1_edge)
        .count()
        .rename("s1_obs")
        .unmask(0)
    )

    metrics = (
        valid_count
        .addBands(valid_count.gt(0).rename("covered"))
        .addBands(valid_count.gte(10).rename("obs_ge_10"))
        .addBands(valid_count.gte(20).rename("obs_ge_20"))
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
            "mean_s1_obs": p.get("s1_obs", 0),
            "coverage_pct": p.get("covered", 0) * 100,
            "pct_pixels_ge10": p.get("obs_ge_10", 0) * 100,
            "pct_pixels_ge20": p.get("obs_ge_20", 0) * 100,
        })

    return rows


def analyze_viirs(year, municipalities, collection):
    yearly = (
        collection
        .filterDate(f"{year}-01-01", f"{year + 1}-01-01")
        .select("cf_cvg")
    )

    n_months = yearly.size().getInfo()

    months_observed = (
        yearly
        .map(lambda img: img.gt(0).rename("months_observed"))
        .sum()
        .rename("months_observed")
    )

    total_cf_cvg = yearly.sum().rename("total_cf_cvg")

    metrics = (
        months_observed
        .addBands(total_cf_cvg)
        .addBands(months_observed.gte(10).rename("months_ge_10"))
        .addBands(months_observed.gte(12).rename("months_12"))
    )

    stats = metrics.reduceRegions(
        collection=municipalities,
        reducer=ee.Reducer.mean(),
        scale=500,
        tileScale=4,
    )

    rows = []

    for feature in stats.getInfo()["features"]:
        p = feature["properties"]

        rows.append({
            "codice_comune": str(p["codice_comune"]).zfill(6),
            "comune": p["COMUNE"],
            "anno": year,
            "n_months_collection": n_months,
            "mean_months_observed": p.get("months_observed", 0),
            "mean_total_cf_cvg": p.get("total_cf_cvg", 0),
            "pct_pixels_ge10months": p.get("months_ge_10", 0) * 100,
            "pct_pixels_12months": p.get("months_12", 0) * 100,
        })

    return rows


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    municipalities = load_municipalities()

    sentinel1 = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(
            ee.Filter.listContains(
                "transmitterReceiverPolarisation", "VV"
            )
        )
        .filter(
            ee.Filter.listContains(
                "transmitterReceiverPolarisation", "VH"
            )
        )
        .filterBounds(municipalities.geometry())
    )

    viirs = (
        ee.ImageCollection("NOAA/VIIRS/DNB/MONTHLY_V1/VCMCFG")
        .filterBounds(municipalities.geometry())
    )

    s1_rows = []
    viirs_rows = []

    print("\n" + "=" * 42)
    print("SENTINEL-1 MUNICIPALITY COVERAGE")
    print("=" * 42)

    for year in YEARS:
        print(f"Processing Sentinel-1 {year}...")
        s1_rows.extend(
            analyze_s1(year, municipalities, sentinel1)
        )

    print("\n" + "=" * 42)
    print("VIIRS MUNICIPALITY COVERAGE")
    print("=" * 42)

    for year in YEARS:
        print(f"Processing VIIRS {year}...")
        viirs_rows.extend(
            analyze_viirs(year, municipalities, viirs)
        )

    s1_df = pd.DataFrame(s1_rows)
    viirs_df = pd.DataFrame(viirs_rows)

    expected = 92 * len(YEARS)

    print("\n" + "=" * 42)
    print("DATASET CHECK")
    print("=" * 42)
    print(f"S1 rows: {len(s1_df)} | expected: {expected}")
    print(f"VIIRS rows: {len(viirs_df)} | expected: {expected}")

    if len(s1_df) != expected or len(viirs_df) != expected:
        raise ValueError("Unexpected number of municipality-year rows.")

    s1_summary = (
        s1_df.groupby("anno", as_index=False)
        .agg(
            municipalities=("codice_comune", "nunique"),
            min_coverage_pct=("coverage_pct", "min"),
            min_mean_s1_obs=("mean_s1_obs", "min"),
            median_s1_obs=("mean_s1_obs", "median"),
            min_pct_pixels_ge10=("pct_pixels_ge10", "min"),
            min_pct_pixels_ge20=("pct_pixels_ge20", "min"),
        )
    )

    viirs_summary = (
        viirs_df.groupby("anno", as_index=False)
        .agg(
            municipalities=("codice_comune", "nunique"),
            min_mean_months_observed=("mean_months_observed", "min"),
            median_months_observed=("mean_months_observed", "median"),
            min_total_cf_cvg=("mean_total_cf_cvg", "min"),
            min_pct_pixels_ge10months=("pct_pixels_ge10months", "min"),
            min_pct_pixels_12months=("pct_pixels_12months", "min"),
        )
    )

    print("\n" + "=" * 42)
    print("SENTINEL-1 YEARLY SUMMARY")
    print("=" * 42)
    print(s1_summary.round(2).to_string(index=False))

    print("\n" + "=" * 42)
    print("VIIRS YEARLY SUMMARY")
    print("=" * 42)
    print(viirs_summary.round(2).to_string(index=False))

    print("\n" + "=" * 42)
    print("WORST SENTINEL-1 MUNICIPALITIES - 2017")
    print("=" * 42)

    print(
        s1_df[s1_df["anno"].eq(2017)]
        .sort_values(["pct_pixels_ge20", "mean_s1_obs"])
        .head(15)
        .round(2)
        .to_string(index=False)
    )

    print("\n" + "=" * 42)
    print("WORST VIIRS MUNICIPALITIES - 2017")
    print("=" * 42)

    print(
        viirs_df[viirs_df["anno"].eq(2017)]
        .sort_values(["pct_pixels_12months", "mean_total_cf_cvg"])
        .head(15)
        .round(2)
        .to_string(index=False)
    )

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    files = {
        OUT_DIR / "sentinel1_municipality_coverage_2016_2024.csv":
            s1_df,
        OUT_DIR / "sentinel1_municipality_coverage_summary.csv":
            s1_summary,
        OUT_DIR / "viirs_municipality_coverage_2016_2024.csv":
            viirs_df,
        OUT_DIR / "viirs_municipality_coverage_summary.csv":
            viirs_summary,
    }

    for path, df in files.items():
        df.to_csv(path, index=False, encoding="utf-8-sig")

    print("\nFiles saved:")
    for path in files:
        print(path)


if __name__ == "__main__":
    main()