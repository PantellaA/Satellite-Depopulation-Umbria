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
OUT = ROOT / "outputs" / "tables" / "check_2019_historical_vs_posas.csv"
PROVINCES = ["PERUGIA", "TERNI"]


def read_historical_2019(path):
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()

    m = re.search(r"Comune:\s*(\d{6})\s*-\s*(.+)$", lines[0].replace('"', ""))
    if not m:
        raise ValueError(f"Comune non riconosciuto: {Path(path).name}")

    header_i = next(i for i, x in enumerate(lines) if x.startswith("Età/Anno;"))
    years = list(map(int, lines[header_i].split(";")[1:]))
    totals = list(map(int, next(
        x for x in lines[header_i + 1:] if x.startswith("Totale;")
    ).split(";")[1:]))

    return {
        "codice_comune": m.group(1),
        "comune": m.group(2).strip(),
        "pop_2019_storico": dict(zip(years, totals))[2019],
    }


def read_posas_2019(path):
    df = pd.read_csv(
        path, sep=";", skiprows=1, encoding="utf-8-sig",
        dtype=str, engine="python"
    )

    df = df[pd.to_numeric(df["Età"], errors="coerce").eq(999)][
        ["Codice comune", "Comune", "Totale"]
    ].rename(columns={
        "Codice comune": "codice_comune",
        "Comune": "comune_posas",
        "Totale": "pop_2019_posas",
    })

    df["pop_2019_posas"] = pd.to_numeric(
        df["pop_2019_posas"], errors="raise"
    ).astype(int)

    return df


def build_check():
    historical, posas = [], []

    for province in PROVINCES:
        folder = DATASET / province

        historical += [
            read_historical_2019(f)
            for f in sorted(
                (folder / "2002-2019")
                .glob("PopolazioneEta-SingolaArea-Comune_*.csv")
            )
        ]

        posas_file = next(folder.glob("POSAS_2019_*.csv"))
        posas.append(read_posas_2019(posas_file))

    check = pd.DataFrame(historical).merge(
        pd.concat(posas, ignore_index=True),
        on="codice_comune",
        how="outer"
    )

    check["differenza"] = check["pop_2019_posas"] - check["pop_2019_storico"]
    check["differenza_assoluta"] = check["differenza"].abs()
    check["differenza_percentuale"] = (
        check["differenza"] / check["pop_2019_storico"] * 100
    )

    return check


def print_summary(check):
    print("\n" + "=" * 38)
    print("2019: RICOSTRUZIONE vs POSAS")
    print("=" * 38)
    print(f"Comuni confrontati: {len(check)}")
    print(f"Comuni perfettamente uguali: {(check['differenza'] == 0).sum()}")
    print(f"Comuni con differenze: {(check['differenza'] != 0).sum()}")
    print(f"Differenza assoluta media: {check['differenza_assoluta'].mean():.2f}")
    print(f"Differenza assoluta massima: {check['differenza_assoluta'].max()}")
    print(
        "Differenza percentuale media assoluta: "
        f"{check['differenza_percentuale'].abs().mean():.4f}%"
    )

    print("\n--- 15 differenze maggiori ---")
    cols = [
        "codice_comune", "comune", "pop_2019_storico",
        "pop_2019_posas", "differenza", "differenza_percentuale"
    ]
    print(
        check.sort_values("differenza_assoluta", ascending=False)
        .head(15)[cols]
        .to_string(index=False)
    )


if __name__ == "__main__":
    check = build_check()
    print_summary(check)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    check.to_csv(OUT, index=False, encoding="utf-8-sig")
    print(f"\nRisultato completo salvato in:\n{OUT}")
