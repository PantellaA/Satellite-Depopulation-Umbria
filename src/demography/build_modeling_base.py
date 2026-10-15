from pathlib import Path
import numpy as np
import pandas as pd


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()
INPUT = ROOT / "DATASET" / "processed" / "umbria_population_2014_2026.csv"
OUTPUT = ROOT / "DATASET" / "processed" / "modeling_base_2017_2024.csv"


def build_modeling_base():
    df = pd.read_csv(INPUT, dtype={"codice_comune": str})
    df["codice_comune"] = df["codice_comune"].str.zfill(6)
    df["anno"] = df["anno"].astype(int)
    df["popolazione"] = pd.to_numeric(df["popolazione"], errors="raise")
    df = df.sort_values(["codice_comune", "anno"]).reset_index(drop=True)

    if df.duplicated(["codice_comune", "anno"]).any():
        raise ValueError("Duplicate municipality-year observations found.")
    if df["popolazione"].isna().any():
        raise ValueError("Missing population values found.")
    if (df["popolazione"] <= 0).any():
        raise ValueError("Population must be strictly positive.")

    df["log_pop"] = np.log(df["popolazione"])
    g = df.groupby("codice_comune", group_keys=False)

    # Past demographic information available at origin t
    df["pop_lag1"] = g["popolazione"].shift(1)
    df["pop_lag2"] = g["popolazione"].shift(2)
    df["growth_log_past_1y"] = df["log_pop"] - g["log_pop"].shift(1)
    df["growth_log_past_2y"] = df["log_pop"] - g["log_pop"].shift(2)

    # Future two-year outcome
    df["pop_t_plus_2"] = g["popolazione"].shift(-2)
    df["target_log_growth_2y"] = np.log(df["pop_t_plus_2"]) - df["log_pop"]
    df["target_pct_change_2y"] = (df["pop_t_plus_2"] / df["popolazione"] - 1) * 100
    df["target_log_growth_annualized"] = df["target_log_growth_2y"] / 2
    df["target_year"] = df["anno"] + 2

    model = df[df["anno"].between(2017, 2024)].copy()
    model["sample_type"] = np.where(
        model["anno"] <= 2023,
        "core",
        "provisional_2026_target"
    )
    model["target_is_estimated"] = model["target_year"].eq(2026)

    cols = [
        "codice_comune", "comune", "provincia", "anno",
        "popolazione", "log_pop", "pop_lag1", "pop_lag2",
        "growth_log_past_1y", "growth_log_past_2y",
        "target_year", "pop_t_plus_2",
        "target_log_growth_2y", "target_pct_change_2y",
        "target_log_growth_annualized",
        "sample_type", "target_is_estimated",
    ]
    return model[[c for c in cols if c in model.columns]]


def check_modeling_base(model):
    required = [
        "log_pop",
        "growth_log_past_1y",
        "growth_log_past_2y",
        "target_log_growth_2y",
        "target_pct_change_2y",
    ]
    missing = model[required].isna().sum()
    core = model[model["sample_type"].eq("core")]

    print("=" * 42)
    print("FINAL MODELING BASE CHECK")
    print("=" * 42)
    print(f"Rows: {len(model)} (expected {92 * 8})")
    print(f"Municipalities: {model['codice_comune'].nunique()}")
    print(f"Years: {model['anno'].min()}-{model['anno'].max()}")
    print("\nRows per year:")
    print(model.groupby("anno").size().to_string())

    print("\nSample type:")
    print(model["sample_type"].value_counts().to_string())

    print("\nMissing values in required variables:")
    print(missing.to_string())
    if missing.any():
        raise ValueError("Missing values found in modeling variables.")

    print("\n" + "=" * 42)
    print("TARGET SUMMARY (%)")
    print("=" * 42)
    print(model["target_pct_change_2y"].describe().round(3).to_string())

    print("\n" + "=" * 42)
    print("CORE SAMPLE")
    print("=" * 42)
    print(f"Rows: {len(core)} (expected {92 * 7})")
    print(f"Years: {core['anno'].min()}-{core['anno'].max()}")


if __name__ == "__main__":
    model = build_modeling_base()
    check_modeling_base(model)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    model.to_csv(OUTPUT, index=False, encoding="utf-8-sig")
    print(f"\nSaved:\n{OUTPUT}")
