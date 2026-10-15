from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sklearn.linear_model import LinearRegression
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


TARGET = "target_log_growth_2y"

DEMOGRAPHIC_FEATURES = [
    "log_pop",
    "growth_log_past_1y",
    "growth_log_past_2y",
]

SATELLITE_FEATURES = [
    "s2_ndvi_summer_mean_lag1",
    "s1_vh_annual_mean_lag1",
    "viirs_rad_annual_weighted_mean_lag1",
]

M0_FEATURES = DEMOGRAPHIC_FEATURES
M1_FEATURES = DEMOGRAPHIC_FEATURES + SATELLITE_FEATURES

TEST_YEARS = [2020, 2021, 2022, 2023]


def find_project_root():
    for p in [Path(__file__).resolve().parent, *Path(__file__).resolve().parents]:
        if (p / "src").exists() and (p / "requirements.txt").exists():
            return p
    raise RuntimeError("Project root not found.")


ROOT = find_project_root()

INPUT_FILE = (
    ROOT / "DATASET" / "processed"
    / "modeling_dataset_lagged_eo.csv"
)

TABLE_DIR = ROOT / "outputs" / "tables"
FIGURE_DIR = ROOT / "outputs" / "figures"


def build_model():
    return Pipeline([
        ("scaler", StandardScaler()),
        ("regression", LinearRegression()),
    ])


def calculate_metrics(y_true, y_pred):
    return {
        "mae": mean_absolute_error(y_true, y_pred),
        "rmse": np.sqrt(mean_squared_error(y_true, y_pred)),
        "r2": r2_score(y_true, y_pred),
    }


def main():
    TABLE_DIR.mkdir(parents=True, exist_ok=True)
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(
        INPUT_FILE,
        dtype={"codice_comune": str},
    )

    df["codice_comune"] = (
        df["codice_comune"].astype(str).str.zfill(6)
    )

    core = df[df["sample_type"] == "core"].copy()

    print("=" * 38)
    print("TEMPORAL MODEL COMPARISON")
    print("=" * 38)
    print("Core observations:", len(core))
    print("Municipalities:", core["codice_comune"].nunique())
    print(
        "Prediction origins:",
        core["anno"].min(),
        "-",
        core["anno"].max(),
    )

    required_columns = (
        M1_FEATURES
        + [TARGET, "anno", "target_year"]
    )

    missing = core[required_columns].isna().sum()

    if missing.sum() != 0:
        print(missing[missing > 0])
        raise ValueError(
            "Missing values detected in modeling variables."
        )

    performance_rows = []
    prediction_rows = []
    coefficient_rows = []

    for test_year in TEST_YEARS:
        print("\n" + "=" * 38)
        print(f"TEST YEAR: {test_year}")
        print("=" * 38)

        # Only outcomes already observable at the test date.
        train = core[
            core["target_year"] <= test_year
        ].copy()

        test = core[
            core["anno"] == test_year
        ].copy()

        if train.empty:
            raise ValueError(
                f"No training observations available for {test_year}."
            )

        if len(test) != 92:
            raise ValueError(
                f"Expected 92 test observations for {test_year}, "
                f"found {len(test)}."
            )

        max_train_target_year = train["target_year"].max()

        if max_train_target_year > test_year:
            raise ValueError("Temporal leakage detected.")

        print("Training observations:", len(train))
        print(
            "Training origin years:",
            train["anno"].min(),
            "-",
            train["anno"].max(),
        )
        print(
            "Latest target year in training:",
            max_train_target_year,
        )
        print("Test observations:", len(test))

        y_train = train[TARGET]
        y_test = test[TARGET]

        model_0 = build_model()
        model_0.fit(
            train[M0_FEATURES],
            y_train,
        )
        pred_0 = model_0.predict(
            test[M0_FEATURES]
        )
        metrics_0 = calculate_metrics(
            y_test,
            pred_0,
        )

        model_1 = build_model()
        model_1.fit(
            train[M1_FEATURES],
            y_train,
        )
        pred_1 = model_1.predict(
            test[M1_FEATURES]
        )
        metrics_1 = calculate_metrics(
            y_test,
            pred_1,
        )

        mae_improvement = (
            (metrics_0["mae"] - metrics_1["mae"])
            / metrics_0["mae"]
            * 100
        )

        rmse_improvement = (
            (metrics_0["rmse"] - metrics_1["rmse"])
            / metrics_0["rmse"]
            * 100
        )

        print("\nM0 - Demographic only")
        print(f"MAE : {metrics_0['mae']:.6f}")
        print(f"RMSE: {metrics_0['rmse']:.6f}")
        print(f"R2  : {metrics_0['r2']:.4f}")

        print("\nM1 - Demographic + satellite")
        print(f"MAE : {metrics_1['mae']:.6f}")
        print(f"RMSE: {metrics_1['rmse']:.6f}")
        print(f"R2  : {metrics_1['r2']:.4f}")

        print(f"\nMAE improvement: {mae_improvement:.2f}%")
        print(f"RMSE improvement: {rmse_improvement:.2f}%")

        performance_rows.append({
            "test_year": test_year,
            "n_train": len(train),
            "n_test": len(test),
            "train_origin_min": train["anno"].min(),
            "train_origin_max": train["anno"].max(),
            "max_train_target_year": max_train_target_year,
            "m0_mae": metrics_0["mae"],
            "m1_mae": metrics_1["mae"],
            "mae_improvement_pct": mae_improvement,
            "m0_rmse": metrics_0["rmse"],
            "m1_rmse": metrics_1["rmse"],
            "rmse_improvement_pct": rmse_improvement,
            "m0_r2": metrics_0["r2"],
            "m1_r2": metrics_1["r2"],
        })

        for (_, row), actual, p0, p1 in zip(
            test.iterrows(),
            y_test,
            pred_0,
            pred_1,
        ):
            prediction_rows.append({
                "codice_comune": row["codice_comune"],
                "comune": row["comune"],
                "test_year": test_year,
                "target_year": row["target_year"],
                "actual": actual,
                "prediction_m0": p0,
                "prediction_m1": p1,
                "absolute_error_m0": abs(actual - p0),
                "absolute_error_m1": abs(actual - p1),
            })

        for feature, coefficient in zip(
            M0_FEATURES,
            model_0.named_steps["regression"].coef_,
        ):
            coefficient_rows.append({
                "test_year": test_year,
                "model": "M0",
                "feature": feature,
                "standardized_coefficient": coefficient,
            })

        for feature, coefficient in zip(
            M1_FEATURES,
            model_1.named_steps["regression"].coef_,
        ):
            coefficient_rows.append({
                "test_year": test_year,
                "model": "M1",
                "feature": feature,
                "standardized_coefficient": coefficient,
            })

    performance = pd.DataFrame(performance_rows)
    predictions = pd.DataFrame(prediction_rows)
    coefficients = pd.DataFrame(coefficient_rows)

    actual = predictions["actual"]
    pred_m0 = predictions["prediction_m0"]
    pred_m1 = predictions["prediction_m1"]

    overall_m0 = calculate_metrics(actual, pred_m0)
    overall_m1 = calculate_metrics(actual, pred_m1)

    overall_mae_improvement = (
        (overall_m0["mae"] - overall_m1["mae"])
        / overall_m0["mae"]
        * 100
    )

    overall_rmse_improvement = (
        (overall_m0["rmse"] - overall_m1["rmse"])
        / overall_m0["rmse"]
        * 100
    )

    print("\n" + "=" * 38)
    print("OVERALL OUT-OF-SAMPLE PERFORMANCE")
    print("=" * 38)
    print("Test years:", TEST_YEARS)
    print("Total test observations:", len(predictions))

    print("\nM0 - Demographic only")
    print(f"MAE : {overall_m0['mae']:.6f}")
    print(f"RMSE: {overall_m0['rmse']:.6f}")
    print(f"R2  : {overall_m0['r2']:.4f}")

    print("\nM1 - Demographic + satellite")
    print(f"MAE : {overall_m1['mae']:.6f}")
    print(f"RMSE: {overall_m1['rmse']:.6f}")
    print(f"R2  : {overall_m1['r2']:.4f}")

    print(
        f"\nOverall MAE improvement: "
        f"{overall_mae_improvement:.2f}%"
    )

    print(
        f"Overall RMSE improvement: "
        f"{overall_rmse_improvement:.2f}%"
    )

    overall_row = pd.DataFrame([{
        "test_year": "overall",
        "n_train": np.nan,
        "n_test": len(predictions),
        "train_origin_min": np.nan,
        "train_origin_max": np.nan,
        "max_train_target_year": np.nan,
        "m0_mae": overall_m0["mae"],
        "m1_mae": overall_m1["mae"],
        "mae_improvement_pct": overall_mae_improvement,
        "m0_rmse": overall_m0["rmse"],
        "m1_rmse": overall_m1["rmse"],
        "rmse_improvement_pct": overall_rmse_improvement,
        "m0_r2": overall_m0["r2"],
        "m1_r2": overall_m1["r2"],
    }])

    performance_output = pd.concat(
        [performance, overall_row],
        ignore_index=True,
    )

    x = np.arange(len(performance))
    width = 0.35

    plt.figure(figsize=(9, 5))

    plt.bar(
        x - width / 2,
        performance["m0_mae"],
        width,
        label="M0: demographic",
    )

    plt.bar(
        x + width / 2,
        performance["m1_mae"],
        width,
        label="M1: demographic + satellite",
    )

    plt.xticks(
        x,
        performance["test_year"],
    )

    plt.xlabel("Prediction origin year")
    plt.ylabel("MAE")
    plt.title("Out-of-sample MAE by prediction year")
    plt.legend()
    plt.tight_layout()

    plt.savefig(
        FIGURE_DIR / "model_comparison_mae_by_year.png",
        dpi=300,
    )

    plt.close()

    minimum = min(
        actual.min(),
        pred_m0.min(),
        pred_m1.min(),
    )

    maximum = max(
        actual.max(),
        pred_m0.max(),
        pred_m1.max(),
    )

    plt.figure(figsize=(7, 7))

    plt.scatter(
        actual,
        pred_m0,
        alpha=0.6,
        label="M0",
    )

    plt.scatter(
        actual,
        pred_m1,
        alpha=0.6,
        label="M1",
    )

    plt.plot(
        [minimum, maximum],
        [minimum, maximum],
        linestyle="--",
    )

    plt.xlabel(
        "Observed two-year log population growth"
    )

    plt.ylabel(
        "Predicted two-year log population growth"
    )

    plt.title(
        "Observed vs predicted population change"
    )

    plt.legend()
    plt.tight_layout()

    plt.savefig(
        FIGURE_DIR
        / "model_comparison_actual_vs_predicted.png",
        dpi=300,
    )

    plt.close()

    performance_output.to_csv(
        TABLE_DIR
        / "model_comparison_temporal_validation.csv",
        index=False,
        encoding="utf-8-sig",
    )

    predictions.to_csv(
        TABLE_DIR
        / "model_predictions_temporal_validation.csv",
        index=False,
        encoding="utf-8-sig",
    )

    coefficients.to_csv(
        TABLE_DIR
        / "model_coefficients_temporal_validation.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print("\n" + "=" * 38)
    print("MODEL COMPARISON COMPLETED")
    print("=" * 38)
    print("Results saved in:", TABLE_DIR)
    print("Figures saved in:", FIGURE_DIR)


if __name__ == "__main__":
    main()