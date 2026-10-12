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
    # UMBRIA BOUNDARY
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
    # SENTINEL-2 SURFACE REFLECTANCE
    # =====================================================

    sentinel2 = (
        ee.ImageCollection(
            "COPERNICUS/S2_SR_HARMONIZED"
        )
        .filterBounds(geometry)
    )


    # =====================================================
    # MONTHLY AVAILABILITY
    # =====================================================

    results = []

    years = [2016, 2017, 2018]

    print("\n==============================================")
    print("SENTINEL-2 MONTHLY COVERAGE - UMBRIA")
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

            # Total scenes
            total_count = (
                monthly
                .size()
                .getInfo()
            )

            # Scenes with cloudiness < 20%
            cloud20_count = (
                monthly
                .filter(
                    ee.Filter.lt(
                        "CLOUDY_PIXEL_PERCENTAGE",
                        20
                    )
                )
                .size()
                .getInfo()
            )

            # Scenes with cloudiness < 10%
            cloud10_count = (
                monthly
                .filter(
                    ee.Filter.lt(
                        "CLOUDY_PIXEL_PERCENTAGE",
                        10
                    )
                )
                .size()
                .getInfo()
            )

            # Mean scene-level cloudiness
            if total_count > 0:

                mean_cloud = (
                    monthly
                    .aggregate_mean(
                        "CLOUDY_PIXEL_PERCENTAGE"
                    )
                    .getInfo()
                )

            else:
                mean_cloud = None


            # Percentage of scenes under 20% cloud
            if total_count > 0:

                pct_cloud20 = (
                    cloud20_count
                    / total_count
                    * 100
                )

            else:
                pct_cloud20 = 0


            results.append({
                "anno": year,
                "mese": month,
                "scene_totali": total_count,
                "scene_cloud_lt20": cloud20_count,
                "scene_cloud_lt10": cloud10_count,
                "pct_scene_cloud_lt20": pct_cloud20,
                "cloudiness_media": mean_cloud
            })


            print(
                f"{year}-{month:02d}"
                f" | total: {total_count:3d}"
                f" | cloud<20%: {cloud20_count:3d}"
                f" | cloud<10%: {cloud10_count:3d}"
                f" | mean cloud: "
                f"{mean_cloud:.1f}%"
                if mean_cloud is not None
                else
                f"{year}-{month:02d} | no images"
            )


    # =====================================================
    # DATAFRAME
    # =====================================================

    df = pd.DataFrame(results)


    # =====================================================
    # YEARLY SUMMARY
    # =====================================================

    yearly_summary = (
        df.groupby("anno")
        .agg(
            scene_totali=("scene_totali", "sum"),
            scene_cloud_lt20=("scene_cloud_lt20", "sum"),
            mesi_con_immagini=(
                "scene_totali",
                lambda x: (x > 0).sum()
            ),
            mesi_con_cloud_lt20=(
                "scene_cloud_lt20",
                lambda x: (x > 0).sum()
            ),
            minimo_scene_mese=(
                "scene_totali",
                "min"
            ),
            minimo_cloud_lt20_mese=(
                "scene_cloud_lt20",
                "min"
            )
        )
        .reset_index()
    )


    print("\n==============================================")
    print("YEARLY SUMMARY")
    print("==============================================")

    print(
        yearly_summary.to_string(index=False)
    )


    # =====================================================
    # SAVE
    # =====================================================

    monthly_output = (
        OUTPUT_DIR
        / "sentinel2_monthly_coverage_umbria_2016_2018.csv"
    )

    yearly_output = (
        OUTPUT_DIR
        / "sentinel2_yearly_summary_umbria_2016_2018.csv"
    )


    df.to_csv(
        monthly_output,
        index=False,
        encoding="utf-8-sig"
    )

    yearly_summary.to_csv(
        yearly_output,
        index=False,
        encoding="utf-8-sig"
    )


    print("\nFiles saved:")
    print(monthly_output)
    print(yearly_output)


if __name__ == "__main__":
    main()