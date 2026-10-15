from pathlib import Path

import ee
import geemap
import geopandas as gpd
import pandas as pd


PROJECT_ID = "satellite-depopulation-umbria"
YEAR = 2023
SCALES = [50, 100, 250]


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()

BOUNDARIES = (
    ROOT / "DATASET" / "processed" / "umbria_municipalities_2026.geojson"
)

OUTPUT_FILE = (
    ROOT / "outputs" / "tables" / "sentinel1_scale_sensitivity_2023.csv"
)

SUMMARY_FILE = (
    ROOT / "outputs" / "tables"
    / "sentinel1_scale_sensitivity_summary_2023.csv"
)


def preprocess_s1(image):
    valid = image.select("VV").gt(-30)

    return (
        image.select(["VV", "VH"])
        .updateMask(valid)
        .copyProperties(image, ["system:time_start"])
    )


def load_municipalities():
    gdf = gpd.read_file(BOUNDARIES)

    if len(gdf) != 92:
        raise ValueError(f"Expected 92 municipalities, found {len(gdf)}.")

    gdf = gdf.to_crs(epsg=4326)
    gdf = gdf[["codice_comune", "COMUNE", "geometry"]].copy()

    gdf["codice_comune"] = (
        gdf["codice_comune"].astype(str).str.zfill(6)
    )

    return gdf, geemap.geopandas_to_ee(gdf)


def extract_scale(composite, municipalities, scale):
    stats = composite.reduceRegions(
        collection=municipalities,
        reducer=ee.Reducer.mean(),
        scale=scale,
        tileScale=4,
    )

    values = {}

    for feature in stats.getInfo()["features"]:
        p = feature["properties"]
        code = str(p["codice_comune"]).zfill(6)

        values[code] = {
            "vv": p.get("VV"),
            "vh": p.get("VH"),
            "vv_minus_vh": p.get("VV_minus_VH"),
        }

    return values


def main():
    ee.Initialize(project=PROJECT_ID)
    print("Earth Engine initialized correctly.")

    gdf, municipalities = load_municipalities()
    print(f"Municipalities loaded: {len(gdf)}")

    sentinel1 = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(municipalities.geometry())
        .filterDate(f"{YEAR}-01-01", f"{YEAR + 1}-01-01")
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(
            ee.Filter.listContains(
                "transmitterReceiverPolarisation", "VV"
            )
        )
        .filter(
            ee.Filter.listContains(
                "transmitterReceiverPolarisation", "VH"
            )
        )
    )

    n_images = sentinel1.size().getInfo()

    median_composite = (
        sentinel1
        .map(preprocess_s1)
        .median()
        .select(["VV", "VH"])
    )

    vv = median_composite.select("VV")
    vh = median_composite.select("VH")

    composite = (
        vv
        .addBands(vh)
        .addBands(
            vv.subtract(vh).rename("VV_minus_VH")
        )
    )

    print("\n" + "=" * 38)
    print("SENTINEL-1 SCALE SENSITIVITY TEST")
    print("=" * 38)
    print(f"Year: {YEAR}")
    print(f"Images used: {n_images}")
    print("Features: VV, VH, VV - VH")

    results = {}

    for scale in SCALES:
        print(f"\nProcessing scale {scale} m...")

        results[scale] = extract_scale(
            composite,
            municipalities,
            scale,
        )

        print(f"Scale {scale} m completed.")

    rows = []

    for _, row in gdf.iterrows():
        code = row["codice_comune"]

        rows.append({
            "codice_comune": code,
            "comune": row["COMUNE"],

            "vv_50m": results[50][code]["vv"],
            "vv_100m": results[100][code]["vv"],
            "vv_250m": results[250][code]["vv"],

            "vh_50m": results[50][code]["vh"],
            "vh_100m": results[100][code]["vh"],
            "vh_250m": results[250][code]["vh"],

            "vv_minus_vh_50m":
                results[50][code]["vv_minus_vh"],
            "vv_minus_vh_100m":
                results[100][code]["vv_minus_vh"],
            "vv_minus_vh_250m":
                results[250][code]["vv_minus_vh"],
        })

    df = pd.DataFrame(rows)

    feature_cols = [
        "vv_50m",
        "vv_100m",
        "vv_250m",
        "vh_50m",
        "vh_100m",
        "vh_250m",
        "vv_minus_vh_50m",
        "vv_minus_vh_100m",
        "vv_minus_vh_250m",
    ]

    print("\n" + "=" * 38)
    print("DATASET CHECK")
    print("=" * 38)
    print(f"Rows: {len(df)}")
    print(f"Municipalities: {df['codice_comune'].nunique()}")

    print("\nMissing values:")
    print(df[feature_cols].isna().sum().to_string())

    base_features = ["vv", "vh", "vv_minus_vh"]
    comparisons = [(50, 100), (100, 250), (50, 250)]

    summary_rows = []

    for feature in base_features:
        for scale_a, scale_b in comparisons:
            col_a = f"{feature}_{scale_a}m"
            col_b = f"{feature}_{scale_b}m"

            difference = df[col_a] - df[col_b]

            summary_rows.append({
                "feature": feature,
                "comparison": f"{scale_a}m_vs_{scale_b}m",
                "correlation": df[col_a].corr(df[col_b]),
                "mean_absolute_difference":
                    difference.abs().mean(),
                "max_absolute_difference":
                    difference.abs().max(),
            })

    summary = pd.DataFrame(summary_rows)

    print("\n" + "=" * 38)
    print("SCALE COMPARISON")
    print("=" * 38)
    print(summary.round(6).to_string(index=False))

    df["vv_diff_50_250"] = (
        df["vv_50m"] - df["vv_250m"]
    )

    largest = (
        df.assign(
            absolute_difference=df["vv_diff_50_250"].abs()
        )
        .sort_values(
            "absolute_difference",
            ascending=False,
        )
        .head(15)
    )

    print("\n" + "=" * 38)
    print("LARGEST VV 50m vs 250m DIFFERENCES")
    print("=" * 38)

    print(
        largest[
            [
                "codice_comune",
                "comune",
                "vv_50m",
                "vv_100m",
                "vv_250m",
                "vv_diff_50_250",
            ]
        ]
        .round(5)
        .to_string(index=False)
    )

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    summary.to_csv(
        SUMMARY_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    print("\nFiles saved:")
    print(OUTPUT_FILE)
    print(SUMMARY_FILE)


if __name__ == "__main__":
    main()