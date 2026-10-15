from pathlib import Path
import re
import pandas as pd


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()
DATASET = ROOT / "DATASET"
OUT = DATASET / "processed" / "umbria_population_2014_2026.csv"
PROVINCES = ["PERUGIA", "TERNI"]
PROVINCE_MAP = {"054": "Perugia", "055": "Terni"}


def read_historical_file(path):
    """Read one ISTAT historical municipal file and keep 2014-2018 totals."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()

    m = re.search(r"Comune:\s*(\d{6})\s*-\s*(.+)$", lines[0].replace('"', ""))
    if not m:
        raise ValueError(f"Impossibile leggere codice/nome da {Path(path).name}")

    code, municipality = m.group(1), m.group(2).strip()
    header_i = next(i for i, x in enumerate(lines) if x.startswith("Età/Anno;"))
    years = list(map(int, lines[header_i].split(";")[1:]))
    totals = list(map(int, next(
        x for x in lines[header_i + 1:] if x.startswith("Totale;")
    ).split(";")[1:]))

    population = dict(zip(years, totals))
    return pd.DataFrame({
        "codice_comune": code,
        "comune": municipality,
        "anno": list(range(2014, 2019)),
        "popolazione": [population[y] for y in range(2014, 2019)],
        "fonte": "ISTAT_ricostruzione",
    })


def read_posas_file(path):
    """Read one POSAS file and keep the municipal total (Età = 999)."""
    path = Path(path)
    m = re.search(r"POSAS_(\d{4})_", path.name)
    if not m:
        raise ValueError(f"Anno non riconosciuto: {path.name}")

    df = pd.read_csv(
        path, sep=";", skiprows=1, encoding="utf-8-sig",
        dtype=str, engine="python"
    )

    df = df[pd.to_numeric(df["Età"], errors="coerce").eq(999)][
        ["Codice comune", "Comune", "Totale"]
    ].rename(columns={
        "Codice comune": "codice_comune",
        "Comune": "comune",
        "Totale": "popolazione",
    })

    df["anno"] = int(m.group(1))
    df["popolazione"] = pd.to_numeric(df["popolazione"], errors="raise").astype(int)
    df["fonte"] = "ISTAT_POSAS"

    return df[["codice_comune", "comune", "anno", "popolazione", "fonte"]]


def build_panel():
    frames = []

    for province in PROVINCES:
        folder = DATASET / province
        historical = sorted(
            (folder / "2002-2019").glob("PopolazioneEta-SingolaArea-Comune_*.csv")
        )
        posas = sorted(folder.glob("POSAS_*.csv"))

        print(f"{province}: {len(historical)} file storici, {len(posas)} POSAS")
        frames += [read_historical_file(f) for f in historical]
        frames += [read_posas_file(f) for f in posas]

    panel = (
        pd.concat(frames, ignore_index=True)
        .sort_values(["codice_comune", "anno"])
        .reset_index(drop=True)
    )

    panel["provincia"] = panel["codice_comune"].str[:3].map(PROVINCE_MAP)
    panel["stima"] = panel["anno"].eq(2026)
    return panel


def check_panel(panel):
    n_mun = panel["codice_comune"].nunique()
    years = (panel["anno"].min(), panel["anno"].max())
    duplicates = panel.duplicated(["codice_comune", "anno"]).sum()
    missing = panel["popolazione"].isna().sum()
    expected_rows = 92 * 13

    print("\n" + "=" * 40)
    print("CONTROLLO DATASET")
    print("=" * 40)
    print(f"Comuni: {n_mun}")
    print(f"Anni: {years[0]}-{years[1]}")
    print(f"Righe: {len(panel)}")
    print(f"Duplicati comune-anno: {duplicates}")
    print(f"Popolazioni mancanti: {missing}")
    print("\nComuni per anno:")
    print(panel.groupby("anno")["codice_comune"].nunique().to_string())

    print("\nOK: trovati 92 comuni umbri." if n_mun == 92
          else f"\nATTENZIONE: trovati {n_mun} comuni, attesi 92.")
    print(f"OK: trovate {expected_rows} righe." if len(panel) == expected_rows
          else f"ATTENZIONE: trovate {len(panel)} righe, attese {expected_rows}.")


if __name__ == "__main__":
    panel = build_panel()
    check_panel(panel)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    panel.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"\nFile salvato in:\n{OUT}")
