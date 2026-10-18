from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    balanced_accuracy_score,
    confusion_matrix,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


TARGET = "target_log_growth_2y"

DEMOGRAPHIC = [
    "log_pop",
    "growth_log_past_1y",
    "growth_log_past_2y",
]

EO = [
    "s2_ndvi_summer_mean_lag1",
    "s1_vh_annual_mean_lag1",
    "viirs_rad_annual_weighted_mean_lag1",
]

MODELS = {
    "M0": DEMOGRAPHIC,
    "M1": DEMOGRAPHIC + EO,
}

TEST_YEARS = [2020, 2021, 2022, 2023]


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()
INPUT = ROOT / "DATASET" / "processed" / "modeling_dataset_lagged_eo.csv"
TABLES = ROOT / "outputs" / "tables"
FIGURES = ROOT / "outputs" / "figures"


def build_model():
    return Pipeline([
        ("scaler", StandardScaler()),
        ("logistic", LogisticRegression(max_iter=2000)),
    ])


def metrics(y_true, prob, pred):
    tn, fp, fn, tp = confusion_matrix(
        y_true,
        pred,
        labels=[0, 1],
    ).ravel()

    return {
        "auc": roc_auc_score(y_true, prob),
        "balanced_accuracy": balanced_accuracy_score(y_true, pred),
        "sensitivity": recall_score(y_true, pred),
        "specificity": tn / (tn + fp) if tn + fp else np.nan,
    }


def main():
    TABLES.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(
        INPUT,
        dtype={"codice_comune": str},
    )

    df["codice_comune"] = (
        df["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )

    core = df[
        df["sample_type"] == "core"
    ].copy()

    core["decline_target"] = (
        core[TARGET] < 0
    ).astype(int)

    required = (
        MODELS["M1"]
        + [
            "decline_target",
            "anno",
            "target_year",
        ]
    )

    missing = core[required].isna().sum()

    if missing.sum():
        raise ValueError(
            f"Missing modeling values:\n"
            f"{missing[missing > 0]}"
        )

    print("=" * 42)
    print("LOGISTIC REGRESSION CLASSIFICATION")
    print("=" * 42)
    print("Observations:", len(core))
    print(
        "Municipalities:",
        core["codice_comune"].nunique(),
    )
    print(
        f"Decline rate: "
        f"{core['decline_target'].mean():.3f}"
    )

    performance = []
    predictions = []
    coefficients = []

    for year in TEST_YEARS:
        train = core[
            core["target_year"] <= year
        ].copy()

        test = core[
            core["anno"] == year
        ].copy()

        if train.empty or len(test) != 92:
            raise ValueError(
                f"Invalid train/test sample for {year}."
            )

        if train["target_year"].max() > year:
            raise ValueError(
                "Temporal leakage detected."
            )

        y_train = train["decline_target"]
        y_test = test["decline_target"]

        if (
            y_train.nunique() != 2
            or y_test.nunique() != 2
        ):
            raise ValueError(
                f"Both classes are required in year {year}."
            )

        year_results = {}

        for name, features in MODELS.items():
            model = build_model()

            model.fit(
                train[features],
                y_train,
            )

            prob = model.predict_proba(
                test[features]
            )[:, 1]

            pred = (
                prob >= 0.5
            ).astype(int)

            result = metrics(
                y_test,
                prob,
                pred,
            )

            year_results[name] = (
                result,
                prob,
                pred,
            )

            for feature, coef in zip(
                features,
                model.named_steps["logistic"].coef_[0],
            ):
                coefficients.append({
                    "test_year": year,
                    "model": name,
                    "feature": feature,
                    "standardized_coefficient": coef,
                })

        m0, prob0, pred0 = year_results["M0"]
        m1, prob1, pred1 = year_results["M1"]

        performance.append({
            "test_year": year,
            "n_train": len(train),
            "n_test": len(test),
            "train_decline_rate": y_train.mean(),
            "test_decline_rate": y_test.mean(),
            **{
                f"m0_{k}": v
                for k, v in m0.items()
            },
            **{
                f"m1_{k}": v
                for k, v in m1.items()
            },
            "auc_improvement":
                m1["auc"] - m0["auc"],
        })

        for (
            (_, row),
            actual,
            p0,
            p1,
            c0,
            c1,
        ) in zip(
            test.iterrows(),
            y_test,
            prob0,
            prob1,
            pred0,
            pred1,
        ):
            predictions.append({
                "codice_comune":
                    row["codice_comune"],
                "comune":
                    row["comune"],
                "test_year":
                    year,
                "target_year":
                    row["target_year"],
                "actual_decline":
                    actual,
                "probability_m0":
                    p0,
                "probability_m1":
                    p1,
                "prediction_m0":
                    c0,
                "prediction_m1":
                    c1,
            })

        print(f"\n{year}")
        print(
            f"M0 AUC: {m0['auc']:.4f} | "
            f"M1 AUC: {m1['auc']:.4f} | "
            f"Improvement: "
            f"{m1['auc'] - m0['auc']:+.4f}"
        )

    performance = pd.DataFrame(
        performance
    )

    predictions = pd.DataFrame(
        predictions
    )

    coefficients = pd.DataFrame(
        coefficients
    )

    actual = predictions[
        "actual_decline"
    ]

    overall = {}

    for name in ["m0", "m1"]:
        overall[name] = metrics(
            actual,
            predictions[
                f"probability_{name}"
            ],
            predictions[
                f"prediction_{name}"
            ],
        )

    m0 = overall["m0"]
    m1 = overall["m1"]

    performance.loc[len(performance)] = {
        "test_year": "overall",
        "n_train": np.nan,
        "n_test": len(predictions),
        "train_decline_rate": np.nan,
        "test_decline_rate":
            actual.mean(),
        **{
            f"m0_{k}": v
            for k, v in m0.items()
        },
        **{
            f"m1_{k}": v
            for k, v in m1.items()
        },
        "auc_improvement":
            m1["auc"] - m0["auc"],
    }

    print("\n" + "=" * 42)
    print("OVERALL OUT-OF-SAMPLE CLASSIFICATION")
    print("=" * 42)

    for name, result in [
        ("M0", m0),
        ("M1", m1),
    ]:
        print(f"\n{name}")

        for metric, value in result.items():
            print(
                f"{metric:18s}: "
                f"{value:.4f}"
            )

    print(
        f"\nAUC improvement: "
        f"{m1['auc'] - m0['auc']:+.4f}"
    )

    yearly = performance[
        performance["test_year"] != "overall"
    ]

    x = np.arange(
        len(yearly)
    )

    width = 0.35

    plt.figure(
        figsize=(9, 5)
    )

    plt.bar(
        x - width / 2,
        yearly["m0_auc"],
        width,
        label="M0: demographic",
    )

    plt.bar(
        x + width / 2,
        yearly["m1_auc"],
        width,
        label="M1: demographic + EO",
    )

    plt.axhline(
        0.5,
        linestyle="--",
        linewidth=1,
        label="Random discrimination (AUC = 0.5)",
    )

    plt.xticks(
        x,
        yearly["test_year"],
    )

    plt.xlabel(
        "Prediction origin year"
    )

    plt.ylabel(
        "ROC-AUC"
    )

    plt.title(
        "Logistic regression classification by year"
    )

    plt.legend()
    plt.tight_layout()

    plt.savefig(
        FIGURES
        / "logistic_auc_by_year.png",
        dpi=300,
    )

    plt.close()

    performance.to_csv(
        TABLES
        / "logistic_classification_temporal_validation.csv",
        index=False,
        encoding="utf-8-sig",
    )

    predictions.to_csv(
        TABLES
        / "logistic_classification_predictions.csv",
        index=False,
        encoding="utf-8-sig",
    )

    coefficients.to_csv(
        TABLES
        / "logistic_classification_coefficients.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print(
        "\nResults saved in:",
        TABLES,
    )

    print(
        "Figure saved in:",
        FIGURES,
    )


if __name__ == "__main__":
    main()