from pathlib import Path
import geopandas as gpd


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()
SHAPEFILE = (
    ROOT / "DATASET" / "boundaries" / "Com01012026_g"
    / "Com01012026_g_WGS84.shp"
)
OUTPUT = ROOT / "DATASET" / "processed" / "umbria_municipalities_2026.geojson"


def main():
    print("Reading ISTAT municipality boundaries...")
    gdf = gpd.read_file(SHAPEFILE, encoding="utf-8")

    print(f"\nTotal Italian municipalities: {len(gdf)}")
    print(f"CRS: {gdf.crs}")

    if "COD_REG" not in gdf.columns:
        raise ValueError("Column COD_REG not found.")

    umbria = gdf[gdf["COD_REG"].astype(int).eq(10)].copy()

    if "PRO_COM_T" in umbria.columns:
        umbria["codice_comune"] = umbria["PRO_COM_T"].astype(str).str.zfill(6)
    elif "PRO_COM" in umbria.columns:
        umbria["codice_comune"] = (
            umbria["PRO_COM"].astype(int).astype(str).str.zfill(6)
        )
    else:
        raise ValueError("Neither PRO_COM_T nor PRO_COM was found.")

    umbria["prefix"] = umbria["codice_comune"].str[:3]
    counts = umbria["prefix"].value_counts().sort_index()
    invalid = (~umbria.geometry.is_valid).sum()
    missing = umbria.geometry.isna().sum()

    print("\n" + "=" * 38)
    print("UMBRIA MUNICIPAL BOUNDARIES")
    print("=" * 38)
    print(f"Municipalities: {len(umbria)}")
    print("\nMunicipalities by ISTAT prefix:")
    print(counts.to_string())
    print(f"\nInvalid geometries: {invalid}")
    print(f"Missing geometries: {missing}")

    if len(umbria) != 92:
        raise ValueError(f"Expected 92 municipalities, found {len(umbria)}.")
    if counts.get("054", 0) != 59 or counts.get("055", 0) != 33:
        raise ValueError("Unexpected province counts.")
    if invalid or missing:
        raise ValueError("Invalid or missing geometries found.")

    name_col = next(
        (c for c in ["COMUNE", "DEN_COM", "COMUNE_A"] if c in umbria.columns),
        None,
    )
    if name_col:
        print("\nFirst municipalities:")
        print(
            umbria[["codice_comune", name_col]]
            .sort_values("codice_comune")
            .head(15)
            .to_string(index=False)
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    umbria.to_file(OUTPUT, driver="GeoJSON")
    print(f"\nSaved:\n{OUTPUT}")


if __name__ == "__main__":
    main()
