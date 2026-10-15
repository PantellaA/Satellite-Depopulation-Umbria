from pathlib import Path
import ee
import pandas as pd

PROJECT_ID = "satellite-depopulation-umbria"
YEARS = [2016, 2017, 2018]


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()
OUT_DIR = ROOT / "outputs" / "tables"


def mask_s2(image):
    """Keep Sentinel-2 pixels not flagged as bad/cloudy in SCL."""
    scl = image.select("SCL")

    valid = (
        scl.neq(1)
        .And(scl.neq(3))
        .And(scl.neq(7))
        .And(scl.neq(8))
        .And(scl.neq(9))
        .And(scl.neq(10))
        .And(scl.neq(11))
    )

    return image.select("B4").updateMask(valid).rename("valid")


def reduce_value(image, reducer, geometry):
    return (
        image.reduceRegion(
            reducer=reducer,
            geometry=geometry,
            scale=100,
            bestEffort=True,
            maxPixels=1e9,
        )
        .get("valid")
        .getInfo()
    )


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    umbria = (
        ee.FeatureCollection("FAO/GAUL/2025/level1")
        .filter(ee.Filter.eq("GAUL0_NAME", "Italy"))
        .filter(ee.Filter.eq("GAUL1_NAME", "Umbria"))
    )

    if umbria.size().getInfo() == 0:
        raise ValueError("Umbria boundary not found.")

    geometry = umbria.geometry()

    s2 = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(geometry)
    )

    rows = []

    print("\n" + "=" * 46)
    print("SENTINEL-2 PIXEL-LEVEL COVERAGE")
    print("=" * 46)

    for year in YEARS:
        print(f"\n--- {year} ---")

        for month in range(1, 13):
            start = ee.Date.fromYMD(year, month, 1)
            monthly = s2.filterDate(start, start.advance(1, "month"))

            n_images = monthly.size().getInfo()

            coverage_pct = 0
            mean_valid = 0
            median_valid = 0

            if n_images > 0:
                valid_count = monthly.map(mask_s2).count()
                covered = valid_count.gt(0)

                coverage = reduce_value(
                    covered.rename("valid"),
                    ee.Reducer.mean(),
                    geometry,
                )

                mean_valid = reduce_value(
                    valid_count,
                    ee.Reducer.mean(),
                    geometry,
                )

                median_valid = reduce_value(
                    valid_count,
                    ee.Reducer.median(),
                    geometry,
                )

                coverage_pct = 100 * coverage if coverage is not None else 0
                mean_valid = mean_valid or 0
                median_valid = median_valid or 0

            rows.append({
                "anno": year,
                "mese": month,
                "n_scene": n_images,
                "coverage_pct": coverage_pct,
                "mean_valid_obs": mean_valid,
                "median_valid_obs": median_valid,
            })

            print(
                f"{year}-{month:02d}"
                f" | scenes: {n_images:3d}"
                f" | coverage: {coverage_pct:6.2f}%"
                f" | mean valid obs: {mean_valid:.2f}"
                f" | median: {median_valid:.1f}"
            )

    df = pd.DataFrame(rows)

    summary = (
        df.groupby("anno", as_index=False)
        .agg(
            mean_monthly_coverage=("coverage_pct", "mean"),
            min_monthly_coverage=("coverage_pct", "min"),
            months_coverage_95=("coverage_pct", lambda x: (x >= 95).sum()),
            months_coverage_90=("coverage_pct", lambda x: (x >= 90).sum()),
            mean_valid_observations=("mean_valid_obs", "mean"),
        )
    )

    print("\n" + "=" * 46)
    print("YEARLY PIXEL-COVERAGE SUMMARY")
    print("=" * 46)
    print(summary.round(2).to_string(index=False))

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    detailed_out = OUT_DIR / "sentinel2_pixel_coverage_2016_2018.csv"
    summary_out = OUT_DIR / "sentinel2_pixel_coverage_summary_2016_2018.csv"

    df.to_csv(detailed_out, index=False, encoding="utf-8-sig")
    summary.to_csv(summary_out, index=False, encoding="utf-8-sig")

    print("\nFiles saved:")
    print(detailed_out)
    print(summary_out)


if __name__ == "__main__":
    main()