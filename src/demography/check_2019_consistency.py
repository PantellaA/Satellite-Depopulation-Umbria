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
OUTPUT_DIR = PROJECT_DIR / "outputs" / "tables"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

PROVINCES = ["PERUGIA", "TERNI"]


# =========================================================
# HISTORICAL 2019
# =========================================================

def read_historical_2019(file_path):

    file_path = Path(file_path)

    lines = file_path.read_text(
        encoding="utf-8-sig"
    ).splitlines()

    # Comune
    first_line = lines[0].replace('"', '')

    match = re.search(
        r"Comune:\s*(\d{6})\s*-\s*(.+)$",
        first_line
    )

    if match is None:
        raise ValueError(
            f"Comune non riconosciuto: {file_path.name}"
        )

    codice_comune = match.group(1)
    comune = match.group(2).strip()

    # Prima tabella = Tutte le cittadinanze
    header_idx = next(
        i for i, line in enumerate(lines)
        if line.startswith("Età/Anno;")
    )

    header = lines[header_idx].split(";")
    years = [int(x) for x in header[1:]]

    total_line = next(
        line for line in lines[header_idx + 1:]
        if line.startswith("Totale;")
    )

    totals = [
        int(x)
        for x in total_line.split(";")[1:]
    ]

    population_by_year = dict(
        zip(years, totals)
    )

    return {
        "codice_comune": codice_comune,
        "comune": comune,
        "pop_2019_storico": population_by_year[2019]
    }


# =========================================================
# POSAS 2019
# =========================================================

def read_posas_2019(file_path):

    df = pd.read_csv(
        file_path,
        sep=";",
        skiprows=1,
        encoding="utf-8-sig",
        dtype=str,
        engine="python"
    )

    df["eta_num"] = pd.to_numeric(
        df["Età"],
        errors="coerce"
    )

    # 999 = totale comunale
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
            "Comune": "comune_posas",
            "Totale": "pop_2019_posas"
        }
    )

    df["pop_2019_posas"] = pd.to_numeric(
        df["pop_2019_posas"],
        errors="raise"
    ).astype(int)

    return df


# =========================================================
# READ ALL
# =========================================================

historical_rows = []
posas_frames = []

for province in PROVINCES:

    province_dir = DATASET_DIR / province
    historical_dir = province_dir / "2002-2019"

    # -------------------------
    # Historical
    # -------------------------

    historical_files = sorted(
        historical_dir.glob(
            "PopolazioneEta-SingolaArea-Comune_*.csv"
        )
    )

    for file in historical_files:

        historical_rows.append(
            read_historical_2019(file)
        )

    # -------------------------
    # POSAS 2019
    # -------------------------

    posas_file = next(
        province_dir.glob(
            "POSAS_2019_*.csv"
        )
    )

    posas_frames.append(
        read_posas_2019(posas_file)
    )


historical = pd.DataFrame(
    historical_rows
)

posas = pd.concat(
    posas_frames,
    ignore_index=True
)


# =========================================================
# MERGE
# =========================================================

check = historical.merge(
    posas,
    on="codice_comune",
    how="outer"
)


# =========================================================
# DIFFERENCES
# =========================================================

check["differenza"] = (
    check["pop_2019_posas"]
    - check["pop_2019_storico"]
)

check["differenza_assoluta"] = (
    check["differenza"].abs()
)

check["differenza_percentuale"] = (
    check["differenza"]
    / check["pop_2019_storico"]
    * 100
)


# =========================================================
# SUMMARY
# =========================================================

print("\n======================================")
print("2019: RICOSTRUZIONE vs POSAS")
print("======================================")

print(
    "\nComuni confrontati:",
    len(check)
)

print(
    "Comuni perfettamente uguali:",
    (check["differenza"] == 0).sum()
)

print(
    "Comuni con differenze:",
    (check["differenza"] != 0).sum()
)

print(
    "\nDifferenza assoluta media:",
    round(
        check["differenza_assoluta"].mean(),
        2
    )
)

print(
    "Differenza assoluta massima:",
    check["differenza_assoluta"].max()
)

print(
    "Differenza percentuale media assoluta:",
    round(
        check["differenza_percentuale"]
        .abs()
        .mean(),
        4
    ),
    "%"
)


# =========================================================
# TOP DIFFERENCES
# =========================================================

print("\n--- 15 differenze maggiori ---")

top = (
    check.sort_values(
        "differenza_assoluta",
        ascending=False
    )
    .head(15)
)

print(
    top[
        [
            "codice_comune",
            "comune",
            "pop_2019_storico",
            "pop_2019_posas",
            "differenza",
            "differenza_percentuale"
        ]
    ].to_string(index=False)
)


# =========================================================
# SAVE
# =========================================================

output_file = (
    OUTPUT_DIR
    / "check_2019_historical_vs_posas.csv"
)

check.to_csv(
    output_file,
    index=False,
    encoding="utf-8-sig"
)

print(
    f"\nRisultato completo salvato in:\n{output_file}"
)