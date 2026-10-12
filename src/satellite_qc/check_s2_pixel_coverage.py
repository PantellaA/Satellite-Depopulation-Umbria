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


# =========================================================
# CLOUD / BAD PIXEL MASK
# =========================================================

def mask_s2(image):

    scl = image.select("SCL")

    # Keep only reasonably valid pixels.
    # Excluded:
    # 1  = saturated / defective
    # 3  = cloud shadow
    # 7  = low-probability cloud / unclassified
    # 8  = medium-probability cloud
    # 9  = high-probability cloud
    # 10 = cirrus
    # 11 = snow / ice

    valid = (
        scl.neq(1)
        .And(scl.neq(3))
        .And(scl.neq(7))
        .And(scl.neq(8))
        .And(scl.neq(9))
        .And(scl.neq(10))
        .And(scl.neq(11))
    )

    # B4 is just used to inherit the actual image footprint.
    return (
        image
        .select("B4")
        .updateMask(valid)
        .rename("valid")
    )


def main():

    # =====================================================
    # EARTH ENGINE
    # =====================================================

    ee.Initialize(project=PROJECT_ID)

    print("Earth Engine initialized correctly.")


    # =====================================================
    # UMBRIA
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

    if umbria.size().getInfo() == 0:
        raise ValueError("Umbria boundary not found.")

    geometry = umbria.geometry()


    # =====================================================
    # SENTINEL-2
    # =====================================================

    sentinel2 = (
        ee.ImageCollection(
            "COPERNICUS/S2_SR_HARMONIZED"
        )
        .filterBounds(geometry)
    )


    # =====================================================
    # ANALYSIS
    # =====================================================

    results = []

    years = [2016, 2017, 2018]

    print("\n==============================================")
    print("SENTINEL-2 PIXEL-LEVEL COVERAGE")
    print("==============================================")


    for year in years:

        print(f"\n--- {year} ---")

        for month in range(1, 13):

            start = ee.Date.fromYMD(
                year,
                month,
                1
            )

            end = start.advance(
                1,
                "month"
            )

            monthly = (
                sentinel2
                .filterDate(start, end)
            )

            n_images = monthly.size().getInfo()


            if n_images == 0:

                coverage_pct = 0
                mean_valid_obs = 0
                median_valid_obs = 0

            else:

                # Apply pixel-level cloud masking
                clear_collection = monthly.map(
                    mask_s2
                )

                # Number of valid observations per pixel
                valid_count = clear_collection.count()


                # Pixels with at least one valid observation
                covered = valid_count.gt(0)


                # -------------------------------------------------
                # % of Umbrian territory with at least one
                # valid observation during the month
                # -------------------------------------------------

                coverage_fraction = (
                    covered.reduceRegion(
                        reducer=ee.Reducer.mean(),
                        geometry=geometry,
                        scale=100,
                        bestEffort=True,
                        maxPixels=1e9
                    )
                    .get("valid")
                    .getInfo()
                )

                coverage_pct = (
                    coverage_fraction * 100
                    if coverage_fraction is not None
                    else 0
                )


                # -------------------------------------------------
                # Mean valid observations per pixel
                # -------------------------------------------------

                mean_valid_obs = (
                    valid_count.reduceRegion(
                        reducer=ee.Reducer.mean(),
                        geometry=geometry,
                        scale=100,
                        bestEffort=True,
                        maxPixels=1e9
                    )
                    .get("valid")
                    .getInfo()
                )


                # -------------------------------------------------
                # Median valid observations per pixel
                # -------------------------------------------------

                median_valid_obs = (
                    valid_count.reduceRegion(
                        reducer=ee.Reducer.median(),
                        geometry=geometry,
                        scale=100,
                        bestEffort=True,
                        maxPixels=1e9
                    )
                    .get("valid")
                    .getInfo()
                )


            results.append({
                "anno": year,
                "mese": month,
                "n_scene": n_images,
                "coverage_pct": coverage_pct,
                "mean_valid_obs": mean_valid_obs,
                "median_valid_obs": median_valid_obs
            })


            print(
                f"{year}-{month:02d}"
                f" | scenes: {n_images:3d}"
                f" | coverage: {coverage_pct:6.2f}%"
                f" | mean valid obs: {mean_valid_obs:.2f}"
                f" | median: {median_valid_obs:.1f}"
            )


    # =====================================================
    # DATAFRAME
    # =====================================================

    df = pd.DataFrame(results)


    # =====================================================
    # YEAR SUMMARY
    # =====================================================

    summary = (
        df.groupby("anno")
        .agg(
            mean_monthly_coverage=(
                "coverage_pct",
                "mean"
            ),
            min_monthly_coverage=(
                "coverage_pct",
                "min"
            ),
            months_coverage_95=(
                "coverage_pct",
                lambda x: (x >= 95).sum()
            ),
            months_coverage_90=(
                "coverage_pct",
                lambda x: (x >= 90).sum()
            ),
            mean_valid_observations=(
                "mean_valid_obs",
                "mean"
            )
        )
        .reset_index()
    )


    print("\n==============================================")
    print("YEARLY PIXEL-COVERAGE SUMMARY")
    print("==============================================")

    print(
        summary.round(2).to_string(
            index=False
        )
    )


    # =====================================================
    # SAVE
    # =====================================================

    detailed_file = (
        OUTPUT_DIR
        / "sentinel2_pixel_coverage_2016_2018.csv"
    )

    summary_file = (
        OUTPUT_DIR
        / "sentinel2_pixel_coverage_summary_2016_2018.csv"
    )

    df.to_csv(
        detailed_file,
        index=False,
        encoding="utf-8-sig"
    )

    summary.to_csv(
        summary_file,
        index=False,
        encoding="utf-8-sig"
    )

    print("\nFiles saved:")
    print(detailed_file)
    print(summary_file)


if __name__ == "__main__":
    main()