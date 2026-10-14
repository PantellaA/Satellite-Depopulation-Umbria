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


# =========================================================
# PATHS
# =========================================================

INPUT_FILE = (
    PROJECT_DIR
    / "DATASET"
    / "processed"
    / "modeling_dataset_lagged_eo.csv"
)

TABLE_DIR = (
    PROJECT_DIR
    / "outputs"
    / "tables"
)

FIGURE_DIR = (
    PROJECT_DIR
    / "outputs"
    / "figures"
)

TABLE_DIR.mkdir(
    parents=True,
    exist_ok=True
)

FIGURE_DIR.mkdir(
    parents=True,
    exist_ok=True
)


# =========================================================
# TARGET
# =========================================================

TARGET = "target_log_growth_2y"


# =========================================================
# MODEL FEATURES
# =========================================================

DEMOGRAPHIC_FEATURES = [
    "log_pop",
    "growth_log_past_1y",
    "growth_log_past_2y",
]


SATELLITE_FEATURES = [

    # Sentinel-2
    "s2_ndvi_summer_mean_lag1",

    # Sentinel-1
    "s1_vh_annual_mean_lag1",

    # VIIRS
    "viirs_rad_annual_weighted_mean_lag1",
]


M0_FEATURES = (
    DEMOGRAPHIC_FEATURES
)

M1_FEATURES = (
    DEMOGRAPHIC_FEATURES
    +
    SATELLITE_FEATURES
)


# =========================================================
# TEMPORAL VALIDATION YEARS
# =========================================================

# 2018 and 2019 are needed to construct the first
# training window.
#
# The first possible clean test year is therefore 2020.
TEST_YEARS = [
    2020,
    2021,
    2022,
    2023,
]


# =========================================================
# MODEL
# =========================================================

def build_model():
    """
    Standardization is estimated using the training
    sample only.

    LinearRegression after standardization is still OLS,
    but standardized coefficients are easier to compare.
    """

    return Pipeline(
        steps=[
            (
                "scaler",
                StandardScaler()
            ),
            (
                "regression",
                LinearRegression()
            ),
        ]
    )


# =========================================================
# METRICS
# =========================================================

def calculate_metrics(
    y_true,
    y_pred
):

    mae = mean_absolute_error(
        y_true,
        y_pred
    )

    rmse = np.sqrt(
        mean_squared_error(
            y_true,
            y_pred
        )
    )

    r2 = r2_score(
        y_true,
        y_pred
    )

    return {
        "mae": mae,
        "rmse": rmse,
        "r2": r2,
    }


# =========================================================
# MAIN
# =========================================================

def main():

    # =====================================================
    # LOAD DATA
    # =====================================================

    df = pd.read_csv(
        INPUT_FILE,
        dtype={
            "codice_comune": str
        }
    )

    df["codice_comune"] = (
        df["codice_comune"]
        .astype(str)
        .str.zfill(6)
    )


    # =====================================================
    # CORE SAMPLE ONLY
    # =====================================================

    core = (
        df[
            df["sample_type"]
            ==
            "core"
        ]
        .copy()
    )

    print(
        "======================================"
    )
    print(
        "TEMPORAL MODEL COMPARISON"
    )
    print(
        "======================================"
    )

    print(
        "Core observations:",
        len(core)
    )

    print(
        "Municipalities:",
        core[
            "codice_comune"
        ].nunique()
    )

    print(
        "Prediction origins:",
        core["anno"].min(),
        "-",
        core["anno"].max()
    )


    # =====================================================
    # CHECK MISSING VALUES
    # =====================================================

    required_columns = (
        M1_FEATURES
        +
        [
            TARGET,
            "anno",
            "target_year"
        ]
    )

    missing = (
        core[
            required_columns
        ]
        .isna()
        .sum()
    )

    if missing.sum() != 0:

        print(
            missing[
                missing > 0
            ]
        )

        raise ValueError(
            "Missing values detected "
            "in modeling variables."
        )


    # =====================================================
    # STORAGE
    # =====================================================

    performance_rows = []
    prediction_rows = []
    coefficient_rows = []


    # =====================================================
    # WALK-FORWARD TEMPORAL VALIDATION
    # =====================================================

    for test_year in TEST_YEARS:

        print()
        print(
            "======================================"
        )
        print(
            f"TEST YEAR: {test_year}"
        )
        print(
            "======================================"
        )


        # =================================================
        # TRAINING SET
        #
        # Only targets that would already be observed
        # at the beginning of the test year are allowed.
        # =================================================

        train = core[
            core["target_year"]
            <=
            test_year
        ].copy()


        # =================================================
        # TEST SET
        # =================================================

        test = core[
            core["anno"]
            ==
            test_year
        ].copy()


        # =================================================
        # SAFETY CHECK
        # =================================================

        if train.empty:

            raise ValueError(
                f"No training observations "
                f"available for {test_year}."
            )

        if len(test) != 92:

            raise ValueError(
                f"Expected 92 test observations "
                f"for {test_year}, "
                f"found {len(test)}."
            )


        max_train_target_year = (
            train[
                "target_year"
            ].max()
        )

        if (
            max_train_target_year
            >
            test_year
        ):

            raise ValueError(
                "Temporal leakage detected."
            )


        print(
            "Training observations:",
            len(train)
        )

        print(
            "Training origin years:",
            train["anno"].min(),
            "-",
            train["anno"].max()
        )

        print(
            "Latest target year in training:",
            max_train_target_year
        )

        print(
            "Test observations:",
            len(test)
        )


        # =================================================
        # TARGET
        # =================================================

        y_train = (
            train[TARGET]
        )

        y_test = (
            test[TARGET]
        )


        # =================================================
        # MODEL 0
        # DEMOGRAPHY ONLY
        # =================================================

        model_0 = build_model()

        model_0.fit(
            train[M0_FEATURES],
            y_train
        )

        pred_0 = model_0.predict(
            test[M0_FEATURES]
        )

        metrics_0 = calculate_metrics(
            y_test,
            pred_0
        )


        # =================================================
        # MODEL 1
        # DEMOGRAPHY + SATELLITE
        # =================================================

        model_1 = build_model()

        model_1.fit(
            train[M1_FEATURES],
            y_train
        )

        pred_1 = model_1.predict(
            test[M1_FEATURES]
        )

        metrics_1 = calculate_metrics(
            y_test,
            pred_1
        )


        # =================================================
        # IMPROVEMENT
        #
        # Positive = satellite model performs better.
        # =================================================

        mae_improvement = (
            (
                metrics_0["mae"]
                -
                metrics_1["mae"]
            )
            /
            metrics_0["mae"]
            *
            100
        )

        rmse_improvement = (
            (
                metrics_0["rmse"]
                -
                metrics_1["rmse"]
            )
            /
            metrics_0["rmse"]
            *
            100
        )


        # =================================================
        # PRINT RESULTS
        # =================================================

        print()

        print(
            "M0 - Demographic only"
        )

        print(
            f"MAE : "
            f"{metrics_0['mae']:.6f}"
        )

        print(
            f"RMSE: "
            f"{metrics_0['rmse']:.6f}"
        )

        print(
            f"R2  : "
            f"{metrics_0['r2']:.4f}"
        )


        print()

        print(
            "M1 - Demographic + satellite"
        )

        print(
            f"MAE : "
            f"{metrics_1['mae']:.6f}"
        )

        print(
            f"RMSE: "
            f"{metrics_1['rmse']:.6f}"
        )

        print(
            f"R2  : "
            f"{metrics_1['r2']:.4f}"
        )


        print()

        print(
            f"MAE improvement: "
            f"{mae_improvement:.2f}%"
        )

        print(
            f"RMSE improvement: "
            f"{rmse_improvement:.2f}%"
        )


        # =================================================
        # SAVE PERFORMANCE
        # =================================================

        performance_rows.append({

            "test_year":
                test_year,

            "n_train":
                len(train),

            "n_test":
                len(test),

            "train_origin_min":
                train[
                    "anno"
                ].min(),

            "train_origin_max":
                train[
                    "anno"
                ].max(),

            "max_train_target_year":
                max_train_target_year,

            "m0_mae":
                metrics_0["mae"],

            "m1_mae":
                metrics_1["mae"],

            "mae_improvement_pct":
                mae_improvement,

            "m0_rmse":
                metrics_0["rmse"],

            "m1_rmse":
                metrics_1["rmse"],

            "rmse_improvement_pct":
                rmse_improvement,

            "m0_r2":
                metrics_0["r2"],

            "m1_r2":
                metrics_1["r2"],
        })


        # =================================================
        # SAVE PREDICTIONS
        # =================================================

        for (
            (_, row),
            actual,
            p0,
            p1
        ) in zip(
            test.iterrows(),
            y_test,
            pred_0,
            pred_1
        ):

            prediction_rows.append({

                "codice_comune":
                    row[
                        "codice_comune"
                    ],

                "comune":
                    row[
                        "comune"
                    ],

                "test_year":
                    test_year,

                "target_year":
                    row[
                        "target_year"
                    ],

                "actual":
                    actual,

                "prediction_m0":
                    p0,

                "prediction_m1":
                    p1,

                "absolute_error_m0":
                    abs(
                        actual - p0
                    ),

                "absolute_error_m1":
                    abs(
                        actual - p1
                    ),
            })


        # =================================================
        # STANDARDIZED COEFFICIENTS
        # =================================================

        coef_0 = (
            model_0
            .named_steps[
                "regression"
            ]
            .coef_
        )

        for (
            feature,
            coefficient
        ) in zip(
            M0_FEATURES,
            coef_0
        ):

            coefficient_rows.append({

                "test_year":
                    test_year,

                "model":
                    "M0",

                "feature":
                    feature,

                "standardized_coefficient":
                    coefficient,
            })


        coef_1 = (
            model_1
            .named_steps[
                "regression"
            ]
            .coef_
        )

        for (
            feature,
            coefficient
        ) in zip(
            M1_FEATURES,
            coef_1
        ):

            coefficient_rows.append({

                "test_year":
                    test_year,

                "model":
                    "M1",

                "feature":
                    feature,

                "standardized_coefficient":
                    coefficient,
            })


    # =====================================================
    # DATAFRAMES
    # =====================================================

    performance = pd.DataFrame(
        performance_rows
    )

    predictions = pd.DataFrame(
        prediction_rows
    )

    coefficients = pd.DataFrame(
        coefficient_rows
    )


    # =====================================================
    # OVERALL OUT-OF-SAMPLE PERFORMANCE
    # =====================================================

    actual = (
        predictions[
            "actual"
        ]
    )

    pred_m0 = (
        predictions[
            "prediction_m0"
        ]
    )

    pred_m1 = (
        predictions[
            "prediction_m1"
        ]
    )


    overall_m0 = calculate_metrics(
        actual,
        pred_m0
    )

    overall_m1 = calculate_metrics(
        actual,
        pred_m1
    )


    overall_mae_improvement = (
        (
            overall_m0["mae"]
            -
            overall_m1["mae"]
        )
        /
        overall_m0["mae"]
        *
        100
    )

    overall_rmse_improvement = (
        (
            overall_m0["rmse"]
            -
            overall_m1["rmse"]
        )
        /
        overall_m0["rmse"]
        *
        100
    )


    # =====================================================
    # PRINT OVERALL RESULTS
    # =====================================================

    print()
    print(
        "======================================"
    )
    print(
        "OVERALL OUT-OF-SAMPLE PERFORMANCE"
    )
    print(
        "======================================"
    )

    print(
        "Test years:",
        TEST_YEARS
    )

    print(
        "Total test observations:",
        len(predictions)
    )


    print()
    print(
        "M0 - Demographic only"
    )

    print(
        f"MAE : "
        f"{overall_m0['mae']:.6f}"
    )

    print(
        f"RMSE: "
        f"{overall_m0['rmse']:.6f}"
    )

    print(
        f"R2  : "
        f"{overall_m0['r2']:.4f}"
    )


    print()
    print(
        "M1 - Demographic + satellite"
    )

    print(
        f"MAE : "
        f"{overall_m1['mae']:.6f}"
    )

    print(
        f"RMSE: "
        f"{overall_m1['rmse']:.6f}"
    )

    print(
        f"R2  : "
        f"{overall_m1['r2']:.4f}"
    )


    print()
    print(
        f"Overall MAE improvement: "
        f"{overall_mae_improvement:.2f}%"
    )

    print(
        f"Overall RMSE improvement: "
        f"{overall_rmse_improvement:.2f}%"
    )


    # =====================================================
    # ADD OVERALL ROW
    # =====================================================

    overall_row = pd.DataFrame(
        [
            {
                "test_year":
                    "overall",

                "n_train":
                    np.nan,

                "n_test":
                    len(predictions),

                "train_origin_min":
                    np.nan,

                "train_origin_max":
                    np.nan,

                "max_train_target_year":
                    np.nan,

                "m0_mae":
                    overall_m0["mae"],

                "m1_mae":
                    overall_m1["mae"],

                "mae_improvement_pct":
                    overall_mae_improvement,

                "m0_rmse":
                    overall_m0["rmse"],

                "m1_rmse":
                    overall_m1["rmse"],

                "rmse_improvement_pct":
                    overall_rmse_improvement,

                "m0_r2":
                    overall_m0["r2"],

                "m1_r2":
                    overall_m1["r2"],
            }
        ]
    )

    performance_output = pd.concat(
        [
            performance,
            overall_row
        ],
        ignore_index=True
    )


    # =====================================================
    # FIGURE: MAE BY TEST YEAR
    # =====================================================

    x = np.arange(
        len(performance)
    )

    width = 0.35


    plt.figure(
        figsize=(9, 5)
    )

    plt.bar(
        x - width / 2,
        performance[
            "m0_mae"
        ],
        width,
        label="M0: demographic"
    )

    plt.bar(
        x + width / 2,
        performance[
            "m1_mae"
        ],
        width,
        label="M1: demographic + satellite"
    )

    plt.xticks(
        x,
        performance[
            "test_year"
        ]
    )

    plt.xlabel(
        "Prediction origin year"
    )

    plt.ylabel(
        "MAE"
    )

    plt.title(
        "Out-of-sample MAE by prediction year"
    )

    plt.legend()

    plt.tight_layout()

    plt.savefig(
        FIGURE_DIR
        / "model_comparison_mae_by_year.png",
        dpi=300
    )

    plt.close()


    # =====================================================
    # FIGURE: ACTUAL VS PREDICTED
    # =====================================================

    minimum = min(
        actual.min(),
        pred_m0.min(),
        pred_m1.min()
    )

    maximum = max(
        actual.max(),
        pred_m0.max(),
        pred_m1.max()
    )


    plt.figure(
        figsize=(7, 7)
    )

    plt.scatter(
        actual,
        pred_m0,
        alpha=0.6,
        label="M0"
    )

    plt.scatter(
        actual,
        pred_m1,
        alpha=0.6,
        label="M1"
    )

    plt.plot(
        [
            minimum,
            maximum
        ],
        [
            minimum,
            maximum
        ],
        linestyle="--"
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
        dpi=300
    )

    plt.close()


    # =====================================================
    # SAVE TABLES
    # =====================================================

    performance_output.to_csv(
        TABLE_DIR
        / "model_comparison_temporal_validation.csv",
        index=False,
        encoding="utf-8-sig"
    )

    predictions.to_csv(
        TABLE_DIR
        / "model_predictions_temporal_validation.csv",
        index=False,
        encoding="utf-8-sig"
    )

    coefficients.to_csv(
        TABLE_DIR
        / "model_coefficients_temporal_validation.csv",
        index=False,
        encoding="utf-8-sig"
    )


    print()
    print(
        "======================================"
    )
    print(
        "MODEL COMPARISON COMPLETED"
    )
    print(
        "======================================"
    )

    print(
        "Results saved in:",
        TABLE_DIR
    )

    print(
        "Figures saved in:",
        FIGURE_DIR
    )


if __name__ == "__main__":
    main()