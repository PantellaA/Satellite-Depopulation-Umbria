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
    / "outputs"
    / "tables"
    / "sentinel2_scale_sensitivity_2023.csv"
)

SUMMARY_FILE = (
    PROJECT_DIR
    / "outputs"
    / "tables"
    / "sentinel2_scale_sensitivity_summary_2023.csv"
)

OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)


# =========================================================
# CONFIGURATION
# =========================================================

PROJECT_ID = "satellite-depopulation-umbria"

YEAR = 2023

SCALES = [
    50,
    100,
    250
]

MAX_CLOUD_PERCENTAGE = 20


# =========================================================
# SENTINEL-2 PREPROCESSING
# =========================================================

def add_ndvi(image):

    scl = image.select("SCL")

    # Keep terrestrial pixels only:
    # 4 = vegetation
    # 5 = non-vegetated land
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


    # -----------------------------------------------------
    # Sentinel-2 summer 2023
    # -----------------------------------------------------

    start = f"{YEAR}-06-01"
    end = f"{YEAR}-09-01"

    collection = (
        ee.ImageCollection(
            "COPERNICUS/S2_SR_HARMONIZED"
        )
        .filterBounds(
            municipalities.geometry()
        )
        .filterDate(
            start,
            end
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

    n_images = (
        collection
        .size()
        .getInfo()
    )

    print()
    print(
        "======================================"
    )
    print(
        "SENTINEL-2 SCALE SENSITIVITY TEST"
    )
    print(
        "======================================"
    )

    print(
        f"Year: {YEAR}"
    )

    print(
        "Period: June-August"
    )

    print(
        f"Images used: {n_images}"
    )


    # -----------------------------------------------------
    # Build the composite ONCE
    # -----------------------------------------------------

    composite = (
        collection
        .map(add_ndvi)
        .median()
        .rename("NDVI")
    )


    # =====================================================
    # EXTRACT AT DIFFERENT SCALES
    # =====================================================

    results = {}

    for scale in SCALES:

        print()
        print(
            f"Processing scale {scale} m..."
        )

        stats = (
            composite
            .reduceRegions(
                collection=municipalities,
                reducer=ee.Reducer.mean(),
                scale=scale,
                tileScale=4
            )
        )

        features = (
            stats
            .getInfo()["features"]
        )

        scale_values = {}

        for feature in features:

            p = feature[
                "properties"
            ]

            code = str(
                p["codice_comune"]
            ).zfill(6)

            scale_values[code] = (
                p.get("mean")
            )

        results[scale] = (
            scale_values
        )

        print(
            f"Scale {scale} m completed."
        )


    # =====================================================
    # BUILD COMPARISON DATASET
    # =====================================================

    rows = []

    for _, row in gdf.iterrows():

        code = str(
            row["codice_comune"]
        ).zfill(6)

        rows.append({

            "codice_comune":
                code,

            "comune":
                row["COMUNE"],

            "ndvi_50m":
                results[50].get(
                    code
                ),

            "ndvi_100m":
                results[100].get(
                    code
                ),

            "ndvi_250m":
                results[250].get(
                    code
                )
        })


    df = pd.DataFrame(
        rows
    )


    # =====================================================
    # DIFFERENCES
    # =====================================================

    df["diff_50_100"] = (
        df["ndvi_50m"]
        -
        df["ndvi_100m"]
    )

    df["diff_100_250"] = (
        df["ndvi_100m"]
        -
        df["ndvi_250m"]
    )

    df["diff_50_250"] = (
        df["ndvi_50m"]
        -
        df["ndvi_250m"]
    )


    # =====================================================
    # STRUCTURAL CHECK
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

    print(
        "Rows:",
        len(df)
    )

    print(
        "Municipalities:",
        df[
            "codice_comune"
        ].nunique()
    )

    print()
    print(
        "Missing values:"
    )

    print(
        df[
            [
                "ndvi_50m",
                "ndvi_100m",
                "ndvi_250m"
            ]
        ]
        .isna()
        .sum()
    )


    # =====================================================
    # CORRELATIONS
    # =====================================================

    corr_50_100 = (
        df["ndvi_50m"]
        .corr(
            df["ndvi_100m"]
        )
    )

    corr_100_250 = (
        df["ndvi_100m"]
        .corr(
            df["ndvi_250m"]
        )
    )

    corr_50_250 = (
        df["ndvi_50m"]
        .corr(
            df["ndvi_250m"]
        )
    )


    # =====================================================
    # ERROR METRICS
    # =====================================================

    mae_50_100 = (
        df["diff_50_100"]
        .abs()
        .mean()
    )

    mae_100_250 = (
        df["diff_100_250"]
        .abs()
        .mean()
    )

    mae_50_250 = (
        df["diff_50_250"]
        .abs()
        .mean()
    )


    max_50_100 = (
        df["diff_50_100"]
        .abs()
        .max()
    )

    max_100_250 = (
        df["diff_100_250"]
        .abs()
        .max()
    )

    max_50_250 = (
        df["diff_50_250"]
        .abs()
        .max()
    )


    # =====================================================
    # SUMMARY
    # =====================================================

    summary = pd.DataFrame({
        "comparison": [
            "50m_vs_100m",
            "100m_vs_250m",
            "50m_vs_250m"
        ],

        "correlation": [
            corr_50_100,
            corr_100_250,
            corr_50_250
        ],

        "mean_absolute_difference": [
            mae_50_100,
            mae_100_250,
            mae_50_250
        ],

        "max_absolute_difference": [
            max_50_100,
            max_100_250,
            max_50_250
        ]
    })


    print()
    print(
        "======================================"
    )
    print(
        "SCALE COMPARISON"
    )
    print(
        "======================================"
    )

    print(
        summary
        .round(6)
        .to_string(index=False)
    )


    # =====================================================
    # MUNICIPALITIES WITH LARGEST DIFFERENCE
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "LARGEST 50m vs 250m DIFFERENCES"
    )
    print(
        "======================================"
    )

    print(
        df
        .assign(
            abs_diff_50_250=
                df[
                    "diff_50_250"
                ].abs()
        )
        .sort_values(
            "abs_diff_50_250",
            ascending=False
        )
        [
            [
                "codice_comune",
                "comune",
                "ndvi_50m",
                "ndvi_100m",
                "ndvi_250m",
                "diff_50_250"
            ]
        ]
        .head(15)
        .round(5)
        .to_string(
            index=False
        )
    )


    # =====================================================
    # SAVE
    # =====================================================

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    summary.to_csv(
        SUMMARY_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    print()
    print(
        "Files saved:"
    )

    print(
        OUTPUT_FILE
    )

    print(
        SUMMARY_FILE
    )


if __name__ == "__main__":
    main()