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
    / "sentinel1_scale_sensitivity_2023.csv"
)

SUMMARY_FILE = (
    PROJECT_DIR
    / "outputs"
    / "tables"
    / "sentinel1_scale_sensitivity_summary_2023.csv"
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


# =========================================================
# SENTINEL-1 PREPROCESSING
# =========================================================

def preprocess_s1(image):
    """
    Keep VV and VH and remove very low VV values
    associated with noisy image borders.
    """

    vv = image.select("VV")
    vh = image.select("VH")

    valid = vv.gt(-30.0)

    return (
        image
        .select(
            [
                "VV",
                "VH"
            ]
        )
        .updateMask(valid)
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


    # =====================================================
    # SENTINEL-1 COLLECTION
    # =====================================================

    start = f"{YEAR}-01-01"
    end = f"{YEAR + 1}-01-01"

    sentinel1 = (
        ee.ImageCollection(
            "COPERNICUS/S1_GRD"
        )
        .filterBounds(
            municipalities.geometry()
        )
        .filterDate(
            start,
            end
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
    )

    n_images = (
        sentinel1
        .size()
        .getInfo()
    )


    # =====================================================
    # TEMPORAL MEDIAN
    # =====================================================

    processed = (
        sentinel1
        .map(preprocess_s1)
    )

    median_composite = (
        processed
        .median()
        .select(
            [
                "VV",
                "VH"
            ]
        )
    )

    vv = (
        median_composite
        .select("VV")
    )

    vh = (
        median_composite
        .select("VH")
    )

    vv_minus_vh = (
        vv
        .subtract(vh)
        .rename("VV_minus_VH")
    )

    composite = (
        vv
        .addBands(vh)
        .addBands(vv_minus_vh)
    )


    # =====================================================
    # INFO
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "SENTINEL-1 SCALE SENSITIVITY TEST"
    )
    print(
        "======================================"
    )

    print(
        f"Year: {YEAR}"
    )

    print(
        f"Images used: {n_images}"
    )

    print(
        "Features: VV, VH, VV - VH"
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

            scale_values[code] = {

                "vv":
                    p.get("VV"),

                "vh":
                    p.get("VH"),

                "vv_minus_vh":
                    p.get(
                        "VV_minus_VH"
                    )
            }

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

        code = row[
            "codice_comune"
        ]

        rows.append({

            "codice_comune":
                code,

            "comune":
                row["COMUNE"],

            # VV
            "vv_50m":
                results[50][code]["vv"],

            "vv_100m":
                results[100][code]["vv"],

            "vv_250m":
                results[250][code]["vv"],

            # VH
            "vh_50m":
                results[50][code]["vh"],

            "vh_100m":
                results[100][code]["vh"],

            "vh_250m":
                results[250][code]["vh"],

            # VV - VH
            "vv_minus_vh_50m":
                results[50][code][
                    "vv_minus_vh"
                ],

            "vv_minus_vh_100m":
                results[100][code][
                    "vv_minus_vh"
                ],

            "vv_minus_vh_250m":
                results[250][code][
                    "vv_minus_vh"
                ]
        })


    df = pd.DataFrame(
        rows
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

    feature_columns = [
        "vv_50m",
        "vv_100m",
        "vv_250m",
        "vh_50m",
        "vh_100m",
        "vh_250m",
        "vv_minus_vh_50m",
        "vv_minus_vh_100m",
        "vv_minus_vh_250m"
    ]

    print()
    print(
        "Missing values:"
    )

    print(
        df[
            feature_columns
        ]
        .isna()
        .sum()
    )


    # =====================================================
    # SCALE COMPARISON
    # =====================================================

    summary_rows = []

    base_features = [
        "vv",
        "vh",
        "vv_minus_vh"
    ]

    comparisons = [
        (50, 100),
        (100, 250),
        (50, 250)
    ]


    for feature in base_features:

        for scale_a, scale_b in comparisons:

            col_a = (
                f"{feature}_{scale_a}m"
            )

            col_b = (
                f"{feature}_{scale_b}m"
            )

            difference = (
                df[col_a]
                -
                df[col_b]
            )

            correlation = (
                df[col_a]
                .corr(
                    df[col_b]
                )
            )

            mean_abs_difference = (
                difference
                .abs()
                .mean()
            )

            max_abs_difference = (
                difference
                .abs()
                .max()
            )

            summary_rows.append({

                "feature":
                    feature,

                "comparison":
                    (
                        f"{scale_a}m_vs_"
                        f"{scale_b}m"
                    ),

                "correlation":
                    correlation,

                "mean_absolute_difference":
                    mean_abs_difference,

                "max_absolute_difference":
                    max_abs_difference
            })


    summary = pd.DataFrame(
        summary_rows
    )


    # =====================================================
    # PRINT SUMMARY
    # =====================================================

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
        .to_string(
            index=False
        )
    )


    # =====================================================
    # LARGEST VV DIFFERENCES
    # =====================================================

    df["vv_diff_50_250"] = (
        df["vv_50m"]
        -
        df["vv_250m"]
    )

    print()
    print(
        "======================================"
    )
    print(
        "LARGEST VV 50m vs 250m DIFFERENCES"
    )
    print(
        "======================================"
    )

    print(
        df
        .assign(
            absolute_difference=
                df[
                    "vv_diff_50_250"
                ].abs()
        )
        .sort_values(
            "absolute_difference",
            ascending=False
        )
        [
            [
                "codice_comune",
                "comune",
                "vv_50m",
                "vv_100m",
                "vv_250m",
                "vv_diff_50_250"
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