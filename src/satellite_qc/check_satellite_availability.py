from pathlib import Path
import ee
import pandas as pd

PROJECT_ID = "satellite-depopulation-umbria"
YEARS = range(2016, 2025)


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()
OUTPUT = ROOT / "outputs" / "tables" / "satellite_availability_umbria_2016_2024.csv"


def collection_count(collection, start, end):
    return collection.filterDate(start, end).size().getInfo()


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    # Regional geometry used only for this first availability check.
    umbria = (
        ee.FeatureCollection("FAO/GAUL/2025/level1")
        .filter(ee.Filter.eq("GAUL0_NAME", "Italy"))
        .filter(ee.Filter.eq("GAUL1_NAME", "Umbria"))
    )

    n_regions = umbria.size().getInfo()
    print(f"Umbria features found: {n_regions}")
    if n_regions == 0:
        raise ValueError("Umbria boundary not found.")

    geometry = umbria.geometry()

    s1 = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(geometry)
        .filter(ee.Filter.eq("instrumentMode", "IW"))
    )
    s2 = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(geometry)
    )
    viirs = (
        ee.ImageCollection("NOAA/VIIRS/DNB/MONTHLY_V1/VCMCFG")
        .filterBounds(geometry)
    )

    first_s2 = ee.Date(
        s2.sort("system:time_start").first().get("system:time_start")
    ).format("YYYY-MM-dd").getInfo()
    print(f"\nFirst Sentinel-2 SR image over Umbria: {first_s2}")

    print("\nSentinel-2 SR GLOBAL sanity check:")
    for year in [2016, 2017, 2018]:
        count = collection_count(
            ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED"),
            f"{year}-01-01",
            f"{year + 1}-01-01",
        )
        print(f"S2 SR GLOBAL {year}: {count}")

    print("\n" + "=" * 38)
    print("SATELLITE AVAILABILITY - UMBRIA")
    print("=" * 38)

    rows = []
    for year in YEARS:
        start, end = f"{year}-01-01", f"{year + 1}-01-01"
        s2_year = s2.filterDate(start, end)

        row = {
            "anno": year,
            "sentinel1_images": collection_count(s1, start, end),
            "sentinel2_sr_images": s2_year.size().getInfo(),
            "sentinel2_cloud_lt20": (
                s2_year.filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
                .size()
                .getInfo()
            ),
            "viirs_months": collection_count(viirs, start, end),
        }
        rows.append(row)

        print(
            f"{year} | S1: {row['sentinel1_images']} "
            f"| S2 SR: {row['sentinel2_sr_images']} "
            f"| S2 cloud <20%: {row['sentinel2_cloud_lt20']} "
            f"| VIIRS: {row['viirs_months']}"
        )

    df = pd.DataFrame(rows)

    print("\n" + "=" * 38)
    print("BASIC CHECKS")
    print("=" * 38)

    s2_2016 = df.loc[df["anno"].eq(2016), "sentinel2_sr_images"].iloc[0]
    s2_2017 = df.loc[df["anno"].eq(2017), "sentinel2_sr_images"].iloc[0]

    print(f"Sentinel-2 SR images in 2016: {s2_2016}")
    print(f"Sentinel-2 SR images in 2017: {s2_2017}")

    if s2_2016 < s2_2017:
        print("OK: Sentinel-2 availability is substantially lower in 2016 than in 2017.")

    print(
        "OK: VIIRS has 12 monthly composites for every year."
        if df["viirs_months"].eq(12).all()
        else "WARNING: some years do not have 12 VIIRS composites."
    )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

    print("\nAvailability table:")
    print(df.to_string(index=False))
    print(f"\nSaved to:\n{OUTPUT}")


if __name__ == "__main__":
    main()
