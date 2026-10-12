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

OUTPUT_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# =========================================================
# SENTINEL-1 EDGE MASK
# =========================================================

def mask_s1_edge(image):

    # Select only the VV band
    vv = image.select("VV")

    # Keep pixels above -30 dB.
    # Very low values are typically associated with
    # noisy image borders / edge artefacts.
    valid = vv.gt(-30.0)

    # updateMask automatically preserves the
    # original VV mask as well
    return (
        vv
        .updateMask(valid)
        .rename("VV")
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
    # Municipal boundaries
    # -----------------------------------------------------

    gdf = gpd.read_file(
        BOUNDARIES_FILE
    )

    if len(gdf) != 92:
        raise ValueError(
            f"Expected 92 municipalities, found {len(gdf)}."
        )

    gdf = gdf.to_crs(
        epsg=4326
    )

    gdf = gdf[
        [
            "codice_comune",
            "COMUNE",
            "geometry"
        ]
    ].copy()

    municipalities = (
        geemap.geopandas_to_ee(gdf)
    )

    print(
        f"Municipalities loaded: {len(gdf)}"
    )


    # =====================================================
    # SENTINEL-1
    # =====================================================

    sentinel1 = (
        ee.ImageCollection(
            "COPERNICUS/S1_GRD"
        )
        .filter(
            ee.Filter.eq(
                "instrumentMode",
                "IW"
            )
        )
        .filter(
            ee.Filter.listContains(
                "transmitterReceiverPolarisation",
                "VV"
            )
        )
        .filter(
            ee.Filter.listContains(
                "transmitterReceiverPolarisation",
                "VH"
            )
        )
        .filterBounds(
            municipalities.geometry()
        )
    )


    # =====================================================
    # VIIRS
    # =====================================================

    viirs = (
        ee.ImageCollection(
            "NOAA/VIIRS/DNB/MONTHLY_V1/VCMCFG"
        )
        .filterBounds(
            municipalities.geometry()
        )
    )


    # =====================================================
    # RESULTS
    # =====================================================

    s1_results = []
    viirs_results = []


    # =====================================================
    # SENTINEL-1 AUDIT
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "SENTINEL-1 MUNICIPALITY COVERAGE"
    )
    print(
        "======================================"
    )


    for year in range(2016, 2025):

        print(
            f"\nProcessing Sentinel-1 {year}..."
        )

        start = f"{year}-01-01"
        end = f"{year + 1}-01-01"

        yearly = sentinel1.filterDate(
            start,
            end
        )

        # Valid VV observations per pixel
        valid_count = (
            yearly
            .map(mask_s1_edge)
            .count()
            .rename("s1_obs")
            .unmask(0)
        )

        covered = (
            valid_count
            .gt(0)
            .rename("covered")
        )

        obs_ge_10 = (
            valid_count
            .gte(10)
            .rename("obs_ge_10")
        )

        obs_ge_20 = (
            valid_count
            .gte(20)
            .rename("obs_ge_20")
        )

        metrics = (
            valid_count
            .addBands(covered)
            .addBands(obs_ge_10)
            .addBands(obs_ge_20)
        )

        stats = metrics.reduceRegions(
            collection=municipalities,
            reducer=ee.Reducer.mean(),
            scale=100,
            tileScale=4
        )

        features = stats.getInfo()[
            "features"
        ]

        for feature in features:

            p = feature["properties"]

            s1_results.append({
                "codice_comune":
                    str(
                        p["codice_comune"]
                    ).zfill(6),

                "comune":
                    p["COMUNE"],

                "anno":
                    year,

                "mean_s1_obs":
                    p.get(
                        "s1_obs",
                        0
                    ),

                "coverage_pct":
                    p.get(
                        "covered",
                        0
                    ) * 100,

                "pct_pixels_ge10":
                    p.get(
                        "obs_ge_10",
                        0
                    ) * 100,

                "pct_pixels_ge20":
                    p.get(
                        "obs_ge_20",
                        0
                    ) * 100
            })

        print(
            f"Sentinel-1 {year} completed."
        )


    # =====================================================
    # VIIRS AUDIT
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "VIIRS MUNICIPALITY COVERAGE"
    )
    print(
        "======================================"
    )


    for year in range(2016, 2025):

        print(
            f"\nProcessing VIIRS {year}..."
        )

        start = f"{year}-01-01"
        end = f"{year + 1}-01-01"

        yearly = (
            viirs
            .filterDate(start, end)
            .select("cf_cvg")
        )

        n_months = (
            yearly
            .size()
            .getInfo()
        )

        # Number of months in which pixel
        # has at least one cloud-free observation
        months_observed = (
            yearly
            .map(
                lambda img:
                img.gt(0)
                .rename("month_observed")
            )
            .sum()
            .rename("months_observed")
        )

        # Total cloud-free observations
        # accumulated over the year
        total_cf_cvg = (
            yearly
            .sum()
            .rename("total_cf_cvg")
        )

        months_ge_10 = (
            months_observed
            .gte(10)
            .rename("months_ge_10")
        )

        months_12 = (
            months_observed
            .gte(12)
            .rename("months_12")
        )

        metrics = (
            months_observed
            .addBands(total_cf_cvg)
            .addBands(months_ge_10)
            .addBands(months_12)
        )

        stats = metrics.reduceRegions(
            collection=municipalities,
            reducer=ee.Reducer.mean(),
            scale=500,
            tileScale=4
        )

        features = stats.getInfo()[
            "features"
        ]

        for feature in features:

            p = feature["properties"]

            viirs_results.append({
                "codice_comune":
                    str(
                        p["codice_comune"]
                    ).zfill(6),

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
                        "months_ge_10",
                        0
                    ) * 100,

                "pct_pixels_12months":
                    p.get(
                        "months_12",
                        0
                    ) * 100
            })

        print(
            f"VIIRS {year} completed."
        )


    # =====================================================
    # DATAFRAMES
    # =====================================================

    s1_df = pd.DataFrame(
        s1_results
    )

    viirs_df = pd.DataFrame(
        viirs_results
    )


    # =====================================================
    # CHECKS
    # =====================================================

    expected_rows = 92 * 9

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
        "S1 rows:",
        len(s1_df),
        "| expected:",
        expected_rows
    )

    print(
        "VIIRS rows:",
        len(viirs_df),
        "| expected:",
        expected_rows
    )


    # =====================================================
    # SENTINEL-1 SUMMARY
    # =====================================================

    s1_summary = (
        s1_df
        .groupby("anno")
        .agg(
            municipalities=(
                "codice_comune",
                "nunique"
            ),

            min_coverage_pct=(
                "coverage_pct",
                "min"
            ),

            min_mean_s1_obs=(
                "mean_s1_obs",
                "min"
            ),

            median_s1_obs=(
                "mean_s1_obs",
                "median"
            ),

            min_pct_pixels_ge10=(
                "pct_pixels_ge10",
                "min"
            ),

            min_pct_pixels_ge20=(
                "pct_pixels_ge20",
                "min"
            )
        )
        .reset_index()
    )


    # =====================================================
    # VIIRS SUMMARY
    # =====================================================

    viirs_summary = (
        viirs_df
        .groupby("anno")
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
    print(
        "======================================"
    )
    print(
        "SENTINEL-1 YEARLY SUMMARY"
    )
    print(
        "======================================"
    )

    print(
        s1_summary
        .round(2)
        .to_string(
            index=False
        )
    )


    print()
    print(
        "======================================"
    )
    print(
        "VIIRS YEARLY SUMMARY"
    )
    print(
        "======================================"
    )

    print(
        viirs_summary
        .round(2)
        .to_string(
            index=False
        )
    )


    # =====================================================
    # WORST MUNICIPALITIES 2017
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "WORST SENTINEL-1 MUNICIPALITIES - 2017"
    )
    print(
        "======================================"
    )

    print(
        s1_df[
            s1_df["anno"] == 2017
        ]
        .sort_values(
            [
                "pct_pixels_ge20",
                "mean_s1_obs"
            ]
        )
        .head(15)
        .round(2)
        .to_string(
            index=False
        )
    )


    print()
    print(
        "======================================"
    )
    print(
        "WORST VIIRS MUNICIPALITIES - 2017"
    )
    print(
        "======================================"
    )

    print(
        viirs_df[
            viirs_df["anno"] == 2017
        ]
        .sort_values(
            [
                "pct_pixels_12months",
                "mean_total_cf_cvg"
            ]
        )
        .head(15)
        .round(2)
        .to_string(
            index=False
        )
    )


    # =====================================================
    # SAVE
    # =====================================================

    s1_file = (
        OUTPUT_DIR
        / "sentinel1_municipality_coverage_2016_2024.csv"
    )

    s1_summary_file = (
        OUTPUT_DIR
        / "sentinel1_municipality_coverage_summary.csv"
    )

    viirs_file = (
        OUTPUT_DIR
        / "viirs_municipality_coverage_2016_2024.csv"
    )

    viirs_summary_file = (
        OUTPUT_DIR
        / "viirs_municipality_coverage_summary.csv"
    )


    s1_df.to_csv(
        s1_file,
        index=False,
        encoding="utf-8-sig"
    )

    s1_summary.to_csv(
        s1_summary_file,
        index=False,
        encoding="utf-8-sig"
    )

    viirs_df.to_csv(
        viirs_file,
        index=False,
        encoding="utf-8-sig"
    )

    viirs_summary.to_csv(
        viirs_summary_file,
        index=False,
        encoding="utf-8-sig"
    )


    print()
    print("Files saved:")
    print(s1_file)
    print(s1_summary_file)
    print(viirs_file)
    print(viirs_summary_file)


if __name__ == "__main__":
    main()