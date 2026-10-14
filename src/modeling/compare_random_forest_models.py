from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score,
)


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
# DEMOGRAPHIC FEATURES
# =========================================================

DEMOGRAPHIC_FEATURES = [
    "log_pop",
    "growth_log_past_1y",
    "growth_log_past_2y",
]


# =========================================================
# COMPACT SATELLITE FEATURES
# =========================================================

SATELLITE_FEATURES = [

    # Sentinel-2
    "s2_ndvi_summer_mean_lag1",

    # Sentinel-1
    "s1_vh_annual_mean_lag1",

    # VIIRS
    "viirs_rad_annual_weighted_mean_lag1",
]


M0_FEATURES = DEMOGRAPHIC_FEATURES

M1_FEATURES = (
    DEMOGRAPHIC_FEATURES
    +
    SATELLITE_FEATURES
)


# =========================================================
# TEMPORAL VALIDATION
# =========================================================

TEST_YEARS = [
    2020,
    2021,
    2022,
    2023,
]


# =========================================================
# RANDOM FOREST SETTINGS
#
# Fixed in advance.
# No tuning using the test years.
# =========================================================

RF_PARAMS = {
    "n_estimators": 500,
    "max_depth": None,
    "min_samples_leaf": 5,
    "max_features": 1.0,
    "random_state": 42,
    "n_jobs": -1,
}


# =========================================================
# MODEL
# =========================================================

def build_random_forest():

    return RandomForestRegressor(
        **RF_PARAMS
    )


# =========================================================
# METRICS
# =========================================================

def calculate_metrics(
    y_true,
    y_pred
):

    return {

        "mae":
            mean_absolute_error(
                y_true,
                y_pred
            ),

        "rmse":
            np.sqrt(
                mean_squared_error(
                    y_true,
                    y_pred
                )
            ),

        "r2":
            r2_score(
                y_true,
                y_pred
            ),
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
    # CORE SAMPLE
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
        "RANDOM FOREST TEMPORAL COMPARISON"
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

    print(
        "M0 predictors:",
        len(M0_FEATURES)
    )

    print(
        "M1 predictors:",
        len(M1_FEATURES)
    )

    print()

    print(
        "Random Forest parameters:"
    )

    for key, value in RF_PARAMS.items():
        print(
            f"- {key}: {value}"
        )


    # =====================================================
    # MISSING VALUES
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
            "Missing modeling values detected."
        )


    # =====================================================
    # STORAGE
    # =====================================================

    performance_rows = []
    prediction_rows = []
    importance_rows = []


    # =====================================================
    # TEMPORAL VALIDATION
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
        # TRAIN
        # =================================================

        train = core[
            core["target_year"]
            <=
            test_year
        ].copy()


        # =================================================
        # TEST
        # =================================================

        test = core[
            core["anno"]
            ==
            test_year
        ].copy()


        # =================================================
        # SAFETY CHECKS
        # =================================================

        if train.empty:

            raise ValueError(
                f"No training observations "
                f"available for {test_year}."
            )

        if len(test) != 92:

            raise ValueError(
                f"Expected 92 observations "
                f"for {test_year}, "
                f"found {len(test)}."
            )

        max_train_target_year = (
            train[
                "target_year"
            ]
            .max()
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
            "Training origins:",
            train["anno"].min(),
            "-",
            train["anno"].max()
        )

        print(
            "Latest known target year:",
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
        # NAIVE PERSISTENCE
        # =================================================

        pred_naive = (
            test[
                "growth_log_past_2y"
            ]
            .to_numpy()
        )

        naive_metrics = (
            calculate_metrics(
                y_test,
                pred_naive
            )
        )


        # =================================================
        # RANDOM FOREST M0
        # DEMOGRAPHY ONLY
        # =================================================

        model_m0 = (
            build_random_forest()
        )

        model_m0.fit(
            train[
                M0_FEATURES
            ],
            y_train
        )

        pred_m0 = (
            model_m0.predict(
                test[
                    M0_FEATURES
                ]
            )
        )

        m0_metrics = (
            calculate_metrics(
                y_test,
                pred_m0
            )
        )


        # =================================================
        # RANDOM FOREST M1
        # DEMOGRAPHY + SATELLITE
        # =================================================

        model_m1 = (
            build_random_forest()
        )

        model_m1.fit(
            train[
                M1_FEATURES
            ],
            y_train
        )

        pred_m1 = (
            model_m1.predict(
                test[
                    M1_FEATURES
                ]
            )
        )

        m1_metrics = (
            calculate_metrics(
                y_test,
                pred_m1
            )
        )


        # =================================================
        # IMPROVEMENT
        # =================================================

        mae_improvement = (
            (
                m0_metrics["mae"]
                -
                m1_metrics["mae"]
            )
            /
            m0_metrics["mae"]
            *
            100
        )

        rmse_improvement = (
            (
                m0_metrics["rmse"]
                -
                m1_metrics["rmse"]
            )
            /
            m0_metrics["rmse"]
            *
            100
        )


        # =================================================
        # PRINT
        # =================================================

        print()

        print(
            "Naive persistence"
        )

        print(
            f"MAE : "
            f"{naive_metrics['mae']:.6f}"
        )

        print(
            f"RMSE: "
            f"{naive_metrics['rmse']:.6f}"
        )

        print(
            f"R2  : "
            f"{naive_metrics['r2']:.4f}"
        )


        print()

        print(
            "Random Forest M0 - Demographic only"
        )

        print(
            f"MAE : "
            f"{m0_metrics['mae']:.6f}"
        )

        print(
            f"RMSE: "
            f"{m0_metrics['rmse']:.6f}"
        )

        print(
            f"R2  : "
            f"{m0_metrics['r2']:.4f}"
        )


        print()

        print(
            "Random Forest M1 - Demographic + satellite"
        )

        print(
            f"MAE : "
            f"{m1_metrics['mae']:.6f}"
        )

        print(
            f"RMSE: "
            f"{m1_metrics['rmse']:.6f}"
        )

        print(
            f"R2  : "
            f"{m1_metrics['r2']:.4f}"
        )


        print()

        print(
            f"M1 MAE improvement over M0: "
            f"{mae_improvement:.2f}%"
        )

        print(
            f"M1 RMSE improvement over M0: "
            f"{rmse_improvement:.2f}%"
        )


        # =================================================
        # PERFORMANCE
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

            "naive_mae":
                naive_metrics["mae"],

            "m0_mae":
                m0_metrics["mae"],

            "m1_mae":
                m1_metrics["mae"],

            "mae_improvement_pct":
                mae_improvement,

            "naive_rmse":
                naive_metrics["rmse"],

            "m0_rmse":
                m0_metrics["rmse"],

            "m1_rmse":
                m1_metrics["rmse"],

            "rmse_improvement_pct":
                rmse_improvement,

            "naive_r2":
                naive_metrics["r2"],

            "m0_r2":
                m0_metrics["r2"],

            "m1_r2":
                m1_metrics["r2"],
        })


        # =================================================
        # PREDICTIONS
        # =================================================

        for (
            (_, row),
            actual,
            p_naive,
            p0,
            p1
        ) in zip(
            test.iterrows(),
            y_test,
            pred_naive,
            pred_m0,
            pred_m1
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

                "prediction_naive":
                    p_naive,

                "prediction_m0":
                    p0,

                "prediction_m1":
                    p1,

                "absolute_error_naive":
                    abs(
                        actual
                        -
                        p_naive
                    ),

                "absolute_error_m0":
                    abs(
                        actual
                        -
                        p0
                    ),

                "absolute_error_m1":
                    abs(
                        actual
                        -
                        p1
                    ),
            })


        # =================================================
        # M1 FEATURE IMPORTANCE
        #
        # Descriptive only.
        # Not used for feature selection.
        # =================================================

        feature_importances = (
            model_m1
            .feature_importances_
        )

        for (
            feature,
            importance
        ) in zip(
            M1_FEATURES,
            feature_importances
        ):

            importance_rows.append({

                "test_year":
                    test_year,

                "feature":
                    feature,

                "importance":
                    importance,
            })


    # =====================================================
    # DATAFRAMES
    # =====================================================

    performance = (
        pd.DataFrame(
            performance_rows
        )
    )

    predictions = (
        pd.DataFrame(
            prediction_rows
        )
    )

    importances = (
        pd.DataFrame(
            importance_rows
        )
    )


    # =====================================================
    # OVERALL PERFORMANCE
    # =====================================================

    y_all = (
        predictions[
            "actual"
        ]
    )

    naive_all = (
        predictions[
            "prediction_naive"
        ]
    )

    m0_all = (
        predictions[
            "prediction_m0"
        ]
    )

    m1_all = (
        predictions[
            "prediction_m1"
        ]
    )


    overall_naive = (
        calculate_metrics(
            y_all,
            naive_all
        )
    )

    overall_m0 = (
        calculate_metrics(
            y_all,
            m0_all
        )
    )

    overall_m1 = (
        calculate_metrics(
            y_all,
            m1_all
        )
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
    # PRINT OVERALL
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


    print()

    print(
        "Naive persistence"
    )

    print(
        f"MAE : "
        f"{overall_naive['mae']:.6f}"
    )

    print(
        f"RMSE: "
        f"{overall_naive['rmse']:.6f}"
    )

    print(
        f"R2  : "
        f"{overall_naive['r2']:.4f}"
    )


    print()

    print(
        "Random Forest M0 - Demographic only"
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
        "Random Forest M1 - Demographic + satellite"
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
        f"Overall M1 MAE improvement: "
        f"{overall_mae_improvement:.2f}%"
    )

    print(
        f"Overall M1 RMSE improvement: "
        f"{overall_rmse_improvement:.2f}%"
    )


    # =====================================================
    # OVERALL ROW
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

                "naive_mae":
                    overall_naive["mae"],

                "m0_mae":
                    overall_m0["mae"],

                "m1_mae":
                    overall_m1["mae"],

                "mae_improvement_pct":
                    overall_mae_improvement,

                "naive_rmse":
                    overall_naive["rmse"],

                "m0_rmse":
                    overall_m0["rmse"],

                "m1_rmse":
                    overall_m1["rmse"],

                "rmse_improvement_pct":
                    overall_rmse_improvement,

                "naive_r2":
                    overall_naive["r2"],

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
    # FIGURE: MAE BY YEAR
    # =====================================================

    x = np.arange(
        len(performance)
    )

    width = 0.25


    plt.figure(
        figsize=(9, 5)
    )

    plt.bar(
        x - width,
        performance[
            "naive_mae"
        ],
        width,
        label="Naive"
    )

    plt.bar(
        x,
        performance[
            "m0_mae"
        ],
        width,
        label="RF M0"
    )

    plt.bar(
        x + width,
        performance[
            "m1_mae"
        ],
        width,
        label="RF M1"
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
        "Random Forest out-of-sample MAE by year"
    )

    plt.legend()

    plt.tight_layout()

    plt.savefig(
        FIGURE_DIR
        / "random_forest_mae_by_year.png",
        dpi=300
    )

    plt.close()


    # =====================================================
    # FIGURE: OVERALL MAE
    # =====================================================

    models = [
        "Naive",
        "RF M0",
        "RF M1",
    ]

    overall_mae = [
        overall_naive["mae"],
        overall_m0["mae"],
        overall_m1["mae"],
    ]


    plt.figure(
        figsize=(8, 5)
    )

    plt.bar(
        models,
        overall_mae
    )

    plt.ylabel(
        "Overall out-of-sample MAE"
    )

    plt.title(
        "Random Forest model comparison"
    )

    plt.tight_layout()

    plt.savefig(
        FIGURE_DIR
        / "random_forest_overall_mae.png",
        dpi=300
    )

    plt.close()


    # =====================================================
    # SAVE
    # =====================================================

    performance_output.to_csv(
        TABLE_DIR
        / "random_forest_model_comparison.csv",
        index=False,
        encoding="utf-8-sig"
    )

    predictions.to_csv(
        TABLE_DIR
        / "random_forest_predictions.csv",
        index=False,
        encoding="utf-8-sig"
    )

    importances.to_csv(
        TABLE_DIR
        / "random_forest_feature_importances.csv",
        index=False,
        encoding="utf-8-sig"
    )


    print()
    print(
        "======================================"
    )
    print(
        "RANDOM FOREST COMPARISON COMPLETED"
    )
    print(
        "======================================"
    )

    print(
        "Results saved in:",
        TABLE_DIR
    )


if __name__ == "__main__":
    main()