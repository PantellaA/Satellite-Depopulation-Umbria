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
    / "viirs_weighting_sensitivity_2017_2024.csv"
)

SUMMARY_FILE = (
    PROJECT_DIR
    / "outputs"
    / "tables"
    / "viirs_weighting_sensitivity_summary.csv"
)

OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)


# =========================================================
# CONFIGURATION
# =========================================================

PROJECT_ID = "satellite-depopulation-umbria"

START_YEAR = 2017
END_YEAR = 2024

SCALE = 500

VIIRS_COLLECTION = (
    "NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG"
)


# =========================================================
# MONTHLY FUNCTIONS
# =========================================================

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
        .copyProperties(
            image,
            ["system:time_start"]
        )
    )


def build_simple_month(image):

    coverage = image.select("cf_cvg")

    return (
        image
        .select("avg_rad")
        .updateMask(
            coverage.gt(0)
        )
        .rename("simple_rad")
        .copyProperties(
            image,
            ["system:time_start"]
        )
    )


# =========================================================
# MAIN
# =========================================================

def main():

    ee.Initialize(
        project=PROJECT_ID
    )

    print(
        "Earth Engine initialized correctly."
    )


    # =====================================================
    # MUNICIPALITIES
    # =====================================================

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
    # COLLECTION
    # =====================================================

    viirs = (
        ee.ImageCollection(
            VIIRS_COLLECTION
        )
        .filterBounds(
            municipalities.geometry()
        )
    )


    # =====================================================
    # EXTRACTION
    # =====================================================

    rows = []

    print()
    print(
        "======================================"
    )
    print(
        "VIIRS WEIGHTING SENSITIVITY"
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

        collection = (
            viirs
            .filterDate(
                f"{year}-01-01",
                f"{year + 1}-01-01"
            )
        )

        n_months = (
            collection
            .size()
            .getInfo()
        )


        # =================================================
        # WEIGHTED ANNUAL RADIANCE
        # =================================================

        weighted_collection = (
            collection
            .map(
                build_weighted_month
            )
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
            .updateMask(
                denominator.gt(0)
            )
            .rename(
                "weighted_rad"
            )
        )


        # =================================================
        # SIMPLE ANNUAL MEAN
        # =================================================

        simple_annual = (
            collection
            .map(
                build_simple_month
            )
            .mean()
            .rename(
                "simple_rad"
            )
        )


        # =================================================
        # ONE COMPOSITE
        # =================================================

        composite = (
            weighted_annual
            .addBands(
                simple_annual
            )
        )


        # =================================================
        # MUNICIPALITY STATS
        # =================================================

        reducer = (
            ee.Reducer.mean()
            .combine(
                reducer2=ee.Reducer.median(),
                sharedInputs=True
            )
        )

        stats = (
            composite
            .reduceRegions(
                collection=municipalities,
                reducer=reducer,
                scale=SCALE,
                tileScale=8
            )
            .getInfo()["features"]
        )


        values_by_code = {}

        for feature in stats:

            p = feature[
                "properties"
            ]

            code = str(
                p["codice_comune"]
            ).zfill(6)

            values_by_code[code] = {

                "weighted_mean":
                    p.get(
                        "weighted_rad_mean"
                    ),

                "simple_mean":
                    p.get(
                        "simple_rad_mean"
                    ),

                "weighted_median":
                    p.get(
                        "weighted_rad_median"
                    ),

                "simple_median":
                    p.get(
                        "simple_rad_median"
                    )
            }


        for _, row in gdf.iterrows():

            code = row[
                "codice_comune"
            ]

            values = (
                values_by_code[
                    code
                ]
            )

            rows.append({

                "codice_comune":
                    code,

                "comune":
                    row["COMUNE"],

                "anno":
                    year,

                "viirs_n_monthly_images":
                    n_months,

                "weighted_spatial_mean":
                    values[
                        "weighted_mean"
                    ],

                "simple_spatial_mean":
                    values[
                        "simple_mean"
                    ],

                "weighted_spatial_median":
                    values[
                        "weighted_median"
                    ],

                "simple_spatial_median":
                    values[
                        "simple_median"
                    ]
            })


        print(
            f"{year} completed."
        )


    # =====================================================
    # DATAFRAME
    # =====================================================

    df = pd.DataFrame(
        rows
    )

    df["codice_comune"] = (
        df["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )


    # =====================================================
    # CHECKS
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

    print(
        "Years:",
        df["anno"].min(),
        "-",
        df["anno"].max()
    )

    print(
        "Missing values:"
    )

    print(
        df[
            [
                "weighted_spatial_mean",
                "simple_spatial_mean",
                "weighted_spatial_median",
                "simple_spatial_median"
            ]
        ]
        .isna()
        .sum()
    )


    # =====================================================
    # COMPARISON
    # =====================================================

    summary_rows = []

    comparisons = [

        (
            "spatial_mean",
            "weighted_spatial_mean",
            "simple_spatial_mean"
        ),

        (
            "spatial_median",
            "weighted_spatial_median",
            "simple_spatial_median"
        )
    ]


    for year in range(
        START_YEAR,
        END_YEAR + 1
    ):

        year_df = (
            df[
                df["anno"] == year
            ]
            .copy()
        )

        for (
            statistic,
            weighted_col,
            simple_col
        ) in comparisons:

            difference = (
                year_df[
                    weighted_col
                ]
                -
                year_df[
                    simple_col
                ]
            )

            summary_rows.append({

                "anno":
                    year,

                "statistic":
                    statistic,

                "correlation":
                    year_df[
                        weighted_col
                    ].corr(
                        year_df[
                            simple_col
                        ]
                    ),

                "mean_absolute_difference":
                    difference
                    .abs()
                    .mean(),

                "max_absolute_difference":
                    difference
                    .abs()
                    .max(),

                "mean_bias_weighted_minus_simple":
                    difference.mean()
            })


    summary = pd.DataFrame(
        summary_rows
    )


    # =====================================================
    # OVERALL COMPARISON
    # =====================================================

    overall_rows = []

    for (
        statistic,
        weighted_col,
        simple_col
    ) in comparisons:

        difference = (
            df[
                weighted_col
            ]
            -
            df[
                simple_col
            ]
        )

        overall_rows.append({

            "anno":
                "overall",

            "statistic":
                statistic,

            "correlation":
                df[
                    weighted_col
                ].corr(
                    df[
                        simple_col
                    ]
                ),

            "mean_absolute_difference":
                difference
                .abs()
                .mean(),

            "max_absolute_difference":
                difference
                .abs()
                .max(),

            "mean_bias_weighted_minus_simple":
                difference.mean()
        })


    summary = pd.concat(
        [
            summary,
            pd.DataFrame(
                overall_rows
            )
        ],
        ignore_index=True
    )


    # =====================================================
    # PRINT SUMMARY
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "WEIGHTED VS SIMPLE"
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