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
    / "sentinel1_features_2017_2024.csv"
)

SUMMARY_FILE = (
    PROJECT_DIR
    / "outputs"
    / "tables"
    / "sentinel1_features_summary.csv"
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
# Scale-sensitivity analysis showed that 100 m
# preserves municipality-level information very well
# compared with 50 m while substantially reducing
# computational cost.
SCALE = 100


# =========================================================
# SENTINEL-1 PREPROCESSING
# =========================================================

def add_s1_features(image):
    """
    Prepare Sentinel-1 VV and VH backscatter bands
    and create the VV - VH difference.

    Sentinel-1 GRD values are expressed in dB.

    Very low VV values (< -30 dB) are masked to
    reduce border / edge noise.
    """

    vv = image.select("VV")
    vh = image.select("VH")

    # Simple edge-noise mask
    valid = vv.gt(-30.0)

    vv = (
        vv
        .updateMask(valid)
        .rename("VV")
    )

    vh = (
        vh
        .updateMask(valid)
        .rename("VH")
    )

    # Difference in dB
    vv_minus_vh = (
        vv
        .subtract(vh)
        .rename("VV_minus_VH")
    )

    return (
        vv
        .addBands(vh)
        .addBands(vv_minus_vh)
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
    Compute spatial mean and median of each radar
    feature inside every municipality.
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
# CHECKPOINT UTILITIES
# =========================================================

def load_existing_checkpoint():
    """
    Resume extraction if a partially completed output
    file already exists.

    Only years containing exactly 92 municipalities
    are treated as completed.
    """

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
    """
    Save all completed years after each successful
    Earth Engine extraction.
    """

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
        f"Final aggregation scale: {SCALE} m"
    )


    # =====================================================
    # SENTINEL-1 COLLECTION
    # =====================================================

    sentinel1 = (
        ee.ImageCollection(
            "COPERNICUS/S1_GRD"
        )
        .filterBounds(
            municipalities.geometry()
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
    # FEATURE EXTRACTION
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "FINAL SENTINEL-1 FEATURE EXTRACTION"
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
        # YEARLY COLLECTION
        # =================================================

        collection = (
            sentinel1
            .filterDate(
                f"{year}-01-01",
                f"{year + 1}-01-01"
            )
        )

        n_images = (
            collection
            .size()
            .getInfo()
        )

        if n_images == 0:

            raise RuntimeError(
                f"No Sentinel-1 images "
                f"found for {year}."
            )


        # =================================================
        # PREPROCESS
        # =================================================

        processed = (
            collection
            .map(add_s1_features)
        )


        # =================================================
        # TEMPORAL MEDIAN
        #
        # For every pixel:
        # median VV through the year
        # median VH through the year
        # median (VV - VH) through the year
        # =================================================

        annual_composite = (
            processed
            .median()
            .select(
                [
                    "VV",
                    "VH",
                    "VV_minus_VH"
                ]
            )
        )


        # =================================================
        # MUNICIPALITY AGGREGATION
        # =================================================

        stats = (
            extract_municipality_stats(
                annual_composite,
                municipalities
            )
        )


        # =================================================
        # CONVERT OUTPUT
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

                # VV
                "vv_mean":
                    p.get(
                        "VV_mean"
                    ),

                "vv_median":
                    p.get(
                        "VV_median"
                    ),

                # VH
                "vh_mean":
                    p.get(
                        "VH_mean"
                    ),

                "vh_median":
                    p.get(
                        "VH_median"
                    ),

                # VV - VH
                "vv_minus_vh_mean":
                    p.get(
                        "VV_minus_VH_mean"
                    ),

                "vv_minus_vh_median":
                    p.get(
                        "VV_minus_VH_median"
                    )
            }


        # =================================================
        # FINAL MUNICIPALITY-YEAR ROWS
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

                # QC metadata
                "s1_n_images_annual":
                    n_images,

                # VV
                "s1_vv_annual_mean":
                    values.get(
                        "vv_mean"
                    ),

                "s1_vv_annual_median":
                    values.get(
                        "vv_median"
                    ),

                # VH
                "s1_vh_annual_mean":
                    values.get(
                        "vh_mean"
                    ),

                "s1_vh_annual_median":
                    values.get(
                        "vh_median"
                    ),

                # VV - VH
                "s1_vv_minus_vh_annual_mean":
                    values.get(
                        "vv_minus_vh_mean"
                    ),

                "s1_vv_minus_vh_annual_median":
                    values.get(
                        "vv_minus_vh_median"
                    )
            })


        # Add only after successful Earth Engine extraction
        results.extend(
            year_results
        )


        # =================================================
        # YEAR COMPLETED
        # =================================================

        print(
            f"{year} completed."
        )

        print(
            f"Images used: {n_images}"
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
            "observations found."
        )


    # =====================================================
    # FEATURE COLUMNS
    # =====================================================

    feature_columns = [

        "s1_vv_annual_mean",
        "s1_vv_annual_median",

        "s1_vh_annual_mean",
        "s1_vh_annual_median",

        "s1_vv_minus_vh_annual_mean",
        "s1_vv_minus_vh_annual_median"
    ]


    # =====================================================
    # MISSING VALUES
    # =====================================================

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

    if missing.sum() > 0:

        print()
        print(
            "WARNING: missing Sentinel-1 "
            "features detected."
        )


    # =====================================================
    # FEATURE RANGE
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

        minimum = (
            df[col]
            .min()
        )

        maximum = (
            df[col]
            .max()
        )

        print(
            f"{col}: "
            f"{minimum:.4f} "
            f"to "
            f"{maximum:.4f}"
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
        "SENTINEL-1 FEATURES COMPLETED"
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