# Satellite-Based Early Warning of Depopulation in Umbria

## Project purpose

This repository is the working record for a project developed for the **Big Data for Official Statistics** course.

The project asks whether Earth Observation (EO) indicators can add predictive information about future population decline in small municipalities in Umbria, Italy, beyond what is already contained in demographic history.

The main research question is:

> **Can temporal Earth Observation indicators improve the early prediction of population decline in small municipalities in Umbria beyond what can be predicted from demographic history alone?**

The project is intentionally framed as a **predictive comparison**, not as an attempt to claim that satellite imagery directly measures population or abandonment.

The two model families to be compared are:

$$
M_0:
\text{demographic history}
\rightarrow
\text{future population change}
$$

and

$$
M_1:
\text{demographic history}
+
\text{Earth Observation information}
\rightarrow
\text{future population change}
$$

The central empirical question is whether:

$$
\mathrm{Performance}(M_1)
>
\mathrm{Performance}(M_0)
$$

under a temporally valid out-of-sample evaluation.

---

# 1. Study area

The analysis covers all **92 municipalities of Umbria**:

- 59 municipalities in the Province of Perugia;
- 33 municipalities in the Province of Terni.

Municipalities are identified primarily through the official ISTAT municipality code.

For satellite aggregation, the project uses the 2026 ISTAT municipality boundaries as a fixed spatial reference for all years. The purpose is to keep the spatial support constant through time.

Processed boundary file:

```text
DATASET/processed/umbria_municipalities_2026.geojson
```

Boundary validation:

- municipalities: 92;
- Perugia codes (`054xxx`): 59;
- Terni codes (`055xxx`): 33;
- invalid geometries: 0;
- missing geometries: 0.

Known cosmetic issue: some municipality names can appear with encoding problems such as `CittÃ di Castello`. Municipality codes and geometries are unaffected, so this does not affect joins or modeling. The encoding issue can be cleaned later.

---

# 2. Demographic data

## 2.1 Population panel

Official ISTAT population data were assembled for:

$$
2014-2026
$$

The resulting balanced panel contains:

$$
92 \times 13 = 1196
$$

municipality-year observations.

Sources:

- historical municipal files for 2014-2019;
- POSAS annual files for 2019-2026.

Output:

```text
DATASET/processed/umbria_population_2014_2026.csv
```

Validation results:

- rows: 1196;
- municipalities: 92;
- years: 2014-2026;
- 92 municipalities in every year;
- duplicate municipality-year rows: 0;
- missing population values: 0.

The 2026 population value is explicitly treated as an **estimate**.

## 2.2 2019 consistency check

Because 2019 is available both in the historical files and POSAS, the two sources were compared municipality by municipality.

Results:

- municipalities compared: 92;
- exact matches: 92;
- mean difference: 0;
- maximum absolute difference: 0.

Conclusion: no break was detected in total municipal population in 2019.

Output:

```text
outputs/tables/check_2019_historical_vs_posas.csv
```

---

# 3. Prediction target

The main target is cumulative two-year log population growth.

For municipality $i$ and prediction origin $t$:

$$
y_{i,t}^{(2)}
=
\log(Pop_{i,t+2})
-
\log(Pop_{i,t})
$$

The dataset also stores:

- the corresponding two-year percentage change;
- an annualized log-growth version;
- the target year $t+2$;
- the future population value $Pop_{i,t+2}$.

Demographic predictors currently available include:

$$
\log(Pop_{i,t})
$$

$$
g_{i,t}^{(1)}
=
\log(Pop_{i,t})
-
\log(Pop_{i,t-1})
$$

$$
g_{i,t}^{(2)}
=
\log(Pop_{i,t})
-
\log(Pop_{i,t-2})
$$

The baseline is intentionally kept small and interpretable so that the incremental value of satellite information remains measurable.

Modeling-base output:

```text
DATASET/processed/modeling_base_2017_2024.csv
```

Size:

- 736 rows;
- 92 municipalities;
- prediction origins 2017-2024;
- 0 duplicate municipality-year rows;
- 0 missing modeling variables.

Full-sample target summary:

- mean two-year percentage change: about -1.31%;
- median: about -1.18%;
- minimum: about -14.04%;
- maximum: about +14.22%.

Extreme values are concentrated mainly in very small municipalities. They have **not** been deleted or winsorized. Robustness checks can be considered later.

Sample flag:

- `core`: prediction origins 2017-2023;
- `provisional_2026_target`: prediction origin 2024, whose target uses the estimated 2026 population.

Before EO lagging:

- core observations: 644;
- provisional observations: 92.

---

# 4. Satellite data and common time window

The project uses three EO sources:

1. Sentinel-2 optical imagery;
2. Sentinel-1 SAR imagery;
3. VIIRS nighttime lights.

A dedicated feasibility/QC phase was completed before feature construction.

The final common multi-sensor window is:

$$
\boxed{2017-2024}
$$

This gives a maximum of:

$$
92 \times 8 = 736
$$

municipality-year EO observations.

The year 2016 is excluded from the main multi-sensor analysis because Sentinel-2 temporal density is weak in several small and mountainous municipalities, even though spatial coverage is complete.

Examples from the 2016 Sentinel-2 audit:

- Norcia: mean valid observations per pixel about 2.57;
- Cascia: about 2.69;
- Poggiodomo: about 2.71.

From 2017 onward, Sentinel-2 temporal density becomes much stronger.

---

# 5. Sentinel-2 feature engineering

Collection:

```text
COPERNICUS/S2_SR_HARMONIZED
```

Main preprocessing choices:

- scene-level cloud filtering;
- SCL-based masking;
- terrestrial SCL classes retained:
  - 4 = vegetation;
  - 5 = non-vegetated land;
- clouds, shadows, snow, water and defective pixels excluded;
- NDVI computed from B8 and B4;
- annual temporal median composite;
- summer temporal median composite;
- summer defined as June-August.

Final municipality-level Sentinel-2 features:

```text
s2_ndvi_annual_mean
s2_ndvi_annual_median
s2_ndvi_summer_mean
s2_ndvi_summer_median
```

## 5.1 Scale-sensitivity check

Test year: 2023.

Scales compared:

- 50 m;
- 100 m;
- 250 m.

Main results:

- 50 m vs 100 m correlation: about 0.9999;
- mean absolute difference: about 0.001 for municipality-level NDVI.

Decision:

$$
\boxed{\text{Final Sentinel-2 aggregation scale} = 100\text{ m}}
$$

Reason: 100 m preserves municipality-level NDVI extremely closely relative to 50 m while reducing computational cost substantially.

Outputs:

```text
DATASET/processed/sentinel2_features_2017_2024.csv
outputs/tables/sentinel2_features_summary.csv
outputs/tables/sentinel2_scale_sensitivity_2023.csv
outputs/tables/sentinel2_scale_sensitivity_summary_2023.csv
```

Final Sentinel-2 dataset:

- rows: 736;
- municipalities: 92;
- years: 2017-2024;
- missing final features: 0.

Important modeling note: the four NDVI features are highly correlated. They are retained at the extraction stage, but they should not automatically all enter the same final model.

---

# 6. Sentinel-1 feature engineering

Collection:

```text
COPERNICUS/S1_GRD
```

Filters:

- acquisition mode: IW;
- polarization: VV;
- polarization: VH.

The GRD backscatter values are handled in dB.

For each image, the project uses:

- VV;
- VH;
- VV - VH.

A simple low-backscatter edge mask removes VV values below -30 dB.

Annual temporal median composites are produced and then aggregated within each municipality.

Final municipality-level features:

```text
s1_vv_annual_mean
s1_vv_annual_median
s1_vh_annual_mean
s1_vh_annual_median
s1_vv_minus_vh_annual_mean
s1_vv_minus_vh_annual_median
```

## 6.1 Scale-sensitivity check

Test year: 2023.

Scales compared:

- 50 m;
- 100 m;
- 250 m.

50 m vs 100 m results:

- VV correlation = 0.999015;
- VH correlation = 0.999306;
- VV - VH correlation = 0.999076.

Mean absolute differences:

- VV = 0.194539 dB;
- VH = 0.189381 dB;
- VV - VH = 0.011949 dB.

Decision:

$$
\boxed{\text{Final Sentinel-1 aggregation scale} = 100\text{ m}}
$$

The 100 m scale preserves municipality-level structure very well and is computationally preferable to 50 m.

Final output:

```text
DATASET/processed/sentinel1_features_2017_2024.csv
```

Validation:

- rows: 736;
- municipalities: 92;
- years: 2017-2024;
- duplicate municipality-year rows: 0;
- missing radar features: 0.

Observed feature ranges:

- VV annual mean: -13.6977 to -8.4506 dB;
- VV annual median: -11.4369 to -8.6548 dB;
- VH annual mean: -20.8001 to -14.4559 dB;
- VH annual median: -18.8154 to -14.4048 dB;
- VV - VH annual mean: 5.5785 to 8.0964 dB;
- VV - VH annual median: 5.4837 to 8.0920 dB.

Image counts by year:

```text
2017  416
2018  555
2019  418
2020  408
2021  406
2022  206
2023  209
2024  211
```

The drop after 2021 is noted, but earlier QC showed that municipality-level coverage remains sufficient for annual feature construction.

Important modeling note: the six radar variables are also substantially correlated. Feature redundancy will be handled during EDA/model specification.

---

# 7. VIIRS nighttime-light feature engineering

Final collection:

```text
NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG
```

This product was selected after comparing it with the initially tested non-stray-light-corrected monthly product.

VIIRS native resolution is approximately 464 m, so the final municipal aggregation scale is set to:

$$
\boxed{500\text{ m}}
$$

No 50/100/250 m spatial sensitivity test is used because such scales would be below or close to the native information content of the VIIRS product.

## 7.1 Annual weighted radiance

Monthly radiance is weighted using the `cf_cvg` band, which records the amount of cloud-free coverage contributing to the monthly composite.

At pixel level:

$$
R_{annual}
=
\frac{\sum_m R_m \cdot cf_m}{\sum_m cf_m}
$$

Final municipality-level radiance features:

```text
viirs_rad_annual_weighted_mean
viirs_rad_annual_weighted_median
```

Coverage summaries are retained mainly as QC variables:

```text
viirs_cf_cvg_annual_mean
viirs_cf_cvg_annual_median
```

Final output:

```text
DATASET/processed/viirs_features_2017_2024.csv
```

Validation:

- rows: 736;
- municipalities: 92;
- years: 2017-2024;
- 12 monthly images available in every year;
- missing final VIIRS features: 0.

Observed ranges:

- weighted spatial mean radiance: 0.4945 to 12.8286;
- weighted spatial median radiance: 0.3212 to 8.9469.

## 7.2 Weighting-sensitivity check

The `cf_cvg`-weighted annual signal was compared with a simple unweighted monthly average.

Overall results:

Spatial mean:

- correlation = 0.999955;
- mean absolute difference = 0.010688;
- maximum absolute difference = 0.174315;
- mean bias = 0.001376.

Spatial median:

- correlation = 0.998738;
- mean absolute difference = 0.015812;
- maximum absolute difference = 0.508317;
- mean bias = -0.004061.

Decision:

$$
\boxed{\text{Retain } cf\_cvg\text{-weighted annual VIIRS radiance}}
$$

Reason: weighting gives a more defensible treatment of unequal observation coverage while leaving the municipality-level signal almost unchanged.

Outputs:

```text
outputs/tables/viirs_weighting_sensitivity_2017_2024.csv
outputs/tables/viirs_weighting_sensitivity_summary.csv
```

---

# 8. Integrated modeling dataset

The demographic, Sentinel-2, Sentinel-1 and VIIRS datasets were merged using:

```text
codice_comune
anno
```

Output:

```text
DATASET/processed/final_modeling_dataset_2017_2024.csv
```

Final validation:

- rows: 736;
- columns: 35;
- municipalities: 92;
- years: 2017-2024;
- duplicate municipality-year rows: 0;
- missing final satellite features: 0.

Satellite and demographic key coverage matched exactly for all three EO sources.

Sample composition:

- `core`: 644;
- `provisional_2026_target`: 92.

---

# 9. Prediction timing and EO lag

A key methodological decision was made before EDA and modeling.

The main analysis will use **one-year-lagged EO features**.

Instead of using satellite information collected during the same year as the demographic prediction origin, the main specification is:

$$
EO_{i,t-1}
\rightarrow
\Delta Pop_{i,t:t+2}
$$

Example:

```text
Satellite predictors: 2019
Population prediction origin: 2020
Target population year: 2022
```

Reason: annual satellite observations from year $t$ are collected during the same calendar year in which the demographic target interval begins. Using $EO_{t-1}$ provides a cleaner ex-ante interpretation of the early-prediction exercise.

Contemporaneous $EO_t$ features are **not discarded** and may later be used as a robustness/secondary analysis.

Lagged dataset:

```text
DATASET/processed/modeling_dataset_lagged_eo.csv
```

Lag check:

- 2017: 92 missing lagged EO values, as expected because 2016 is not part of the final EO dataset;
- 2018-2024: 0 missing lagged EO values.

Final lagged dataset:

- rows: 644;
- municipalities: 92;
- years: 2018-2024.

Main core modeling sample:

$$
92 \times 6 = 552
$$

observations with prediction origins:

$$
2018-2023
$$

Provisional extension:

- 92 observations;
- prediction origin 2024;
- target uses estimated 2026 population.

---

# 10. Modeling principles already fixed

These decisions should be treated as part of the current project design unless later evidence gives a strong reason to change them.

## 10.1 No random train/test split

Municipality-year observations are not independent because of:

- repeated observations of the same municipalities;
- temporal dependence;
- overlapping two-year targets;
- spatial dependence between nearby municipalities.

Therefore, a random train/test split would risk overly optimistic results.

Evaluation will use temporally ordered validation, potentially including:

- temporal holdout;
- forward validation;
- walk-forward validation;
- embargo/gap periods when necessary because of overlapping two-year targets.

## 10.2 Satellite features are indirect proxies

Satellite variables must not be interpreted as direct measures of population or abandonment.

Examples:

- lower nighttime lights do not automatically imply population decline;
- higher vegetation does not automatically imply abandonment;
- radar backscatter changes do not automatically imply demographic change.

Their value is judged by whether they improve out-of-sample prediction beyond demographic history.

## 10.3 Keep the feature space compact

The effective sample size is limited, especially once proper temporal validation is applied.

Therefore:

- avoid generating many arbitrary EO variables;
- prefer interpretable features;
- inspect redundancy before modeling;
- use regularization or compact feature subsets where appropriate.

## 10.4 Do not remove extreme demographic observations automatically

Very large percentage changes are often associated with very small municipalities.

Current decision:

- keep them in the main data;
- inspect them explicitly;
- use robustness analyses later if necessary.

---

# 11. Repository structure

Current working structure:

```text
BDOS/
│
├── DATASET/
│   ├── PERUGIA/                      # raw ISTAT files, ignored by Git
│   ├── TERNI/                        # raw ISTAT files, ignored by Git
│   ├── boundaries/                   # raw ISTAT boundaries, ignored by Git
│   └── processed/
│       ├── umbria_population_2014_2026.csv
│       ├── umbria_municipalities_2026.geojson
│       ├── modeling_base_2017_2024.csv
│       ├── sentinel2_features_2017_2024.csv
│       ├── sentinel1_features_2017_2024.csv
│       ├── viirs_features_2017_2024.csv
│       ├── final_modeling_dataset_2017_2024.csv
│       └── modeling_dataset_lagged_eo.csv
│
├── notebooks/
│
├── outputs/
│   └── tables/
│       ├── check_2019_historical_vs_posas.csv
│       ├── sentinel2_features_summary.csv
│       ├── sentinel2_scale_sensitivity_2023.csv
│       ├── sentinel2_scale_sensitivity_summary_2023.csv
│       ├── sentinel1_features_summary.csv
│       ├── sentinel1_scale_sensitivity_2023.csv
│       ├── sentinel1_scale_sensitivity_summary_2023.csv
│       ├── viirs_features_summary.csv
│       ├── viirs_weighting_sensitivity_2017_2024.csv
│       ├── viirs_weighting_sensitivity_summary.csv
│       └── final_modeling_dataset_summary.csv
│
├── src/
│   ├── demography/
│   │   ├── build_population_panel.py
│   │   ├── check_2019_consistency.py
│   │   └── build_modeling_base.py
│   │
│   ├── geospatial/
│   │   └── check_municipality_boundaries.py
│   │
│   ├── satellite_qc/
│   │   ├── check_satellite_availability.py
│   │   ├── check_s2_monthly_coverage.py
│   │   ├── check_s2_pixel_coverage.py
│   │   ├── check_s2_municipality_coverage.py
│   │   ├── check_s1_viirs_coverage.py
│   │   └── check_viirs_slc_coverage.py
│   │
│   ├── satellite_features/
│   │   ├── check_sentinel2_scale_sensitivity.py
│   │   ├── build_sentinel2_features.py
│   │   ├── check_sentinel1_scale_sensitivity.py
│   │   ├── build_sentinel1_features.py
│   │   ├── build_viirs_features.py
│   │   └── check_viirs_weighting_sensitivity.py
│   │
│   └── modeling/
│       ├── check_target_distribution.py
│       ├── build_final_modeling_dataset.py
│       └── prepare_modeling_features.py
│
├── .gitignore
├── requirements.txt
└── README.md
```

---

# 12. Reproducibility

Create the virtual environment:

```powershell
python -m venv .venv
```

Activate it:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Google Earth Engine authentication is required.

Example:

```python
import ee

ee.Authenticate()
ee.Initialize(project="satellite-depopulation-umbria")
```

Raw ISTAT files and raw boundary files are excluded from version control.

Processed datasets used in the analysis are stored under:

```text
DATASET/processed/
```

QC, sensitivity and summary tables are stored under:

```text
outputs/tables/
```

---

# 13. Work log / decisions already completed

## Demography

- [x] Repository and Python environment created
- [x] Earth Engine authentication configured
- [x] ISTAT population data ingested
- [x] Balanced 2014-2026 population panel created
- [x] 2019 historical/POSAS consistency verified
- [x] Two-year population target created
- [x] Extreme target values inspected

## Spatial data

- [x] ISTAT municipal boundaries processed
- [x] All 92 Umbria municipalities validated

## Satellite feasibility / QC

- [x] Sentinel-2 regional availability checked
- [x] Sentinel-2 monthly coverage checked
- [x] Sentinel-2 pixel-level coverage checked
- [x] Sentinel-2 municipality-level coverage checked
- [x] Sentinel-1 municipality-level coverage checked
- [x] VIIRS coverage checked
- [x] Stray-light-corrected VIIRS product selected
- [x] Common multi-sensor window fixed to 2017-2024

## Sentinel-2

- [x] Fast prototype used to verify feasibility
- [x] 2023 scale sensitivity checked
- [x] Final scale fixed to 100 m
- [x] Final 2017-2024 NDVI feature dataset built

## Sentinel-1

- [x] 2023 scale sensitivity checked
- [x] Final scale fixed to 100 m
- [x] Final 2017-2024 radar feature dataset built

## VIIRS

- [x] Annual `cf_cvg`-weighted radiance built
- [x] Final scale fixed to 500 m
- [x] Weighted vs unweighted sensitivity checked
- [x] Weighted specification retained
- [x] Final 2017-2024 VIIRS feature dataset built

## Modeling-data preparation

- [x] Demographic and all EO sources merged
- [x] Final integrated 2017-2024 dataset validated
- [x] One-year EO lags created
- [x] Main core sample fixed to 2018-2023 prediction origins
- [x] 2024 origin retained only as provisional 2026-target extension

---

# 14. Current checkpoint — 12 October 2026

## STOP POINT

**Data preparation, satellite feature engineering, sensitivity checks, data integration and EO lag construction are complete.**

The next session should start directly from **Exploratory Data Analysis**.

Do not repeat the satellite QC or feature-extraction phase unless a specific problem is discovered.

Main modeling file to use next:

```text
DATASET/processed/modeling_dataset_lagged_eo.csv
```

Main analysis sample:

- 552 observations;
- 92 municipalities;
- prediction origins 2018-2023;
- lagged EO predictors from 2017-2022;
- two-year future population-growth target.

The 2024-origin observations remain separate because their target depends on the estimated 2026 population.

---

# 15. Next session — EDA

The next step is to create an EDA script under:

```text
src/modeling/
```

The first EDA tasks are:

1. inspect the target distribution by prediction year;
2. summarize the demographic predictors;
3. summarize the lagged Sentinel-2, Sentinel-1 and VIIRS predictors;
4. calculate predictor-target correlations as descriptive diagnostics only;
5. inspect correlation and redundancy among EO features;
6. identify a compact, interpretable EO feature set for $M_1$;
7. check whether additional transformations or standardization are needed.

Important: simple correlations in the EDA are **not** evidence of predictive performance.

After EDA, proceed to:

$$
M_0:
\text{demographic baseline}
$$

versus

$$
M_1:
\text{demographic baseline}
+
\text{lagged EO features}
$$

using temporally valid out-of-sample evaluation.

---

# 16. Main question to keep fixed

The project should continue to answer one central question:

> **Do lagged Earth Observation indicators provide robust incremental predictive value for future municipal population decline beyond demographic history alone?**

The aim is not to maximize complexity, but to determine whether the satellite signal adds useful and defensible predictive information.
