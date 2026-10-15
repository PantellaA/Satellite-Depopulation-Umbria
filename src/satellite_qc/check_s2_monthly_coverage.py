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
MONTHLY_OUT = OUT_DIR / "sentinel2_monthly_coverage_umbria_2016_2018.csv"
YEARLY_OUT = OUT_DIR / "sentinel2_yearly_summary_umbria_2016_2018.csv"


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

    s2 = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(umbria.geometry())
    )

    rows = []
    print("\n" + "=" * 46)
    print("SENTINEL-2 MONTHLY COVERAGE - UMBRIA")
    print("=" * 46)

    for year in YEARS:
        print(f"\n--- {year} ---")

        for month in range(1, 13):
            start = ee.Date.fromYMD(year, month, 1)
            monthly = s2.filterDate(start, start.advance(1, "month"))

            total = monthly.size().getInfo()
            cloud20 = monthly.filter(
                ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20)
            ).size().getInfo()
            cloud10 = monthly.filter(
                ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 10)
            ).size().getInfo()

            mean_cloud = (
                monthly.aggregate_mean("CLOUDY_PIXEL_PERCENTAGE").getInfo()
                if total else None
            )

            rows.append({
                "anno": year,
                "mese": month,
                "scene_totali": total,
                "scene_cloud_lt20": cloud20,
                "scene_cloud_lt10": cloud10,
                "pct_scene_cloud_lt20": 100 * cloud20 / total if total else 0,
                "cloudiness_media": mean_cloud,
            })

            if mean_cloud is None:
                print(f"{year}-{month:02d} | no images")
            else:
                print(
                    f"{year}-{month:02d} | total: {total:3d}"
                    f" | cloud<20%: {cloud20:3d}"
                    f" | cloud<10%: {cloud10:3d}"
                    f" | mean cloud: {mean_cloud:.1f}%"
                )

    df = pd.DataFrame(rows)

    yearly = (
        df.groupby("anno", as_index=False)
        .agg(
            scene_totali=("scene_totali", "sum"),
            scene_cloud_lt20=("scene_cloud_lt20", "sum"),
            mesi_con_immagini=("scene_totali", lambda x: (x > 0).sum()),
            mesi_con_cloud_lt20=("scene_cloud_lt20", lambda x: (x > 0).sum()),
            minimo_scene_mese=("scene_totali", "min"),
            minimo_cloud_lt20_mese=("scene_cloud_lt20", "min"),
        )
    )

    print("\n" + "=" * 46)
    print("YEARLY SUMMARY")
    print("=" * 46)
    print(yearly.to_string(index=False))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(MONTHLY_OUT, index=False, encoding="utf-8-sig")
    yearly.to_csv(YEARLY_OUT, index=False, encoding="utf-8-sig")

    print("\nFiles saved:")
    print(MONTHLY_OUT)
    print(YEARLY_OUT)


if __name__ == "__main__":
    main()
