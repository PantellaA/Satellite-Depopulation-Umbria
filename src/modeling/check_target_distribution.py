from pathlib import Path
import pandas as pd


# =========================================================
# PROJECT ROOT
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

INPUT_FILE = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
    / "modeling_base_2017_2024.csv"
)


# =========================================================
# MAIN
# =========================================================

def main():

    df = pd.read_csv(
        INPUT_FILE,
        dtype={"codice_comune": str}
    )

    df["codice_comune"] = (
        df["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )

    # =====================================================
    # TARGET DISTRIBUTION BY YEAR
    # =====================================================

    print()
    print("======================================")
    print("TARGET DISTRIBUTION BY YEAR")
    print("======================================")

    summary = (
        df.groupby("anno")["target_pct_change_2y"]
        .agg(
            count="count",
            mean="mean",
            median="median",
            std="std",
            min="min",
            max="max"
        )
        .round(3)
    )

    print(summary)


    # =====================================================
    # LARGEST DECLINES
    # =====================================================

    columns = [
        "codice_comune",
        "comune",
        "anno",
        "target_year",
        "popolazione",
        "pop_t_plus_2",
        "target_pct_change_2y",
        "sample_type"
    ]

    print()
    print("======================================")
    print("15 LARGEST POPULATION DECLINES")
    print("======================================")

    print(
        df.sort_values(
            "target_pct_change_2y"
        )[columns]
        .head(15)
        .round(3)
        .to_string(index=False)
    )


    # =====================================================
    # LARGEST INCREASES
    # =====================================================

    print()
    print("======================================")
    print("15 LARGEST POPULATION INCREASES")
    print("======================================")

    print(
        df.sort_values(
            "target_pct_change_2y",
            ascending=False
        )[columns]
        .head(15)
        .round(3)
        .to_string(index=False)
    )


    # =====================================================
    # EXTREME TARGETS
    # =====================================================

    print()
    print("======================================")
    print("EXTREME TARGETS")
    print("======================================")

    extreme = df[
        df["target_pct_change_2y"].abs() >= 5
    ].copy()

    print(
        "Observations with |2-year change| >= 5%:",
        len(extreme)
    )

    print(
        "Percentage of dataset:",
        round(
            100 * len(extreme) / len(df),
            2
        ),
        "%"
    )


    # =====================================================
    # EXTREMES AND MUNICIPALITY SIZE
    # =====================================================

    print()
    print("======================================")
    print("EXTREME TARGETS - POPULATION SIZE")
    print("======================================")

    if len(extreme) > 0:

        print(
            extreme["popolazione"]
            .describe()
            .round(2)
        )


    # =====================================================
    # CORE VS PROVISIONAL
    # =====================================================

    print()
    print("======================================")
    print("CORE VS PROVISIONAL")
    print("======================================")

    print(
        df.groupby("sample_type")[
            "target_pct_change_2y"
        ]
        .describe()
        .round(3)
    )


if __name__ == "__main__":
    main()