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
    / "viirs_features_2017_2024.csv"
)

SUMMARY_FILE = (
    PROJECT_DIR
    / "outputs"
    / "tables"
    / "viirs_features_summary.csv"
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

# VIIRS native pixel size is approximately 463.83 m.
SCALE = 500

VIIRS_COLLECTION = (
    "NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG"
)


# =========================================================
# CHECKPOINT UTILITIES
# =========================================================

def load_existing_checkpoint():

    if not OUTPUT_FILE.exists():
        return pd.DataFrame(), set()

    existing = pd.read_csv(
        OUTPUT_FILE,
        dtype={
            "codice_comune": str
        }
    )

    if existing.empty:
        return pd.DataFrame(), set()

    existing["codice_comune"] = (
        existing["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )

    completed_years = set()

    for year, year_df in existing.groupby("anno"):

        if (
            len(year_df) == 92
            and year_df["codice_comune"].nunique() == 92
        ):
            completed_years.add(
                int(year)
            )

    existing = existing[
        existing["anno"].isin(
            completed_years
        )
    ].copy()

    return (
        existing,
        completed_years
    )


def save_checkpoint(results):

    checkpoint = pd.DataFrame(
        results
    )

    checkpoint["codice_comune"] = (
        checkpoint["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )

    checkpoint = (
        checkpoint
        .sort_values(
            [
                "anno",
                "codice_comune"
            ]
        )
        .reset_index(drop=True)
    )

    checkpoint.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    print(
        f"Checkpoint saved: "
        f"{len(checkpoint)} rows"
    )


# =========================================================
# MONTHLY WEIGHTED NUMERATOR
# =========================================================

def build_weighted_month(image):
    """
    For every monthly VIIRS image:

        numerator = avg_rad * cf_cvg
        denominator = cf_cvg

    This allows construction of an annual radiance
    weighted by the number of cloud-free observations.
    """

    radiance = (
        image
        .select("avg_rad")
    )

    coverage = (
        image
        .select("cf_cvg")
    )

    valid = coverage.gt(0)

    weighted_radiance = (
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
        weighted_radiance
        .addBands(coverage)
        .copyProperties(
            image,
            ["system:time_start"]
        )
    )


# =========================================================
# MAIN
# =========================================================

def main():

    # =====================================================
    # EARTH ENGINE
    # =====================================================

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

    print(
        f"Aggregation scale: {SCALE} m"
    )


    # =====================================================
    # VIIRS COLLECTION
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
    # LOAD CHECKPOINT
    # =====================================================

    existing_df, completed_years = (
        load_existing_checkpoint()
    )

    if not existing_df.empty:

        results = (
            existing_df
            .to_dict(
                orient="records"
            )
        )

        print()
        print(
            "Existing checkpoint found."
        )

        print(
            "Completed years:",
            sorted(completed_years)
        )

    else:

        results = []

        print()
        print(
            "No previous checkpoint found."
        )


    # =====================================================
    # EXTRACTION
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "FINAL VIIRS FEATURE EXTRACTION"
    )
    print(
        "======================================"
    )


    for year in range(
        START_YEAR,
        END_YEAR + 1
    ):

        if year in completed_years:

            print()
            print(
                f"{year} already completed. "
                f"Skipping."
            )

            continue


        print()
        print(
            f"Processing {year}..."
        )


        # =================================================
        # YEAR COLLECTION
        # =================================================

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

        if n_months == 0:

            raise RuntimeError(
                f"No VIIRS images "
                f"found for {year}."
            )


        # =================================================
        # WEIGHT MONTHLY RADIANCE BY CF_CVG
        # =================================================

        weighted = (
            collection
            .map(
                build_weighted_month
            )
        )


        # =================================================
        # ANNUAL NUMERATOR
        #
        # sum(avg_rad * cf_cvg)
        # =================================================

        numerator = (
            weighted
            .select("weighted_rad")
            .sum()
        )


        # =================================================
        # ANNUAL DENOMINATOR
        #
        # sum(cf_cvg)
        # =================================================

        denominator = (
            weighted
            .select("cf_cvg")
            .sum()
            .rename(
                "viirs_cf_cvg_annual"
            )
        )


        # =================================================
        # WEIGHTED ANNUAL RADIANCE
        # =================================================

        annual_radiance = (
            numerator
            .divide(denominator)
            .updateMask(
                denominator.gt(0)
            )
            .rename(
                "viirs_rad_annual"
            )
        )


        # =================================================
        # COMPOSITE FOR MUNICIPAL REDUCTION
        # =================================================

        composite = (
            annual_radiance
            .addBands(
                denominator
            )
        )


        # =================================================
        # SPATIAL MEAN + MEDIAN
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


        # =================================================
        # EXTRACT VALUES BY MUNICIPALITY
        # =================================================

        values_by_code = {}

        for feature in stats:

            p = feature[
                "properties"
            ]

            code = str(
                p["codice_comune"]
            ).zfill(6)

            values_by_code[code] = {

                "rad_mean":
                    p.get(
                        "viirs_rad_annual_mean"
                    ),

                "rad_median":
                    p.get(
                        "viirs_rad_annual_median"
                    ),

                "coverage_mean":
                    p.get(
                        "viirs_cf_cvg_annual_mean"
                    ),

                "coverage_median":
                    p.get(
                        "viirs_cf_cvg_annual_median"
                    )
            }


        # =================================================
        # YEAR RESULTS
        # =================================================

        year_results = []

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

            year_results.append({

                "codice_comune":
                    code,

                "comune":
                    row["COMUNE"],

                "anno":
                    year,

                "viirs_n_monthly_images":
                    n_months,

                "viirs_rad_annual_weighted_mean":
                    values.get(
                        "rad_mean"
                    ),

                "viirs_rad_annual_weighted_median":
                    values.get(
                        "rad_median"
                    ),

                # QC variables
                "viirs_cf_cvg_annual_mean":
                    values.get(
                        "coverage_mean"
                    ),

                "viirs_cf_cvg_annual_median":
                    values.get(
                        "coverage_median"
                    )
            })


        results.extend(
            year_results
        )


        print(
            f"{year} completed."
        )

        print(
            f"Monthly images used: "
            f"{n_months}"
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

    df["codice_comune"] = (
        df["codice_comune"]
        .astype(str)
        .str.zfill(6)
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
    # DATASET CHECK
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
            f"Expected {expected_rows} rows, "
            f"found {len(df)}."
        )

    if duplicates != 0:

        raise ValueError(
            "Duplicate municipality-year "
            "rows detected."
        )


    # =====================================================
    # MISSING VALUES
    # =====================================================

    feature_columns = [

        "viirs_rad_annual_weighted_mean",
        "viirs_rad_annual_weighted_median",

        "viirs_cf_cvg_annual_mean",
        "viirs_cf_cvg_annual_median"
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

    missing = (
        df[
            feature_columns
        ]
        .isna()
        .sum()
    )

    print(
        missing
    )


    # =====================================================
    # FEATURE RANGES
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "FEATURE RANGE CHECK"
    )
    print(
        "======================================"
    )

    for col in feature_columns:

        print(
            f"{col}: "
            f"{df[col].min():.4f} "
            f"to "
            f"{df[col].max():.4f}"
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
    # FINAL SAVE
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
        "VIIRS FEATURES COMPLETED"
    )
    print(
        "======================================"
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