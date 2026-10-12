from pathlib import Path
import pandas as pd
import re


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

DATASET_DIR = PROJECT_DIR / "DATASET"
OUTPUT_DIR = DATASET_DIR / "processed"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PROVINCES = ["PERUGIA", "TERNI"]


# =========================================================
# 1. LETTURA FILE STORICI 2002-2019
#    Per noi servono solo 2014-2018
# =========================================================

def read_historical_file(file_path):

    file_path = Path(file_path)

    lines = file_path.read_text(
        encoding="utf-8-sig"
    ).splitlines()

    # ---- codice e nome comune dalla prima riga
    first_line = lines[0].replace('"', '')

    match = re.search(
        r"Comune:\s*(\d{6})\s*-\s*(.+)$",
        first_line
    )

    if match is None:
        raise ValueError(
            f"Impossibile leggere codice/nome da {file_path.name}"
        )

    codice_comune = match.group(1)
    comune = match.group(2).strip()

    # ---- trova la prima intestazione Età/Anno
    header_idx = next(
        i for i, line in enumerate(lines)
        if line.startswith("Età/Anno;")
    )

    header = lines[header_idx].split(";")

    years = [int(x) for x in header[1:]]

    # ---- prima riga Totale = Tutte le cittadinanze
    total_line = next(
        line for line in lines[header_idx + 1:]
        if line.startswith("Totale;")
    )

    populations = [
        int(x)
        for x in total_line.split(";")[1:]
    ]

    population_by_year = dict(
        zip(years, populations)
    )

    rows = []

    for year in range(2014, 2019):

        rows.append({
            "codice_comune": codice_comune,
            "comune": comune,
            "anno": year,
            "popolazione": population_by_year[year],
            "fonte": "ISTAT_ricostruzione"
        })

    return pd.DataFrame(rows)


# =========================================================
# 2. LETTURA FILE POSAS 2019-2026
# =========================================================

def read_posas_file(file_path):

    file_path = Path(file_path)

    match = re.search(
        r"POSAS_(\d{4})_",
        file_path.name
    )

    if match is None:
        raise ValueError(
            f"Anno non riconosciuto: {file_path.name}"
        )

    year = int(match.group(1))

    df = pd.read_csv(
        file_path,
        sep=";",
        skiprows=1,
        encoding="utf-8-sig",
        dtype=str,
        engine="python"
    )

    # 2026 contiene anche una nota finale:
    # trasformiamo Età non numeriche in NaN
    df["eta_num"] = pd.to_numeric(
        df["Età"],
        errors="coerce"
    )

    # ISTAT: Età 999 = totale popolazione del comune
    df = df[
        df["eta_num"] == 999
    ].copy()

    df = df[
        [
            "Codice comune",
            "Comune",
            "Totale"
        ]
    ]

    df = df.rename(
        columns={
            "Codice comune": "codice_comune",
            "Comune": "comune",
            "Totale": "popolazione"
        }
    )

    df["anno"] = year

    df["popolazione"] = pd.to_numeric(
        df["popolazione"],
        errors="raise"
    ).astype(int)

    df["fonte"] = "ISTAT_POSAS"

    return df[
        [
            "codice_comune",
            "comune",
            "anno",
            "popolazione",
            "fonte"
        ]
    ]


# =========================================================
# 3. LEGGE TUTTI I FILE
# =========================================================

all_frames = []

for province in PROVINCES:

    province_dir = DATASET_DIR / province

    print(f"\n--- {province} ---")

    # -------------------------
    # Storico 2014-2018
    # -------------------------

    historical_dir = (
        province_dir / "2002-2019"
    )

    historical_files = sorted(
        historical_dir.glob(
            "PopolazioneEta-SingolaArea-Comune_*.csv"
        )
    )

    print(
        f"File storici trovati: {len(historical_files)}"
    )

    for file in historical_files:

        df_hist = read_historical_file(file)

        all_frames.append(df_hist)

    # -------------------------
    # POSAS 2019-2026
    # -------------------------

    posas_files = sorted(
        province_dir.glob("POSAS_*.csv")
    )

    print(
        f"File POSAS trovati: {len(posas_files)}"
    )

    for file in posas_files:

        df_posas = read_posas_file(file)

        all_frames.append(df_posas)


# =========================================================
# 4. UNIONE
# =========================================================

panel = pd.concat(
    all_frames,
    ignore_index=True
)

panel = panel.sort_values(
    ["codice_comune", "anno"]
).reset_index(drop=True)


# =========================================================
# 5. PROVINCIA
# =========================================================

panel["provincia"] = (
    panel["codice_comune"]
    .str[:3]
    .map({
        "054": "Perugia",
        "055": "Terni"
    })
)


# =========================================================
# 6. FLAG 2026
# =========================================================

# Il file 2026 è indicato da ISTAT come stima
panel["stima"] = panel["anno"] == 2026


# =========================================================
# 7. CONTROLLI
# =========================================================

print("\n============================")
print("CONTROLLO DATASET")
print("============================")

print("\nNumero comuni:")
print(
    panel["codice_comune"].nunique()
)

print("\nIntervallo anni:")
print(
    panel["anno"].min(),
    "-",
    panel["anno"].max()
)

print("\nComuni per anno:")

print(
    panel.groupby("anno")[
        "codice_comune"
    ].nunique()
)

duplicates = panel.duplicated(
    subset=[
        "codice_comune",
        "anno"
    ]
).sum()

print(
    "\nDuplicati comune-anno:",
    duplicates
)

print(
    "\nPopolazioni mancanti:",
    panel["popolazione"].isna().sum()
)

print(
    "\nNumero righe:",
    len(panel)
)


# =========================================================
# 8. CONTROLLO ATTESO
# =========================================================

EXPECTED_MUNICIPALITIES = 92
EXPECTED_YEARS = 13
EXPECTED_ROWS = (
    EXPECTED_MUNICIPALITIES
    * EXPECTED_YEARS
)

if (
    panel["codice_comune"].nunique()
    == EXPECTED_MUNICIPALITIES
):

    print(
        "\nOK: trovati 92 comuni umbri."
    )

else:

    print(
        "\nATTENZIONE: numero comuni diverso da 92."
    )


if len(panel) == EXPECTED_ROWS:

    print(
        f"OK: trovate {EXPECTED_ROWS} righe."
    )

else:

    print(
        f"ATTENZIONE: attese "
        f"{EXPECTED_ROWS} righe, "
        f"trovate {len(panel)}."
    )


# =========================================================
# 9. SALVATAGGIO
# =========================================================

output_file = (
    OUTPUT_DIR
    / "umbria_population_2014_2026.csv"
)

panel.to_csv(
    output_file,
    index=False,
    encoding="utf-8-sig"
)

print(
    "\nFile salvato in:"
)

print(output_file)