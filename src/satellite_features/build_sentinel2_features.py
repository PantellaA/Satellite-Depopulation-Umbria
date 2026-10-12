from pathlib import Path

import ee
import geemap
import geopandas as gpd
import pandas as pd


# =========================================================
# PROJECT ROOT
# =========================================================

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


# =========================================================
# PATHS
# =========================================================

BOUNDARIES_FILE = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
    / "umbria_municipalities_2026.geojson"
)

OUTPUT_FILE = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
    / "sentinel2_features_2017_2024.csv"
)

SUMMARY_FILE = (
    PROJECT_DIR
    / "outputs"
    / "tables"
    / "sentinel2_features_summary.csv"
)

OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)

SUMMARY_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)


# =========================================================
# CONFIGURATION
# =========================================================

PROJECT_ID = "satellite-depopulation-umbria"

START_YEAR = 2017
END_YEAR = 2024

# Final aggregation scale.
# Sensitivity analysis showed that 100 m produces
# virtually identical municipality-level NDVI values
# compared with 50 m, while being much faster.
SCALE = 100

# Remove globally very cloudy scenes before
# pixel-level masking.
MAX_CLOUD_PERCENTAGE = 20


# =========================================================
# SENTINEL-2 PREPROCESSING
# =========================================================

def add_ndvi(image):
    """
    Compute NDVI and retain only terrestrial pixels.

    SCL classes retained:
        4 = Vegetation
        5 = Not vegetated

    This removes water, clouds, cloud shadows,
    snow and problematic pixels.
    """

    scl = image.select("SCL")

    terrestrial_mask = (
        scl.eq(4)
        .Or(scl.eq(5))
    )

    ndvi = (
        image
        .normalizedDifference(
            ["B8", "B4"]
        )
        .rename("NDVI")
        .updateMask(
            terrestrial_mask
        )
    )

    return (
        ndvi
        .copyProperties(
            image,
            ["system:time_start"]
        )
    )


# =========================================================
# MUNICIPALITY REDUCTION
# =========================================================

def extract_municipality_stats(
    composite,
    municipalities
):
    """
    Compute spatial mean and median for each
    municipality and for each band.
    """

    reducer = (
        ee.Reducer.mean()
        .combine(
            reducer2=ee.Reducer.median(),
            sharedInputs=True
        )
    )

    stats = composite.reduceRegions(
        collection=municipalities,
        reducer=reducer,
        scale=SCALE,
        tileScale=8
    )

    return stats.getInfo()["features"]


# =========================================================
# CHECKPOINT
# =========================================================

def save_checkpoint(results):

    df = pd.DataFrame(results)

    df = (
        df
        .sort_values(
            [
                "anno",
                "codice_comune"
            ]
        )
        .reset_index(drop=True)
    )

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    print(
        f"Checkpoint saved: {len(df)} rows"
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
    # Municipalities
    # -----------------------------------------------------

    gdf = gpd.read_file(
        BOUNDARIES_FILE
    )

    if len(gdf) != 92:
        raise ValueError(
            f"Expected 92 municipalities, "
            f"found {len(gdf)}."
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

    gdf["codice_comune"] = (
        gdf["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )

    municipalities = (
        geemap.geopandas_to_ee(
            gdf
        )
    )

    print(
        f"Municipalities loaded: {len(gdf)}"
    )

    print(
        f"Final aggregation scale: {SCALE} m"
    )


    # -----------------------------------------------------
    # Sentinel-2 collection
    # -----------------------------------------------------

    sentinel2 = (
        ee.ImageCollection(
            "COPERNICUS/S2_SR_HARMONIZED"
        )
        .filterBounds(
            municipalities.geometry()
        )
        .filter(
            ee.Filter.lt(
                "CLOUDY_PIXEL_PERCENTAGE",
                MAX_CLOUD_PERCENTAGE
            )
        )
        .select(
            [
                "B4",
                "B8",
                "SCL"
            ]
        )
    )


    results = []


    # =====================================================
    # FEATURE EXTRACTION
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "FINAL SENTINEL-2 FEATURE EXTRACTION"
    )
    print(
        "======================================"
    )


    for year in range(
        START_YEAR,
        END_YEAR + 1
    ):

        print()
        print(
            f"Processing {year}..."
        )


        # =================================================
        # ANNUAL NDVI
        # =================================================

        annual_collection = (
            sentinel2
            .filterDate(
                f"{year}-01-01",
                f"{year + 1}-01-01"
            )
        )

        n_images_annual = (
            annual_collection
            .size()
            .getInfo()
        )

        if n_images_annual == 0:
            raise RuntimeError(
                f"No annual images for {year}."
            )

        annual_composite = (
            annual_collection
            .map(add_ndvi)
            .median()
            .rename(
                "ndvi_annual"
            )
        )


        # =================================================
        # SUMMER NDVI
        # June-August
        # =================================================

        summer_collection = (
            sentinel2
            .filterDate(
                f"{year}-06-01",
                f"{year}-09-01"
            )
        )

        n_images_summer = (
            summer_collection
            .size()
            .getInfo()
        )

        if n_images_summer == 0:
            raise RuntimeError(
                f"No summer images for {year}."
            )

        summer_composite = (
            summer_collection
            .map(add_ndvi)
            .median()
            .rename(
                "ndvi_summer"
            )
        )


        # =================================================
        # COMBINE FEATURES
        # =================================================

        composite = (
            annual_composite
            .addBands(
                summer_composite
            )
        )


        # =================================================
        # MUNICIPALITY AGGREGATION
        # =================================================

        stats = (
            extract_municipality_stats(
                composite,
                municipalities
            )
        )


        # =================================================
        # CONVERT OUTPUT
        # =================================================

        values_by_code = {}

        for feature in stats:

            p = feature["properties"]

            code = str(
                p["codice_comune"]
            ).zfill(6)

            values_by_code[code] = {

                "annual_mean":
                    p.get(
                        "ndvi_annual_mean"
                    ),

                "annual_median":
                    p.get(
                        "ndvi_annual_median"
                    ),

                "summer_mean":
                    p.get(
                        "ndvi_summer_mean"
                    ),

                "summer_median":
                    p.get(
                        "ndvi_summer_median"
                    )
            }


        # =================================================
        # FINAL ROWS
        # =================================================

        for _, row in gdf.iterrows():

            code = row[
                "codice_comune"
            ]

            values = (
                values_by_code.get(
                    code,
                    {}
                )
            )

            results.append({

                "codice_comune":
                    code,

                "comune":
                    row["COMUNE"],

                "anno":
                    year,

                # QC
                "s2_n_images_annual":
                    n_images_annual,

                "s2_n_images_summer":
                    n_images_summer,

                # Features
                "s2_ndvi_annual_mean":
                    values.get(
                        "annual_mean"
                    ),

                "s2_ndvi_annual_median":
                    values.get(
                        "annual_median"
                    ),

                "s2_ndvi_summer_mean":
                    values.get(
                        "summer_mean"
                    ),

                "s2_ndvi_summer_median":
                    values.get(
                        "summer_median"
                    )
            })


        print(
            f"{year} completed."
        )

        print(
            f"Annual scenes: {n_images_annual}"
        )

        print(
            f"Summer scenes: {n_images_summer}"
        )

        save_checkpoint(
            results
        )


    # =====================================================
    # FINAL DATAFRAME
    # =====================================================

    df = pd.DataFrame(
        results
    )

    df = (
        df
        .sort_values(
            [
                "anno",
                "codice_comune"
            ]
        )
        .reset_index(drop=True)
    )


    # =====================================================
    # STRUCTURAL CHECKS
    # =====================================================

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

    expected_rows = (
        92
        * (
            END_YEAR
            - START_YEAR
            + 1
        )
    )

    print(
        "Rows:",
        len(df)
    )

    print(
        "Expected:",
        expected_rows
    )

    print(
        "Municipalities:",
        df[
            "codice_comune"
        ].nunique()
    )

    print(
        "Years:",
        df["anno"].min(),
        "-",
        df["anno"].max()
    )

    duplicates = (
        df
        .duplicated(
            subset=[
                "codice_comune",
                "anno"
            ]
        )
        .sum()
    )

    print(
        "Duplicate municipality-year rows:",
        duplicates
    )

    if len(df) != expected_rows:
        raise ValueError(
            "Unexpected number of rows."
        )

    if duplicates != 0:
        raise ValueError(
            "Duplicate observations found."
        )


    # =====================================================
    # FEATURE CHECKS
    # =====================================================

    feature_columns = [
        "s2_ndvi_annual_mean",
        "s2_ndvi_annual_median",
        "s2_ndvi_summer_mean",
        "s2_ndvi_summer_median"
    ]

    print()
    print(
        "======================================"
    )
    print(
        "MISSING VALUES"
    )
    print(
        "======================================"
    )

    print(
        df[
            feature_columns
        ]
        .isna()
        .sum()
    )


    # =====================================================
    # NDVI RANGE
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "NDVI RANGE CHECK"
    )
    print(
        "======================================"
    )

    for col in feature_columns:

        minimum = df[col].min()
        maximum = df[col].max()

        print(
            f"{col}: "
            f"{minimum:.4f} "
            f"to "
            f"{maximum:.4f}"
        )

        if (
            minimum < -1
            or maximum > 1
        ):
            raise ValueError(
                f"Invalid NDVI values in {col}."
            )


    # =====================================================
    # YEARLY SUMMARY
    # =====================================================

    summary = (
        df
        .groupby("anno")[
            feature_columns
        ]
        .agg(
            [
                "mean",
                "median",
                "min",
                "max"
            ]
        )
        .round(4)
    )

    print()
    print(
        "======================================"
    )
    print(
        "YEARLY FEATURE SUMMARY"
    )
    print(
        "======================================"
    )

    print(
        summary
    )


    # =====================================================
    # SAVE FINAL FILES
    # =====================================================

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    summary.to_csv(
        SUMMARY_FILE
    )

    print()
    print(
        "======================================"
    )
    print(
        "SENTINEL-2 FEATURES COMPLETED"
    )
    print(
        "======================================"
    )

    print()
    print(
        OUTPUT_FILE
    )

    print(
        SUMMARY_FILE
    )


if __name__ == "__main__":
    main()