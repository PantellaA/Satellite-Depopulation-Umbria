from pathlib import Path
import geopandas as gpd


# =========================================================
# PATHS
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

SHAPEFILE = (
    PROJECT_DIR
    / "DATASET"
    / "boundaries"
    / "Com01012026_g"
    / "Com01012026_g_WGS84.shp"
)

OUTPUT_DIR = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def main():

    # =====================================================
    # READ SHAPEFILE
    # =====================================================

    print("Reading ISTAT municipality boundaries...")

    gdf = gpd.read_file(
        SHAPEFILE,
        encoding="utf-8"
    )
    print("\nAvailable columns:")
    print(gdf.columns.tolist())

    print("\nCRS:")
    print(gdf.crs)

    print("\nTotal Italian municipalities:")
    print(len(gdf))


    # =====================================================
    # FILTER UMBRIA
    # ISTAT region code for Umbria = 10
    # =====================================================

    if "COD_REG" not in gdf.columns:
        raise ValueError(
            "Column COD_REG not found. "
            "Check the columns printed above."
        )

    umbria = gdf[
        gdf["COD_REG"].astype(int) == 10
    ].copy()


    # =====================================================
    # BASIC CHECKS
    # =====================================================

    print("\n======================================")
    print("UMBRIA MUNICIPAL BOUNDARIES")
    print("======================================")

    print("\nNumber of municipalities:")
    print(len(umbria))

    if len(umbria) == 92:
        print("OK: found all 92 Umbrian municipalities.")
    else:
        print(
            f"WARNING: expected 92 municipalities, "
            f"found {len(umbria)}."
        )


    # =====================================================
    # MUNICIPALITY CODES
    # =====================================================

    if "PRO_COM_T" in umbria.columns:

        umbria["codice_comune"] = (
            umbria["PRO_COM_T"]
            .astype(str)
            .str.zfill(6)
        )

    elif "PRO_COM" in umbria.columns:

        umbria["codice_comune"] = (
            umbria["PRO_COM"]
            .astype(int)
            .astype(str)
            .str.zfill(6)
        )

    else:

        raise ValueError(
            "Neither PRO_COM_T nor PRO_COM "
            "was found."
        )


    # =====================================================
    # CHECK PERUGIA / TERNI
    # =====================================================

    umbria["prefix"] = (
        umbria["codice_comune"].str[:3]
    )

    print("\nMunicipalities by ISTAT prefix:")

    print(
        umbria["prefix"]
        .value_counts()
        .sort_index()
    )


    # Expected:
    # 054 -> Perugia = 59
    # 055 -> Terni   = 33


    # =====================================================
    # SHOW SOME MUNICIPALITIES
    # =====================================================

    name_column = None

    for candidate in [
        "COMUNE",
        "DEN_COM",
        "COMUNE_A"
    ]:
        if candidate in umbria.columns:
            name_column = candidate
            break


    if name_column is not None:

        print("\nFirst municipalities:")

        print(
            umbria[
                [
                    "codice_comune",
                    name_column
                ]
            ]
            .sort_values("codice_comune")
            .head(15)
            .to_string(index=False)
        )


    # =====================================================
    # GEOMETRY CHECK
    # =====================================================

    invalid = (~umbria.geometry.is_valid).sum()
    missing = umbria.geometry.isna().sum()

    print("\nInvalid geometries:", invalid)
    print("Missing geometries:", missing)


    # =====================================================
    # SAVE ONLY UMBRIA
    # =====================================================

    output_file = (
        OUTPUT_DIR
        / "umbria_municipalities_2026.geojson"
    )

    umbria.to_file(
        output_file,
        driver="GeoJSON"
    )

    print(
        f"\nSaved Umbrian boundaries to:\n{output_file}"
    )


if __name__ == "__main__":
    main()