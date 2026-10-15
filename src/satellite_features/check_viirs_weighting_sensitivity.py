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
    ROOT / "outputs" / "tables"
    / "viirs_weighting_sensitivity_2017_2024.csv"
)

SUMMARY_FILE = (
    ROOT / "outputs" / "tables"
    / "viirs_weighting_sensitivity_summary.csv"
)


def build_weighted_month(image):
    radiance = image.select("avg_rad")
    coverage = image.select("cf_cvg")
    valid = coverage.gt(0)

    weighted = (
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
        weighted
        .addBands(coverage)
        .copyProperties(image, ["system:time_start"])
    )


def build_simple_month(image):
    coverage = image.select("cf_cvg")

    return (
        image.select("avg_rad")
        .updateMask(coverage.gt(0))
        .rename("simple_rad")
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


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    gdf, municipalities = load_municipalities()
    print(f"Municipalities loaded: {len(gdf)}")

    viirs = (
        ee.ImageCollection(VIIRS_COLLECTION)
        .filterBounds(municipalities.geometry())
    )

    rows = []

    print("\n" + "=" * 38)
    print("VIIRS WEIGHTING SENSITIVITY")
    print("=" * 38)

    for year in range(START_YEAR, END_YEAR + 1):
        print(f"\nProcessing {year}...")

        collection = viirs.filterDate(
            f"{year}-01-01",
            f"{year + 1}-01-01",
        )

        n_months = collection.size().getInfo()

        weighted_collection = collection.map(
            build_weighted_month
        )

        numerator = (
            weighted_collection
            .select("weighted_rad")
            .sum()
        )

        denominator = (
            weighted_collection
            .select("cf_cvg")
            .sum()
        )

        weighted_annual = (
            numerator
            .divide(denominator)
            .updateMask(denominator.gt(0))
            .rename("weighted_rad")
        )

        simple_annual = (
            collection
            .map(build_simple_month)
            .mean()
            .rename("simple_rad")
        )

        composite = weighted_annual.addBands(simple_annual)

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
                "weighted_mean":
                    p.get("weighted_rad_mean"),
                "simple_mean":
                    p.get("simple_rad_mean"),
                "weighted_median":
                    p.get("weighted_rad_median"),
                "simple_median":
                    p.get("simple_rad_median"),
            }

        for _, row in gdf.iterrows():
            code = row["codice_comune"]
            v = values[code]

            rows.append({
                "codice_comune": code,
                "comune": row["COMUNE"],
                "anno": year,
                "viirs_n_monthly_images": n_months,
                "weighted_spatial_mean":
                    v["weighted_mean"],
                "simple_spatial_mean":
                    v["simple_mean"],
                "weighted_spatial_median":
                    v["weighted_median"],
                "simple_spatial_median":
                    v["simple_median"],
            })

        print(f"{year} completed.")

    df = pd.DataFrame(rows)

    df["codice_comune"] = (
        df["codice_comune"].astype(str).str.zfill(6)
    )

    feature_cols = [
        "weighted_spatial_mean",
        "simple_spatial_mean",
        "weighted_spatial_median",
        "simple_spatial_median",
    ]

    print("\n" + "=" * 38)
    print("DATASET CHECK")
    print("=" * 38)
    print(f"Rows: {len(df)}")
    print(f"Municipalities: {df['codice_comune'].nunique()}")
    print(f"Years: {df['anno'].min()} - {df['anno'].max()}")

    print("\nMissing values:")
    print(df[feature_cols].isna().sum().to_string())

    comparisons = [
        (
            "spatial_mean",
            "weighted_spatial_mean",
            "simple_spatial_mean",
        ),
        (
            "spatial_median",
            "weighted_spatial_median",
            "simple_spatial_median",
        ),
    ]

    summary_rows = []

    for year in range(START_YEAR, END_YEAR + 1):
        year_df = df[df["anno"] == year]

        for statistic, weighted_col, simple_col in comparisons:
            difference = (
                year_df[weighted_col] - year_df[simple_col]
            )

            summary_rows.append({
                "anno": year,
                "statistic": statistic,
                "correlation":
                    year_df[weighted_col].corr(year_df[simple_col]),
                "mean_absolute_difference":
                    difference.abs().mean(),
                "max_absolute_difference":
                    difference.abs().max(),
                "mean_bias_weighted_minus_simple":
                    difference.mean(),
            })

    for statistic, weighted_col, simple_col in comparisons:
        difference = df[weighted_col] - df[simple_col]

        summary_rows.append({
            "anno": "overall",
            "statistic": statistic,
            "correlation":
                df[weighted_col].corr(df[simple_col]),
            "mean_absolute_difference":
                difference.abs().mean(),
            "max_absolute_difference":
                difference.abs().max(),
            "mean_bias_weighted_minus_simple":
                difference.mean(),
        })

    summary = pd.DataFrame(summary_rows)

    print("\n" + "=" * 38)
    print("WEIGHTED VS SIMPLE")
    print("=" * 38)
    print(summary.round(6).to_string(index=False))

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