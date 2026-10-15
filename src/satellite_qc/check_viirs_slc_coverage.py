from pathlib import Path

import ee
import geemap
import geopandas as gpd
import pandas as pd


PROJECT_ID = "satellite-depopulation-umbria"
YEARS = range(2017, 2025)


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


def observed_month(image):
    return (
        image.select("cf_cvg")
        .unmask(0)
        .gt(0)
        .rename("observed")
    )


def cf_coverage(image):
    return (
        image.select("cf_cvg")
        .unmask(0)
        .rename("cf_cvg")
    )


def analyze_year(year, municipalities, collection):
    yearly = collection.filterDate(
        f"{year}-01-01",
        f"{year + 1}-01-01",
    )

    n_months = yearly.size().getInfo()

    months_observed = (
        yearly
        .map(observed_month)
        .sum()
        .rename("months_observed")
    )

    total_cf_cvg = (
        yearly
        .map(cf_coverage)
        .sum()
        .rename("total_cf_cvg")
    )

    metrics = (
        months_observed
        .addBands(total_cf_cvg)
        .addBands(months_observed.gte(10).rename("months_ge10"))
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
            "pct_pixels_ge10months": p.get("months_ge10", 0) * 100,
            "pct_pixels_12months": p.get("months_12", 0) * 100,
        })

    return rows


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    municipalities = load_municipalities()

    viirs = (
        ee.ImageCollection("NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG")
        .filterBounds(municipalities.geometry())
    )

    results = []

    print("\n" + "=" * 44)
    print("VIIRS STRAY-LIGHT CORRECTED COVERAGE")
    print("=" * 44)

    for year in YEARS:
        print(f"Processing {year}...")
        results.extend(
            analyze_year(year, municipalities, viirs)
        )

    df = pd.DataFrame(results)
    expected = 92 * len(YEARS)

    print("\n" + "=" * 44)
    print("DATASET CHECK")
    print("=" * 44)
    print(f"Rows: {len(df)}")
    print(f"Expected: {expected}")
    print(f"Municipalities: {df['codice_comune'].nunique()}")

    if len(df) != expected:
        raise ValueError("Unexpected number of municipality-year rows.")

    summary = (
        df.groupby("anno", as_index=False)
        .agg(
            municipalities=("codice_comune", "nunique"),
            min_mean_months_observed=("mean_months_observed", "min"),
            median_months_observed=("mean_months_observed", "median"),
            min_total_cf_cvg=("mean_total_cf_cvg", "min"),
            min_pct_pixels_ge10months=("pct_pixels_ge10months", "min"),
            min_pct_pixels_12months=("pct_pixels_12months", "min"),
        )
    )

    print("\n" + "=" * 44)
    print("YEARLY SUMMARY")
    print("=" * 44)
    print(summary.round(2).to_string(index=False))

    worst = (
        df[df["anno"].eq(2017)]
        .sort_values(
            ["pct_pixels_12months", "mean_total_cf_cvg"]
        )
        .head(15)
    )

    print("\n" + "=" * 44)
    print("WORST MUNICIPALITIES - 2017")
    print("=" * 44)
    print(worst.round(2).to_string(index=False))

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    detail_file = (
        OUT_DIR / "viirs_slc_municipality_coverage_2017_2024.csv"
    )
    summary_file = (
        OUT_DIR / "viirs_slc_municipality_coverage_summary.csv"
    )

    df.to_csv(detail_file, index=False, encoding="utf-8-sig")
    summary.to_csv(summary_file, index=False, encoding="utf-8-sig")

    print("\nFiles saved:")
    print(detail_file)
    print(summary_file)


if __name__ == "__main__":
    main()