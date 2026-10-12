import ee
import geopandas as gpd
import pandas as pd
import geemap
from pathlib import Path


# =========================================================
# CONFIG
# =========================================================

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

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# =========================================================
# SENTINEL-2 PIXEL MASK
# =========================================================

def mask_s2(image):

    scl = image.select("SCL")

    # Exclude problematic pixels:
    # 1  saturated/defective
    # 3  cloud shadow
    # 7  unclassified / low-probability cloud
    # 8  medium probability cloud
    # 9  high probability cloud
    # 10 cirrus
    # 11 snow/ice

    valid = (
        scl.neq(1)
        .And(scl.neq(3))
        .And(scl.neq(7))
        .And(scl.neq(8))
        .And(scl.neq(9))
        .And(scl.neq(10))
        .And(scl.neq(11))
    )

    return (
        image
        .select("B4")
        .updateMask(valid)
        .rename("valid")
    )


# =========================================================
# MAIN
# =========================================================

def main():

    # -----------------------------------------------------
    # Earth Engine
    # -----------------------------------------------------

    ee.Initialize(
        project=PROJECT_ID
    )

    print(
        "Earth Engine initialized correctly."
    )


    # -----------------------------------------------------
    # Load municipalities
    # -----------------------------------------------------

    gdf = gpd.read_file(
        BOUNDARIES_FILE
    )

    print(
        f"Municipalities loaded: {len(gdf)}"
    )

    if len(gdf) != 92:

        raise ValueError(
            f"Expected 92 municipalities, "
            f"found {len(gdf)}."
        )


    # Earth Engine works most conveniently
    # with geographic coordinates
    gdf = gdf.to_crs(
        epsg=4326
    )


    # Keep only required columns
    gdf = gdf[
        [
            "codice_comune",
            "COMUNE",
            "geometry"
        ]
    ].copy()


    # Convert GeoPandas -> Earth Engine
    municipalities = (
        geemap.geopandas_to_ee(gdf)
    )


    # -----------------------------------------------------
    # Sentinel-2 collection
    # -----------------------------------------------------

    sentinel2 = ee.ImageCollection(
        "COPERNICUS/S2_SR_HARMONIZED"
    )


    # -----------------------------------------------------
    # Analysis
    # -----------------------------------------------------

    results = []

    print()
    print(
        "======================================"
    )
    print(
        "SENTINEL-2 MUNICIPALITY COVERAGE"
    )
    print(
        "======================================"
    )


    for year in range(2016, 2025):

        print(
            f"\nProcessing {year}..."
        )

        start = f"{year}-01-01"
        end = f"{year + 1}-01-01"


        yearly = (
            sentinel2
            .filterDate(start, end)
            .filterBounds(
                municipalities.geometry()
            )
        )


        # Pixel-level cloud masking
        valid_collection = (
            yearly.map(mask_s2)
        )


        # Number of valid observations per pixel
        valid_count = (
            valid_collection
            .count()
            .rename("valid_obs")
            .unmask(0)
        )


        # At least one valid observation
        covered = (
            valid_count
            .gt(0)
            .rename("covered")
        )


        # At least 5 observations during year
        obs_ge_5 = (
            valid_count
            .gte(5)
            .rename("obs_ge_5")
        )


        # At least 10 observations during year
        obs_ge_10 = (
            valid_count
            .gte(10)
            .rename("obs_ge_10")
        )


        # Combine metrics in one image
        metrics = (
            valid_count
            .addBands(covered)
            .addBands(obs_ge_5)
            .addBands(obs_ge_10)
        )


        # Mean over each municipality
        stats = metrics.reduceRegions(
            collection=municipalities,
            reducer=ee.Reducer.mean(),
            scale=100,
            tileScale=4
        )


        features = (
            stats
            .getInfo()["features"]
        )


        for feature in features:

            p = feature["properties"]

            results.append({
                "codice_comune":
                    str(
                        p["codice_comune"]
                    ).zfill(6),

                "comune":
                    p["COMUNE"],

                "anno":
                    year,

                "mean_valid_obs":
                    p.get(
                        "valid_obs",
                        0
                    ),

                "coverage_pct":
                    p.get(
                        "covered",
                        0
                    ) * 100,

                "pct_pixels_ge5":
                    p.get(
                        "obs_ge_5",
                        0
                    ) * 100,

                "pct_pixels_ge10":
                    p.get(
                        "obs_ge_10",
                        0
                    ) * 100
            })


        print(
            f"{year} completed."
        )


    # =====================================================
    # DATAFRAME
    # =====================================================

    df = pd.DataFrame(
        results
    )


    # =====================================================
    # CHECK SIZE
    # =====================================================

    expected_rows = (
        92 * 9
    )

    print()
    print(
        "======================================"
    )
    print(
        "DATASET CHECK"
    )
    print(
        "======================================"
    )

    print(
        "Rows:",
        len(df)
    )

    print(
        "Expected rows:",
        expected_rows
    )

    print(
        "Municipalities:",
        df[
            "codice_comune"
        ].nunique()
    )


    # =====================================================
    # YEARLY SUMMARY
    # =====================================================

    summary = (
        df.groupby("anno")
        .agg(
            municipalities=(
                "codice_comune",
                "nunique"
            ),

            min_coverage_pct=(
                "coverage_pct",
                "min"
            ),

            mean_coverage_pct=(
                "coverage_pct",
                "mean"
            ),

            min_mean_valid_obs=(
                "mean_valid_obs",
                "min"
            ),

            median_valid_obs=(
                "mean_valid_obs",
                "median"
            ),

            min_pct_pixels_ge5=(
                "pct_pixels_ge5",
                "min"
            ),

            min_pct_pixels_ge10=(
                "pct_pixels_ge10",
                "min"
            )
        )
        .reset_index()
    )


    print()
    print(
        "======================================"
    )
    print(
        "YEARLY SUMMARY"
    )
    print(
        "======================================"
    )

    print(
        summary
        .round(2)
        .to_string(
            index=False
        )
    )


    # =====================================================
    # WORST MUNICIPALITIES IN 2016
    # =====================================================

    worst_2016 = (
        df[
            df["anno"] == 2016
        ]
        .sort_values(
            [
                "pct_pixels_ge10",
                "mean_valid_obs"
            ]
        )
        .head(15)
    )


    print()
    print(
        "======================================"
    )
    print(
        "15 WORST MUNICIPALITIES - 2016"
    )
    print(
        "======================================"
    )

    print(
        worst_2016[
            [
                "codice_comune",
                "comune",
                "coverage_pct",
                "mean_valid_obs",
                "pct_pixels_ge5",
                "pct_pixels_ge10"
            ]
        ]
        .round(2)
        .to_string(
            index=False
        )
    )


    # =====================================================
    # SAVE
    # =====================================================

    detail_file = (
        OUTPUT_DIR
        / "sentinel2_municipality_coverage_2016_2024.csv"
    )

    summary_file = (
        OUTPUT_DIR
        / "sentinel2_municipality_coverage_summary.csv"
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