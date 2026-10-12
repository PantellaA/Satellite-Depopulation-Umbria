import ee
import geopandas as gpd
import pandas as pd
import geemap
from pathlib import Path


PROJECT_ID = "satellite-depopulation-umbria"

def find_project_root():
    current = Path(__file__).resolve().parent

    for parent in [current, *current.parents]:
        if (
            (parent / "src").exists()
            and (parent / "requirements.txt").exists()
        ):
            return parent

    raise RuntimeError("Project root not found.")


PROJECT_DIR = find_project_root()

BOUNDARIES_FILE = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
    / "umbria_municipalities_2026.geojson"
)

OUTPUT_DIR = (
    PROJECT_DIR
    / "outputs"
    / "tables"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def observed_month(img):
    return (
        img.select("cf_cvg")
        .unmask(0)
        .gt(0)
        .rename("observed")
    )


def cf_coverage(img):
    return (
        img.select("cf_cvg")
        .unmask(0)
        .rename("cf_cvg")
    )


def main():

    ee.Initialize(project=PROJECT_ID)

    print("Earth Engine initialized correctly.")

    # --------------------------------------------------
    # Municipalities
    # --------------------------------------------------

    gdf = gpd.read_file(BOUNDARIES_FILE)

    if len(gdf) != 92:
        raise ValueError(
            f"Expected 92 municipalities, found {len(gdf)}."
        )

    gdf = gdf.to_crs(epsg=4326)

    gdf = gdf[
        [
            "codice_comune",
            "COMUNE",
            "geometry"
        ]
    ].copy()

    municipalities = geemap.geopandas_to_ee(gdf)

    print(f"Municipalities loaded: {len(gdf)}")

    # --------------------------------------------------
    # VIIRS STRAY-LIGHT CORRECTED
    # --------------------------------------------------

    viirs = (
        ee.ImageCollection(
            "NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG"
        )
        .filterBounds(
            municipalities.geometry()
        )
    )

    results = []

    print()
    print("======================================")
    print("VIIRS STRAY-LIGHT CORRECTED COVERAGE")
    print("======================================")

    for year in range(2017, 2025):

        print(f"\nProcessing {year}...")

        start = f"{year}-01-01"
        end = f"{year + 1}-01-01"

        yearly = viirs.filterDate(start, end)

        n_months = yearly.size().getInfo()

        # Number of months with at least one
        # cloud-free observation for each pixel
        months_observed = (
            yearly
            .map(observed_month)
            .sum()
            .rename("months_observed")
        )

        # Total number of cloud-free observations
        # accumulated during the year
        total_cf_cvg = (
            yearly
            .map(cf_coverage)
            .sum()
            .rename("total_cf_cvg")
        )

        ge10 = (
            months_observed
            .gte(10)
            .rename("months_ge10")
        )

        all12 = (
            months_observed
            .gte(12)
            .rename("months_12")
        )

        metrics = (
            months_observed
            .addBands(total_cf_cvg)
            .addBands(ge10)
            .addBands(all12)
        )

        stats = metrics.reduceRegions(
            collection=municipalities,
            reducer=ee.Reducer.mean(),
            scale=500,
            tileScale=4
        )

        features = stats.getInfo()["features"]

        for feature in features:

            p = feature["properties"]

            results.append({
                "codice_comune":
                    str(p["codice_comune"]).zfill(6),

                "comune":
                    p["COMUNE"],

                "anno":
                    year,

                "n_months_collection":
                    n_months,

                "mean_months_observed":
                    p.get(
                        "months_observed",
                        0
                    ),

                "mean_total_cf_cvg":
                    p.get(
                        "total_cf_cvg",
                        0
                    ),

                "pct_pixels_ge10months":
                    p.get(
                        "months_ge10",
                        0
                    ) * 100,

                "pct_pixels_12months":
                    p.get(
                        "months_12",
                        0
                    ) * 100
            })

        print(f"{year} completed.")

    # --------------------------------------------------
    # DataFrame
    # --------------------------------------------------

    df = pd.DataFrame(results)

    print()
    print("======================================")
    print("DATASET CHECK")
    print("======================================")

    print("Rows:", len(df))
    print("Expected:", 92 * 8)
    print(
        "Municipalities:",
        df["codice_comune"].nunique()
    )

    # --------------------------------------------------
    # Summary
    # --------------------------------------------------

    summary = (
        df.groupby("anno")
        .agg(
            municipalities=(
                "codice_comune",
                "nunique"
            ),

            min_mean_months_observed=(
                "mean_months_observed",
                "min"
            ),

            median_months_observed=(
                "mean_months_observed",
                "median"
            ),

            min_total_cf_cvg=(
                "mean_total_cf_cvg",
                "min"
            ),

            min_pct_pixels_ge10months=(
                "pct_pixels_ge10months",
                "min"
            ),

            min_pct_pixels_12months=(
                "pct_pixels_12months",
                "min"
            )
        )
        .reset_index()
    )

    print()
    print("======================================")
    print("YEARLY SUMMARY")
    print("======================================")

    print(
        summary
        .round(2)
        .to_string(index=False)
    )

    # --------------------------------------------------
    # Worst municipalities 2017
    # --------------------------------------------------

    print()
    print("======================================")
    print("WORST MUNICIPALITIES - 2017")
    print("======================================")

    worst = (
        df[df["anno"] == 2017]
        .sort_values(
            [
                "pct_pixels_12months",
                "mean_total_cf_cvg"
            ]
        )
        .head(15)
    )

    print(
        worst.round(2)
        .to_string(index=False)
    )

    # --------------------------------------------------
    # Save
    # --------------------------------------------------

    detail_file = (
        OUTPUT_DIR
        / "viirs_slc_municipality_coverage_2017_2024.csv"
    )

    summary_file = (
        OUTPUT_DIR
        / "viirs_slc_municipality_coverage_summary.csv"
    )

    df.to_csv(
        detail_file,
        index=False,
        encoding="utf-8-sig"
    )

    summary.to_csv(
        summary_file,
        index=False,
        encoding="utf-8-sig"
    )

    print()
    print("Files saved:")
    print(detail_file)
    print(summary_file)


if __name__ == "__main__":
    main()