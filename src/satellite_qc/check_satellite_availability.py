import ee
import pandas as pd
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
OUTPUT_DIR = PROJECT_DIR / "outputs" / "tables"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def main():

    # =====================================================
    # EARTH ENGINE
    # =====================================================

    ee.Initialize(project=PROJECT_ID)

    print("Earth Engine initialized correctly.")


    # =====================================================
    # UMBRIA BOUNDARY - GAUL 2025
    # =====================================================

    regions = ee.FeatureCollection(
        "FAO/GAUL/2025/level1"
    )

    umbria = regions.filter(
        ee.Filter.And(
            ee.Filter.eq("GAUL0_NAME", "Italy"),
            ee.Filter.eq("GAUL1_NAME", "Umbria")
        )
    )

    n_regions = umbria.size().getInfo()

    print(f"Umbria features found: {n_regions}")

    if n_regions == 0:
        raise ValueError(
            "Umbria boundary not found."
        )

    geometry = umbria.geometry()


    # =====================================================
    # COLLECTIONS
    # =====================================================

    # Sentinel-1 SAR
    sentinel1 = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(geometry)
        .filter(
            ee.Filter.eq(
                "instrumentMode",
                "IW"
            )
        )
    )


    # Sentinel-2 Surface Reflectance Level-2A
    sentinel2 = (
        ee.ImageCollection(
            "COPERNICUS/S2_SR_HARMONIZED"
        )
        .filterBounds(geometry)
    )


    # VIIRS monthly nighttime lights
    viirs = (
        ee.ImageCollection(
            "NOAA/VIIRS/DNB/MONTHLY_V1/VCMCFG"
        )
        .filterBounds(geometry)
    )


    # =====================================================
    # SENTINEL-2 SANITY CHECK
    # =====================================================

    first_s2 = sentinel2.sort(
        "system:time_start"
    ).first()

    first_s2_date = ee.Date(
        first_s2.get("system:time_start")
    ).format(
        "YYYY-MM-dd"
    ).getInfo()

    print(
        "\nFirst Sentinel-2 SR image over Umbria:",
        first_s2_date
    )


    print(
        "\nSentinel-2 SR GLOBAL sanity check:"
    )

    for year in [2016, 2017, 2018]:

        start = f"{year}-01-01"
        end = f"{year + 1}-01-01"

        global_count = (
            ee.ImageCollection(
                "COPERNICUS/S2_SR_HARMONIZED"
            )
            .filterDate(start, end)
            .size()
            .getInfo()
        )

        print(
            f"S2 SR GLOBAL {year}:",
            global_count
        )


    # =====================================================
    # AVAILABILITY BY YEAR
    # =====================================================

    results = []

    print(
        "\n======================================"
    )
    print(
        "SATELLITE AVAILABILITY - UMBRIA"
    )
    print(
        "======================================"
    )

    for year in range(2016, 2025):

        start = f"{year}-01-01"
        end = f"{year + 1}-01-01"

        # -----------------------------------------
        # Sentinel-1
        # -----------------------------------------

        s1_year = (
            sentinel1
            .filterDate(start, end)
        )

        s1_count = (
            s1_year
            .size()
            .getInfo()
        )


        # -----------------------------------------
        # Sentinel-2 SR
        # -----------------------------------------

        s2_year = (
            sentinel2
            .filterDate(start, end)
        )

        s2_count = (
            s2_year
            .size()
            .getInfo()
        )


        # Sentinel-2 scenes with scene-level
        # cloudiness < 20%
        s2_cloud20_count = (
            s2_year
            .filter(
                ee.Filter.lt(
                    "CLOUDY_PIXEL_PERCENTAGE",
                    20
                )
            )
            .size()
            .getInfo()
        )


        # -----------------------------------------
        # VIIRS
        # -----------------------------------------

        viirs_year = (
            viirs
            .filterDate(start, end)
        )

        viirs_count = (
            viirs_year
            .size()
            .getInfo()
        )


        # -----------------------------------------
        # Store
        # -----------------------------------------

        results.append({
            "anno": year,
            "sentinel1_images": s1_count,
            "sentinel2_sr_images": s2_count,
            "sentinel2_cloud_lt20": s2_cloud20_count,
            "viirs_months": viirs_count
        })


        print(
            year,
            "| S1:", s1_count,
            "| S2 SR:", s2_count,
            "| S2 cloud <20%:",
            s2_cloud20_count,
            "| VIIRS:", viirs_count
        )


    # =====================================================
    # DATAFRAME
    # =====================================================

    df = pd.DataFrame(results)


    # =====================================================
    # BASIC CHECKS
    # =====================================================

    print(
        "\n======================================"
    )
    print(
        "BASIC CHECKS"
    )
    print(
        "======================================"
    )


    s2_2016 = df.loc[
        df["anno"] == 2016,
        "sentinel2_sr_images"
    ].iloc[0]

    if s2_2016 == 0:

        print(
            "OK: Sentinel-2 SR correctly has "
            "0 images in 2016."
        )

    else:

        print(
            "WARNING: Sentinel-2 SR shows "
            f"{s2_2016} images in 2016."
        )

        print(
            "This is inconsistent with the official "
            "dataset availability and should be checked."
        )


    viirs_expected = (
        df["viirs_months"] == 12
    ).all()

    if viirs_expected:

        print(
            "OK: VIIRS has 12 monthly composites "
            "for every year."
        )

    else:

        print(
            "WARNING: some years do not have "
            "12 VIIRS composites."
        )


    # =====================================================
    # SAVE
    # =====================================================

    output_file = (
        OUTPUT_DIR
        / "satellite_availability_umbria_2016_2024.csv"
    )

    df.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig"
    )


    print(
        "\nAvailability table:"
    )

    print(
        df.to_string(index=False)
    )


    print(
        f"\nSaved to:\n{output_file}"
    )


if __name__ == "__main__":
    main()