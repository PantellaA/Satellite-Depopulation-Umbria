"""Build municipal age-structure indicators for Umbria from ISTAT data.

Sources (same raw files used by build_population_panel.py):
- historical intercensal reconstruction files (2002-2019), used for 2014-2018;
- POSAS files (population by single year of age on 1 January), used for 2019-2026.

Indicators (population on 1 January of year t):
- old_age_index      = 100 * Pop(65+) / Pop(0-14)    (ISTAT "indice di vecchiaia")
- share_65plus       = Pop(65+) / Pop(total)
- share_young_adults = Pop(20-39) / Pop(total)

The 2019 values are computed from both sources and compared as a consistency check.
"""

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
OUT = DATASET / "processed" / "umbria_age_structure_2014_2026.csv"
CHECK_OUT = ROOT / "outputs" / "tables" / "check_2019_age_structure_historical_vs_posas.csv"
PROVINCES = ["PERUGIA", "TERNI"]
HISTORICAL_YEARS = range(2014, 2020)


def age_groups(ages, counts):
    """Aggregate single-year-of-age counts into the groups used by the indicators."""
    s = pd.Series(counts, index=ages)
    return {
        "pop_0_14": int(s[(s.index >= 0) & (s.index <= 14)].sum()),
        "pop_20_39": int(s[(s.index >= 20) & (s.index <= 39)].sum()),
        "pop_65plus": int(s[s.index >= 65].sum()),
        "pop_total_age": int(s.sum()),
    }


def read_historical_file(path):
    """Read the 'Tutte le cittadinanze / Totale' age block of one historical file."""
    lines = Path(path).read_text(encoding="utf-8-sig").splitlines()

    m = re.search(r"Comune:\s*(\d{6})\s*-\s*(.+)$", lines[0].replace('"', ""))
    if not m:
        raise ValueError(f"Cannot read municipality code from {Path(path).name}")
    code = m.group(1)

    header_i = next(i for i, x in enumerate(lines) if x.startswith("Età/Anno;"))
    if lines[header_i + 1].strip() != "Età;Totale":
        raise ValueError(f"Unexpected first block in {Path(path).name}")

    years = list(map(int, lines[header_i].split(";")[1:]))
    rows = []
    for line in lines[header_i + 2:]:
        if line.startswith("Totale;"):
            total_row = list(map(int, line.split(";")[1:]))
            break
        parts = line.split(";")
        age = int(parts[0].split()[0])  # "100 e oltre" -> 100
        rows.append((age, list(map(int, parts[1:]))))

    ages = [a for a, _ in rows]
    records = []
    for j, year in enumerate(years):
        if year not in HISTORICAL_YEARS:
            continue
        groups = age_groups(ages, [vals[j] for _, vals in rows])
        if groups["pop_total_age"] != total_row[j]:
            raise ValueError(f"Age sum mismatch for {code} {year}")
        records.append({"codice_comune": code, "anno": year, **groups,
                        "fonte_eta": "ISTAT_ricostruzione"})
    return records


def read_posas_file(path):
    path = Path(path)
    year = int(re.search(r"POSAS_(\d{4})_", path.name).group(1))

    df = pd.read_csv(path, sep=";", skiprows=1, encoding="utf-8-sig",
                     dtype={"Codice comune": str})
    # Drop trailing note lines (e.g. the 2026 estimate file ends with a "Nota:" row).
    df = df[df["Codice comune"].astype(str).str.fullmatch(r"\d{6}")]
    df["Età"] = pd.to_numeric(df["Età"], errors="raise")
    df["Totale"] = pd.to_numeric(df["Totale"], errors="raise")

    records = []
    for code, d in df.groupby("Codice comune"):
        by_age = d[d["Età"] != 999]
        groups = age_groups(by_age["Età"].tolist(), by_age["Totale"].tolist())
        total = int(d.loc[d["Età"] == 999, "Totale"].iloc[0])
        if groups["pop_total_age"] != total:
            raise ValueError(f"Age sum mismatch for {code} {year}")
        records.append({"codice_comune": code, "anno": year, **groups,
                        "fonte_eta": "ISTAT_POSAS"})
    return records


def add_indicators(df):
    df = df.copy()
    df["old_age_index"] = 100 * df["pop_65plus"] / df["pop_0_14"]
    df["share_65plus"] = df["pop_65plus"] / df["pop_total_age"]
    df["share_young_adults"] = df["pop_20_39"] / df["pop_total_age"]
    return df


def main():
    historical, posas = [], []
    for province in PROVINCES:
        folder = DATASET / province
        for f in sorted((folder / "2002-2019").glob("PopolazioneEta-SingolaArea-Comune_*.csv")):
            historical += read_historical_file(f)
        for f in sorted(folder.glob("POSAS_*.csv")):
            posas += read_posas_file(f)

    historical = add_indicators(pd.DataFrame(historical))
    posas = add_indicators(pd.DataFrame(posas))

    # 2019 consistency check between the two sources.
    cols = ["pop_0_14", "pop_20_39", "pop_65plus", "pop_total_age"]
    check = historical[historical["anno"] == 2019].merge(
        posas[posas["anno"] == 2019], on=["codice_comune", "anno"],
        suffixes=("_historical", "_posas"),
    )
    for c in cols:
        check[f"diff_{c}"] = check[f"{c}_posas"] - check[f"{c}_historical"]
    CHECK_OUT.parent.mkdir(parents=True, exist_ok=True)
    check.to_csv(CHECK_OUT, index=False, encoding="utf-8-sig")

    panel = pd.concat(
        [historical[historical["anno"] <= 2018], posas],
        ignore_index=True,
    ).sort_values(["codice_comune", "anno"]).reset_index(drop=True)

    if panel["pop_0_14"].eq(0).any():
        raise ValueError("Zero children in at least one municipality-year.")

    # Must agree with the existing population panel.
    pop = pd.read_csv(DATASET / "processed" / "umbria_population_2014_2026.csv",
                      dtype={"codice_comune": str})
    merged = panel.merge(pop[["codice_comune", "anno", "popolazione"]],
                         on=["codice_comune", "anno"], how="outer", validate="1:1")
    mismatch = (merged["pop_total_age"] != merged["popolazione"]).sum()

    panel.to_csv(OUT, index=False, encoding="utf-8-sig")

    print("=" * 40)
    print("AGE-STRUCTURE INDICATORS")
    print("=" * 40)
    print("Rows:", len(panel), "| municipalities:", panel["codice_comune"].nunique(),
          "| years:", panel["anno"].min(), "-", panel["anno"].max())
    print("Duplicates:", panel.duplicated(["codice_comune", "anno"]).sum())
    print("Mismatches with population panel:", mismatch)
    print("\n2019 historical vs POSAS, max |difference| by age group:")
    for c in cols:
        print(f"  {c}: {check[f'diff_{c}'].abs().max()}")
    print("\nSummary:")
    print(panel[["old_age_index", "share_65plus", "share_young_adults"]]
          .describe().round(3).to_string())
    print("\nSaved:", OUT)


if __name__ == "__main__":
    main()
