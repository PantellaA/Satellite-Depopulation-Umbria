# Satellite-Based Early Warning of Depopulation in Umbria

# EO-Enhanced Demographic Vulnerability to Depopulation in Umbria

## Project purpose

This repository is the working record for a project developed for the
**Big Data for Official Statistics** course.

The project aims to build and validate an interpretable
**municipality-level composite indicator of vulnerability to future
population decline**, combining official demographic information with
lagged Earth Observation (EO) data.

The main research question is:

> **Can lagged Earth Observation information improve a demographic
> vulnerability indicator's ability to identify municipalities that
> subsequently experience larger population decline?**

The final product is therefore a **composite vulnerability indicator**,
not a machine-learning model. Predictive models are used as preliminary
screening and validation tools.

Three specifications are considered:

- a demographic-only vulnerability index;
- a primary EO-enhanced index using lagged VIIRS nighttime lights;
- an extended EO-enhanced index additionally including Sentinel-2 NDVI
  and Sentinel-1 VH as exploratory territorial-context indicators.

Future two-year population change remains outside index construction and
is used as an external validation criterion:

\[
y_{i,t}^{(2)}
=
\log(Pop_{i,t+2})-\log(Pop_{i,t})
\]

Satellite variables are treated as indirect territorial proxies and not
as direct measures of population, abandonment or causal drivers of
depopulation.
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

# 13. EDA and predictive screening

EDA confirmed strong redundancy among several EO variables.

The compact EO feature set retained for preliminary predictive analysis was:

- Sentinel-2 summer NDVI mean;
- Sentinel-1 VH annual mean;
- VIIRS weighted annual mean.

OLS, Ridge and Random Forest were used as preliminary checks of whether
lagged EO information contains incremental predictive information beyond
demographic history.

Overall MAE improvement of compact EO specifications:

- OLS: about +1.95%;
- Ridge: about +2.02%;
- Random Forest: about +2.80%.

These results provide preliminary evidence of incremental EO information,
but predictive modeling is not the final project output.

---

# 14. EO level-versus-change analysis

Annual EO changes were tested as possible dynamic early-warning signals.

Analysis sample:

- 460 observations;
- 92 municipalities;
- prediction origins 2019-2023.

Main results:

| Sensor | Pooled level | Within municipality | Two-way FE | Two-way FE change |
|---|---:|---:|---:|---:|
| Sentinel-2 NDVI | -0.2666 | -0.1137 | -0.0174 | -0.0617 |
| Sentinel-1 VH | -0.2738 | -0.0669 | -0.0302 | -0.0863 |
| VIIRS | +0.2208 | +0.0098 | -0.0704 | -0.0365 |

Annual changes also showed weak and unstable signs across years.

Decision:

> Annual EO changes are not included in the primary composite index.

EO information is interpreted mainly as **structural territorial context**
rather than as a stable annual deterioration signal.

---

# 15. Composite-index construction

All main components are standardized separately within each year.

Higher values always indicate higher relative vulnerability among the
92 Umbrian municipalities.

## Demographic component

Structural fragility:

\[
SF_{i,t}=-z(\log Pop_{i,t})
\]

Demographic momentum:

\[
DM_{i,t}
=
z\left[
\frac{-z(g^{(1)}_{i,t})-z(g^{(2)}_{i,t})}{2}
\right]
\]

Demographic Risk Index:

\[
DRI_{i,t}
=
z\left[
\frac{SF_{i,t}+DM_{i,t}}{2}
\right]
\]

## Primary EO-enhanced index

VIIRS is used as the primary EO component:

\[
EOI_{i,t}=-z(VIIRS_{i,t-1})
\]

Final index:

\[
Index_{i,t}
=
z\left[
0.5DRI_{i,t}+0.5EOI_{i,t}
\right]
\]

The label `core` used in the code is only a working label.
In the written project this specification is referred to as the
**EO-enhanced demographic vulnerability index**.

## Extended EO specification

The exploratory extension also includes Sentinel-2 NDVI and Sentinel-1 VH.

Their orientation is empirically informed and should not be interpreted
as universal or causal.

---

# 16. Index validation

Main validation sample:

- 552 municipality-year observations;
- 92 municipalities;
- prediction origins 2018-2023.

2024 is evaluated separately because its target ends in the estimated
2026 population.

## Overall results

| Index | Pearson | Spearman | AUC |
|---|---:|---:|---:|
| Demographic-only | -0.2692 | -0.2774 | 0.5384 |
| EO-enhanced | -0.2843 | -0.3071 | 0.5510 |
| Extended EO-enhanced | -0.3262 | -0.3174 | 0.5747 |

The EO-enhanced specification therefore shows a modest improvement over
the demographic-only index.

For the main EO-enhanced index, mean future two-year population change is:

- lowest-risk quintile: about -0.65%;
- highest-risk quintile: about -2.02%.

Thus municipalities classified as more vulnerable subsequently experience
larger average population decline.

## Cluster bootstrap

Municipalities were resampled as clusters.

For the EO-enhanced index relative to DRI:

- mean Spearman improvement: +0.0296;
- 95% bootstrap interval: [-0.0092, 0.0662];
- probability of improvement: 0.937.

The evidence is favorable but not definitive because the bootstrap
interval still includes zero.

---

# 17. Sensitivity and robustness

The primary specification remains:

\[
50\% \text{ demographic block}
+
50\% \text{ EO block}
\]

with year-specific z-score normalization.

Sensitivity checks considered:

- 70% demographic / 30% EO;
- 30% demographic / 70% EO;
- min-max normalization with 50/50 weights.

Relative to the baseline:

- yearly rank correlations are approximately 0.970-0.995;
- top-20% overlap is approximately 0.865-0.947.

All alternative specifications preserve the expected negative association
with future population growth.

Therefore the substantive conclusions are robust to reasonable changes
in normalization and weighting.

The main specification is not re-optimized on these results.

---

# 18. Current interpretation

The current evidence supports the following cautious conclusion:

> **A demographic vulnerability index identifies municipalities that
> subsequently experience larger population decline, while adding lagged
> Earth Observation information — especially nighttime lights — provides
> a modest but broadly consistent improvement in this ordering.**

The EO contribution appears mainly structural and territorial rather than
a stable annual deterioration signal.

The project does not claim that EO variables directly measure population
decline or that the observed relationships are causal.

---

# 19. Current checkpoint — 14 October 2026

Completed:

- [x] demographic panel and target;
- [x] municipality boundaries;
- [x] satellite QC;
- [x] Sentinel-1, Sentinel-2 and VIIRS feature engineering;
- [x] lagged EO panel;
- [x] EDA;
- [x] preliminary OLS / Ridge / Random Forest analysis;
- [x] EO level-versus-change analysis;
- [x] composite-index construction;
- [x] internal validation;
- [x] municipality-cluster bootstrap;
- [x] weighting and normalization robustness analysis.

Primary specification:

```text
Demographic vulnerability + lagged VIIRS

## Territorial interpretation completed

The final territorial-analysis phase was completed using the 2024
EO-enhanced vulnerability index.

The analysis focused on:

- the municipalities with the highest vulnerability scores;
- changes in ranking after adding VIIRS to the demographic component;
- changes in relative vulnerability ranking between 2018 and 2024;
- presentation-ready territorial maps.

### Highest-vulnerability municipalities in 2024

The ten municipalities with the highest EO-enhanced vulnerability scores are:

1. Poggiodomo
2. Vallo di Nera
3. Sant'Anatolia di Narco
4. Scheggino
5. Parrano
6. Costacciaro
7. Polino
8. Montecchio
9. Monteleone di Spoleto
10. Porano

The highest score is observed for Poggiodomo:

\[
Index = 2.570
\]

### Effect of adding VIIRS

Adding lagged VIIRS information does not simply reproduce the demographic
ranking.

Largest upward ranking shifts:

- Preci: +22 positions;
- Cascia: +17;
- Nocera Umbra: +17;
- Lisciano Niccone: +17;
- Allerona: +16.

Largest downward ranking shifts:

- Giove: -57 positions;
- Citerna: -28;
- Trevi: -26;
- San Gemini: -20;
- Fossato di Vico: -18.

This shows that EO information meaningfully reclassifies some
municipalities rather than uniformly increasing or decreasing
vulnerability.

### Relative evolution from 2018 to 2024

Largest increases in relative vulnerability rank include:

- Porano: rank 57 -> 10;
- Paciano: 49 -> 23;
- Alviano: 39 -> 16;
- Montecastrilli: 63 -> 44;
- San Gemini: 79 -> 61.

Largest decreases include:

- Preci: rank 7 -> 53;
- Lisciano Niccone: 23 -> 52;
- Campello sul Clitunno: 24 -> 48;
- Cascia: 15 -> 38;
- Montegabbione: 5 -> 28.

These changes must be interpreted as **relative changes within Umbria**.
Because the index is standardized separately within each year, a change
in ranking does not necessarily imply an equivalent change in absolute
vulnerability.

### Final territorial outputs

Tables:

```text
outputs/tables/territorial_ranking_2024.csv
outputs/tables/territorial_eo_rank_shifts_2024.csv
outputs/tables/territorial_rank_evolution_2018_2024.csv
outputs/tables/territorial_summary_final.csv