# EO-Enhanced Demographic Vulnerability to Depopulation in Umbria

## Project overview

This repository contains the code, processed data and outputs for a project developed for the **Big Data for Official Statistics** course.

The project investigates whether Earth Observation (EO) information can enrich traditional official demographic statistics when the objective is to identify municipalities that are relatively more vulnerable to future population decline.

The study focuses on all **92 municipalities of Umbria** and combines:

- official municipal population data from ISTAT;
- Sentinel-2 optical imagery;
- Sentinel-1 SAR imagery;
- VIIRS nighttime lights;
- municipality boundaries from ISTAT.

The main research question is:

> **Can lagged Earth Observation information improve a demographic vulnerability indicator's ability to identify municipalities that subsequently experience larger population decline?**

The final product is an **interpretable composite vulnerability indicator**. Predictive models are used as screening and validation tools, not as the final output.

Three indicator specifications are considered:

1. **Demographic Risk Index (DRI)** — demographic information only;
2. **EO-enhanced index (Core)** — demographic vulnerability plus lagged VIIRS nighttime lights;
3. **Extended EO-enhanced index** — demographic vulnerability plus VIIRS, Sentinel-2 NDVI and Sentinel-1 VH.

Future population change is **not used to construct the indices**. It is kept outside the index and used as an external validation criterion.

---

# 1. Conceptual and hierarchical design

The indicator is built following a hierarchical logic:

$$
\text{Conceptual model}
\rightarrow
\text{Variables}
\rightarrow
\text{Dimensions}
\rightarrow
\text{Basic indicators}
\rightarrow
\text{Composite indicator}
$$

This structure is important because the project does not treat the final index as an arbitrary mathematical combination of variables. Each observed quantity is included because it represents a specific component of the conceptual model.

## 1.1 Conceptual model

The phenomenon of interest is:

> **municipal vulnerability to future population decline**

The objective is not to measure population decline that has already happened, but to build a relative indicator at time $t$ and verify whether municipalities with higher vulnerability subsequently experience larger population losses over the following two years.

For municipality $i$ and prediction origin $t$, future demographic change is measured as:

$$
y_{i,t}^{(2)} = \log\left(\text{Pop}_{i,t+2}\right) - \log\left(\text{Pop}_{i,t}\right)
$$

A more negative value indicates a larger subsequent population decline.

## 1.2 Variables and dimensions

The conceptual model is organized into two main information blocks.

| Variable / block | Dimension | Basic indicator | Interpretation |
|---|---|---|---|
| Demographic vulnerability | Structural fragility | $\log(\text{Pop}_t)$ | Smaller municipalities are treated as structurally more fragile |
| Demographic vulnerability | Demographic momentum | 1-year population growth | Recent decline increases vulnerability |
| Demographic vulnerability | Demographic momentum | 2-year population growth | Persistent recent decline increases vulnerability |
| EO territorial context | Nighttime-light intensity | VIIRS weighted annual radiance at $t-1$ | Lower nighttime-light intensity is interpreted as higher territorial vulnerability |
| EO territorial context — exploratory | Vegetation / surface context | Sentinel-2 summer NDVI at $t-1$ | Used only in the extended exploratory specification |
| EO territorial context — exploratory | Radar surface context | Sentinel-1 VH annual mean at $t-1$ | Used only in the extended exploratory specification |

The **Core index** deliberately uses only VIIRS in the EO block because its polarity is easier to justify substantively. Sentinel-2 NDVI and Sentinel-1 VH are retained only in the **Extended** specification because their relationship with demographic vulnerability is more context-dependent.

## 1.3 From basic indicators to composite indices

All components are standardized **within each year** across the 92 Umbrian municipalities.

For a generic variable $x$:

$$
z_{i,t} = \frac{x_{i,t} - \bar{x}_t}{s_t}
$$

Therefore the final index has a **relative interpretation**:

- values around 0 indicate vulnerability close to the regional average in that year;
- positive values indicate above-average vulnerability;
- negative values indicate below-average vulnerability.

The index is not a probability and is not bounded between $-1$ and $+1$.

The hierarchy is:

$$
\text{Basic demographic indicators}
\rightarrow
\text{SF},\ \text{DM}
\rightarrow
\text{DRI}
$$

and then:

$$
\text{DRI} + \text{EO}
\rightarrow
\text{EO-enhanced vulnerability index}
$$

The exact formulas are reported in Section 11.

## 1.4 Normative choices

Composite-indicator construction necessarily involves explicit methodological choices. In this project the main choices are:

- using municipal population size as a structural-fragility component;
- orienting negative demographic growth toward higher vulnerability;
- orienting lower VIIRS radiance toward higher vulnerability;
- assigning equal weight to the demographic and EO blocks in the primary specification;
- standardizing components separately within each year;
- treating NDVI and VH as exploratory rather than primary EO components.

These choices are not presented as universal truths. They are made explicit and are later checked through validation and sensitivity analysis.

---

# 2. Big Data and Official Statistics perspective

The project integrates **traditional official demographic statistics** with **Earth Observation data** to produce a richer municipality-level representation of demographic vulnerability.

The traditional statistical component is based on official ISTAT municipal population data, while the additional information comes from satellite sources:

- Sentinel-2 optical imagery;
- Sentinel-1 SAR imagery;
- VIIRS nighttime lights.

The analytical framework is therefore:

$$
\text{Official demographic statistics}
+
\text{Earth Observation data}
\rightarrow
\text{EO-enhanced territorial vulnerability indicator}
$$

Earth Observation is used to complement, not replace, official statistics.

The satellite variables are treated as indirect territorial proxies:

- VIIRS nighttime lights provide information about nighttime activity and settlement intensity;
- Sentinel-2 NDVI provides information about vegetation and land-surface characteristics;
- Sentinel-1 VH backscatter provides information about surface and structural characteristics.

These variables are not interpreted as direct measures of population or depopulation.

The project therefore evaluates whether non-traditional digital data can add useful information to an official-statistics baseline while preserving interpretability, temporal consistency and transparent methodological choices.

---

# 3. Study area

The analysis covers all **92 municipalities of Umbria**:

- 59 municipalities in the Province of Perugia;
- 33 municipalities in the Province of Terni.

Municipalities are identified primarily through the official ISTAT municipality code.

For EO aggregation, the project uses the **2026 ISTAT municipality boundaries** as a fixed spatial reference for all years. This keeps spatial support constant through time.

Processed boundary file:

```text
DATASET/processed/umbria_municipalities_2026.geojson
```

Boundary checks:

- municipalities: 92;
- Perugia municipality codes (`054xxx`): 59;
- Terni municipality codes (`055xxx`): 33;
- invalid geometries: 0;
- missing geometries: 0.

---

# 4. Demographic data

## 4.1 Population panel

Official ISTAT municipal population data were assembled for:

$$
2014\text{–}2026
$$

The balanced panel contains:

$$
92 \times 13 = 1196
$$

municipality-year observations.

Sources:

- historical municipal files for 2014-2019;
- POSAS annual files for 2019-2026.

Processed output:

```text
DATASET/processed/umbria_population_2014_2026.csv
```

Validation:

- rows: 1196;
- municipalities: 92;
- years: 2014-2026;
- 92 municipalities in every year;
- duplicate municipality-year rows: 0;
- missing population values: 0.

The 2026 population value is explicitly treated as an **estimate**.

## 4.2 2019 consistency check

The year 2019 is available in both the historical and POSAS sources, so the two values were compared municipality by municipality.

Results:

- municipalities compared: 92;
- exact matches: 92;
- mean difference: 0;
- maximum absolute difference: 0.

Output:

```text
outputs/tables/check_2019_historical_vs_posas.csv
```

No discontinuity in total municipal population was detected between the two sources.

---

# 5. Prediction target and demographic predictors

The external validation target is cumulative two-year log population growth:

$$
y_{i,t}^{(2)} = \log\left(\text{Pop}_{i,t+2}\right) - \log\left(\text{Pop}_{i,t}\right)
$$

The corresponding two-year percentage change, annualized log growth, target year and future population value are also stored.

The compact demographic predictor set is:

$$
\log\left(\text{Pop}_{i,t}\right)
$$

$$
g_{i,t}^{(1)} = \log\left(\text{Pop}_{i,t}\right) - \log\left(\text{Pop}_{i,t-1}\right)
$$

$$
g_{i,t}^{(2)} = \log\left(\text{Pop}_{i,t}\right) - \log\left(\text{Pop}_{i,t-2}\right)
$$

The demographic baseline is intentionally small and interpretable so that the incremental contribution of EO information remains measurable.

Modeling-base output:

```text
DATASET/processed/modeling_base_2017_2024.csv
```

The complete 2017-2024 modeling base contains:

- 736 municipality-year rows;
- 92 municipalities;
- 0 duplicate municipality-year rows;
- 0 missing modeling variables.

The 2024 prediction origin is treated separately because its future target uses the estimated 2026 population.

---

# 6. Earth Observation data and feature engineering

The project uses three EO sources:

1. **Sentinel-2** optical imagery;
2. **Sentinel-1** SAR imagery;
3. **VIIRS** nighttime lights.

A feasibility and quality-control phase was completed before final feature construction.

The common multi-sensor window is:

$$
\boxed{2017\text{–}2024}
$$

corresponding to a maximum of:

$$
92 \times 8 = 736
$$

municipality-year EO observations.

The year 2016 is excluded because Sentinel-2 temporal density is weak in several small and mountainous municipalities, despite complete spatial coverage.

## 6.1 Sentinel-2

Collection:

```text
COPERNICUS/S2_SR_HARMONIZED
```

Main preprocessing:

- scene-level cloud filtering;
- SCL-based masking;
- terrestrial SCL classes 4 and 5 retained;
- clouds, shadows, snow, water and defective pixels excluded;
- NDVI computed from bands B8 and B4;
- annual median and summer median composites;
- summer defined as June-August.

Final municipality-level features include:

```text
s2_ndvi_annual_mean
s2_ndvi_annual_median
s2_ndvi_summer_mean
s2_ndvi_summer_median
```

A 2023 scale-sensitivity analysis compared 50 m, 100 m and 250 m aggregation scales.

For 50 m versus 100 m:

- correlation: approximately 0.9999;
- mean absolute NDVI difference: approximately 0.001.

Final choice:

$$
\boxed{100\ \text{m}}
$$

This preserves municipality-level NDVI very closely while reducing computational cost.

## 6.2 Sentinel-1

Collection:

```text
COPERNICUS/S1_GRD
```

Main filters:

- acquisition mode: IW;
- VV polarization;
- VH polarization.

The GRD backscatter values are handled in dB. A low-backscatter edge mask removes VV values below $-30$ dB.

Final features include annual municipality-level summaries of:

- VV;
- VH;
- VV - VH.

A 2023 scale-sensitivity analysis again compared 50 m, 100 m and 250 m.

For 50 m versus 100 m:

- VV correlation: 0.999015;
- VH correlation: 0.999306;
- VV-VH correlation: 0.999076.

Final choice:

$$
\boxed{100\ \text{m}}
$$

## 6.3 VIIRS nighttime lights

Collection:

```text
NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG
```

VIIRS monthly radiance is aggregated at approximately 500 m.

Monthly radiance is weighted using the `cf_cvg` band:

$$
R_{\text{annual}} = \frac{\sum_{m} R_m \cdot cf_m}{\sum_{m} cf_m}
$$

Final radiance variables:

```text
viirs_rad_annual_weighted_mean
viirs_rad_annual_weighted_median
```

The weighted annual signal was compared with a simple unweighted monthly average.

For the spatial mean:

- correlation: 0.999955;
- mean absolute difference: 0.010688.

The `cf_cvg`-weighted specification is retained because it gives a more defensible treatment of unequal monthly observation coverage while leaving the municipal signal almost unchanged.

---

# 7. Integrated dataset and temporal design

Demographic, Sentinel-1, Sentinel-2 and VIIRS data are merged by:

```text
codice_comune
anno
```

Main integrated output:

```text
DATASET/processed/final_modeling_dataset_2017_2024.csv
```

Validation:

- rows: 736;
- municipalities: 92;
- years: 2017-2024;
- duplicate municipality-year rows: 0;
- missing final satellite features: 0.

## 7.1 Lagged EO specification

The main analysis uses **one-year-lagged EO information**:

$$
\text{EO}_{i,t-1} \rightarrow \Delta\text{Pop}_{i,t:t+2}
$$

Example:

```text
EO year:                 2019
Population origin year: 2020
Future target year:     2022
```

This design avoids using satellite information collected during the same calendar year in which the target interval begins.

Lagged output:

```text
DATASET/processed/modeling_dataset_lagged_eo.csv
```

The usable lagged dataset contains:

- 644 rows;
- 92 municipalities;
- years 2018-2024.

The main validation sample excludes the provisional 2024 target:

$$
92 \times 6 = 552
$$

municipality-year observations for prediction origins 2018-2023.

## 7.2 Temporal validation

A random train/test split is not used.

The data contain repeated observations of the same municipalities, temporal dependence and overlapping two-year targets. Predictive evaluation therefore uses temporally ordered validation.

The purpose is to approximate the real analytical question:

> using information available before the future population change is observed, does EO add useful information beyond demographic history?

---

# 8. Data quality and methodological soundness

Data quality is treated as a central part of the analytical pipeline rather than as a final diagnostic step.

Following the course framework, the project considers several dimensions of statistical quality, including validity, reliability, reproducibility, comparability, parsimony and interpretability.

The available data do not allow the absolute measurement accuracy of every EO-derived variable to be established against a unique “true” value. Therefore, data quality is assessed through internal consistency checks, completeness, coverage, sensitivity analyses and reproducibility of the processing pipeline.

## Demographic data quality

The municipal population panel was checked for completeness and consistency before any modeling or indicator construction.

The final panel contains all 92 Umbrian municipalities for every year from 2014 to 2026:

$$
92 \times 13 = 1196
$$

municipality-year observations.

The following checks were satisfied:

| Quality check | Result |
|---|---:|
| Municipalities per year | 92 |
| Duplicate municipality-year observations | 0 |
| Missing population values | 0 |
| Years covered | 2014-2026 |
| Total municipality-year observations | 1196 |

An additional consistency check was possible for 2019 because total municipal population was available from both the historical ISTAT source and POSAS.

The comparison produced:

$$
92/92
$$

exact municipality-level matches, with mean difference equal to 0 and maximum absolute difference equal to 0.

This provides evidence of consistency between the two demographic sources at their point of overlap.

The 2026 population value is an estimate and is therefore explicitly distinguished from the fully observed historical population values. Analyses whose future target depends on 2026 are treated as provisional.

## Geospatial data quality

Municipality boundaries were checked before being used for Earth Observation aggregation.

The processed spatial dataset contains all 92 municipalities:

- 59 in the Province of Perugia;
- 33 in the Province of Terni;
- 0 missing geometries;
- 0 invalid geometries.

Official ISTAT municipality codes are used as the main geographic identifier for joins between demographic, spatial and EO data.

A single 2026 boundary layer is used for all years in order to maintain constant spatial support through time.

## Earth Observation coverage

Satellite data were not assumed to be automatically suitable for municipal analysis.

A dedicated feasibility and quality-control phase was carried out before final feature extraction.

For Sentinel-2, 2016 was excluded from the common multi-sensor period because some small and mountainous municipalities had low temporal observation density, despite complete spatial coverage.

The final common EO period was therefore defined as:

$$
2017\text{–}2024
$$

For the final feature datasets:

| EO source | Rows | Municipalities | Years | Missing final features |
|---|---:|---:|---:|---:|
| Sentinel-2 | 736 | 92 | 2017-2024 | 0 |
| Sentinel-1 | 736 | 92 | 2017-2024 | 0 |
| VIIRS | 736 | 92 | 2017-2024 | 0 |

This ensures that the three EO sources have matching municipality-year coverage before integration.

## Sensitivity to spatial aggregation

The spatial aggregation scale of the satellite variables was explicitly checked rather than chosen arbitrarily.

For Sentinel-2, municipality-level NDVI at 50 m and 100 m was almost identical:

$$
\rho \approx 0.9999
$$

with mean absolute difference of approximately 0.001.

For Sentinel-1, correlations between 50 m and 100 m aggregation were also extremely high:

$$
\rho_{\text{VV}} = 0.999015
$$

$$
\rho_{\text{VH}} = 0.999306
$$

$$
\rho_{\text{VV-VH}} = 0.999076
$$

The final 100 m aggregation scale therefore represents a parsimonious choice: it strongly preserves municipality-level information while reducing computational cost.

For VIIRS, the aggregation scale is set to 500 m because its native information content is already substantially coarser than Sentinel-1 and Sentinel-2.

## VIIRS observation-quality weighting

Monthly VIIRS radiance is weighted using the `cf_cvg` band, which represents cloud-free observation coverage.

The annual radiance is computed as:

$$
R_{\text{annual}} = \frac{\sum_{m} R_m \cdot cf_m}{\sum_{m} cf_m}
$$

The weighted annual signal was compared with an unweighted monthly average.

For municipality-level spatial mean radiance:

$$
\rho = 0.999955
$$

and the mean absolute difference was approximately 0.0107.

The weighted version is retained because it explicitly accounts for unequal observation coverage while leaving the municipality-level signal almost unchanged.

## Temporal consistency and data leakage

Temporal quality is also important because the project evaluates vulnerability to future population decline.

The primary specification therefore uses lagged Earth Observation information:

$$
\text{EO}_{t-1} \rightarrow \text{Population change}_{t:t+2}
$$

This guarantees that the EO information used to construct the vulnerability indicator is available before the demographic outcome being used for validation.

The resulting lagged dataset contains 644 municipality-year observations for 2018-2024.

The main validation sample contains:

$$
92 \times 6 = 552
$$

observations for 2018-2023.

The 2024 origin is kept separate because its two-year target ends in the estimated 2026 population.

## Reliability and reproducibility

The analytical pipeline is implemented through separate Python scripts for demographic processing, geospatial checks, satellite quality control, feature construction, modeling and composite-index construction.

Processed datasets and analytical outputs are stored separately from raw data.

Fixed processing rules are used for:

- municipality identification;
- EO filtering;
- temporal aggregation;
- spatial aggregation;
- lag construction;
- annual standardization;
- index construction.

This makes the analytical procedure repeatable and allows the same checks to be rerun after changes to the code or data.

Sensitivity analyses are also used to evaluate whether important conclusions depend strongly on arbitrary analytical choices.

## Comparability and parsimony

Comparability is supported by applying the same definitions to all municipalities within each year and by maintaining a common spatial and temporal structure.

The final composite indices use annual standardization:

$$
z_{i,t} = \frac{x_{i,t} - \bar{x}_t}{s_t}
$$

so municipalities are compared relative to the same regional distribution within each year.

Parsimony is explicitly considered throughout the project.

Highly redundant EO variables are not all included in the final specification. Predictive screening led to a compact set of representative EO variables, and the primary composite indicator uses only VIIRS in the EO block.

The Extended specification including NDVI and VH is retained only as an exploratory comparison.

## Interpretation of data quality

The quality-control procedure does not imply that the data are free from measurement error or uncertainty.

Instead, the project aims to ensure that:

1. the data are sufficiently complete for the intended municipal analysis;
2. the different sources can be integrated consistently;
3. major processing choices do not produce unstable results;
4. the temporal design avoids information leakage;
5. the final indicator remains transparent, interpretable and reproducible.

These controls are particularly important because Earth Observation variables are indirect territorial proxies and not direct demographic measurements.

---

# 9. Predictive screening

Predictive modeling is used as a preliminary test of incremental EO information.

EDA showed strong redundancy among several EO variables. A compact EO feature set was therefore retained:

- Sentinel-2 summer NDVI mean;
- Sentinel-1 VH annual mean;
- VIIRS weighted annual mean.

For the continuous two-year population-growth target, three supervised models were evaluated:

- OLS;
- Ridge regression;
- Random Forest.

Overall out-of-sample improvements from adding the compact EO feature set to the demographic baseline were:

| Model | MAE improvement | RMSE improvement |
|---|---:|---:|
| OLS | 1.95% | 0.60% |
| Ridge | 2.02% | 0.65% |
| Random Forest | 2.80% | 1.47% |

The improvement is **modest**, and it is not uniform across all validation years.

The purpose of these models is not to select a final black-box predictor. They are used to check whether EO variables contain incremental out-of-sample information before constructing the composite index.

## 9.1 Logistic decline classification

A secondary classification analysis defines:

$$
\text{Decline}_{i,t} = \mathbf{1}\left\lbrace y_{i,t}^{(2)} < 0 \right\rbrace
$$

and compares the same two predictor blocks used in the regression analysis:

- **M0**: demographic predictors only;
- **M1**: demographic predictors plus the compact lagged EO feature set.

The same temporally ordered validation years are used: 2020, 2021, 2022 and 2023.

| Test year | M0 AUC | M1 AUC | M1 - M0 |
|---|---:|---:|---:|
| 2020 | 0.5375 | 0.4284 | -0.1091 |
| 2021 | 0.4194 | 0.4408 | +0.0214 |
| 2022 | 0.4494 | 0.5152 | +0.0658 |
| 2023 | 0.5508 | 0.6446 | +0.0937 |
| **Overall** | **0.4935** | **0.5148** | **+0.0213** |

![Logistic AUC by validation year](outputs/figures/logistic_auc_by_year.png)

The classification evidence is weak overall but shows a small positive EO contribution in ranking decline risk, especially in the more recent validation years.

At the default 0.5 probability threshold, both models classify all out-of-sample observations as decline, giving balanced accuracy 0.50, sensitivity 1.00 and specificity 0.00. This reflects the strong class imbalance in the validation sample and confirms that binary classification is only a secondary diagnostic. The continuous target and the relative vulnerability ranking remain the primary analytical framework.

---

# 10. EO temporal-change analysis

Annual EO changes were also tested to determine whether they behave as dynamic early-warning signals.

Analysis sample:

- 460 observations;
- 92 municipalities;
- prediction origins 2019-2023.

The main comparison considered pooled level associations, within-municipality associations and two-way fixed-effect specifications.

| Sensor | Pooled level | Within municipality | Two-way FE | Two-way FE change |
|---|---:|---:|---:|---:|
| Sentinel-2 NDVI | -0.2666 | -0.1137 | -0.0174 | -0.0617 |
| Sentinel-1 VH | -0.2738 | -0.0669 | -0.0302 | -0.0863 |
| VIIRS | +0.2208 | +0.0098 | -0.0704 | -0.0365 |

Annual changes showed weaker and less stable relationships than EO levels.

Therefore:

> **Annual EO changes are not included in the primary composite index.**

EO is interpreted mainly as **structural territorial context**, rather than as a stable year-to-year deterioration signal.

---

# 11. Composite-index construction

All components are standardized within year. Higher final values always indicate higher **relative vulnerability** among the 92 municipalities in that year.

## 11.1 Structural fragility

$$
\text{SF}_{i,t} = -z\left(\log \text{Pop}_{i,t}\right)
$$

Smaller population size therefore corresponds to higher structural fragility.

## 11.2 Demographic momentum

$$
\text{DM}_{i,t} = z\left[\frac{-z\left(g_{i,t}^{(1)}\right) - z\left(g_{i,t}^{(2)}\right)}{2}\right]
$$

More negative recent population growth corresponds to higher vulnerability.

## 11.3 Demographic Risk Index

$$
\text{DRI}_{i,t} = z\left[\frac{\text{SF}_{i,t} + \text{DM}_{i,t}}{2}\right]
$$

This is the demographic-only benchmark.

## 11.4 Primary EO component

For the Core specification:

$$
\text{EOI}_{i,t} = -z\left(\text{VIIRS}_{i,t-1}\right)
$$

Lower lagged nighttime-light intensity is therefore oriented toward higher vulnerability.

## 11.5 EO-enhanced Core index

$$
\text{Core}_{i,t} = z\left[0.5\,\text{DRI}_{i,t} + 0.5\,\text{EOI}_{i,t}\right]
$$

The 50/50 weighting is deliberately simple and transparent.

## 11.6 Extended EO specification

The exploratory EO block also includes lagged Sentinel-2 NDVI and Sentinel-1 VH:

$$
\text{EOI}^{\text{ext}}_{i,t} = z\left[\frac{-z\left(\text{VIIRS}_{i,t-1}\right) + z\left(\text{NDVI}_{i,t-1}\right) + z\left(\text{VH}_{i,t-1}\right)}{3}\right]
$$

and:

$$
\text{Extended}_{i,t} = z\left[0.5\,\text{DRI}_{i,t} + 0.5\,\text{EOI}^{\text{ext}}_{i,t}\right]
$$

The NDVI and VH polarities are empirically informed and are **not interpreted as universal or causal**. For this reason, the Core specification remains the primary index even though the Extended version performs slightly better empirically.

Processed output:

```text
DATASET/processed/depopulation_composite_indices_2018_2024.csv
```

---

# 12. Index validation

The main validation sample contains:

- 552 municipality-year observations;
- 92 municipalities;
- prediction origins 2018-2023.

The 2024 origin is evaluated separately because its target uses estimated 2026 population.

The central validation question is:

> **Do municipalities assigned higher vulnerability at time $t$ subsequently experience more negative population growth?**

Because higher vulnerability should correspond to more negative future growth, negative Pearson and Spearman correlations are expected.

## 12.1 Overall validation

| Index | Pearson | Spearman | AUC |
|---|---:|---:|---:|
| Demographic-only DRI | -0.2692 | -0.2774 | 0.5384 |
| EO-enhanced Core | -0.2843 | -0.3071 | 0.5510 |
| Extended EO-enhanced | **-0.3262** | **-0.3174** | **0.5747** |

The Extended specification gives the strongest empirical association with future decline.

However, the **Core remains the primary specification** because it is more parsimonious and relies on the more directly interpretable VIIRS polarity.

For the Core index, mean future two-year population change is approximately:

- lowest-risk quintile: **-0.64%**;
- highest-risk quintile: **-1.97%**.

Municipalities classified as more vulnerable therefore experience larger subsequent average population losses.

![Index validation by vulnerability quintile](outputs/figures/index_validation_quintiles.png)

## 12.2 Population-size benchmark and incremental VIIRS information

A simple benchmark based only on structural population size was added to test whether the EO-enhanced index provides information beyond a very parsimonious demographic signal.

The benchmark uses the same annual structural-fragility component already included in the DRI:

$$
\text{SF}_{i,t} = -z_t\left(\log\left(\text{Pop}_{i,t}\right)\right)
$$

Results on the main 2018-2023 validation sample are:

| Indicator | Pearson | Spearman | AUC |
|---|---:|---:|---:|
| Population size only | -0.3018 | **-0.3087** | 0.5134 |
| Demographic-only DRI | -0.2692 | -0.2774 | 0.5384 |
| EO-enhanced Core | -0.2843 | **-0.3071** | 0.5510 |
| Extended EO-enhanced | **-0.3262** | **-0.3174** | **0.5747** |

The result is important for interpretation. Population size alone is already a strong rank benchmark: its Spearman correlation with future population growth (-0.3087) is essentially the same as the Core index (-0.3071). Therefore, the Core result should not be interpreted as evidence that VIIRS adds a large amount of independent predictive information beyond municipality size.

At the same time, the Core improves binary decline discrimination relative to population size alone:

$$
\text{AUC}: 0.5134 \rightarrow 0.5510
$$

To quantify how much of the VIIRS signal is distinct from municipality size, VIIRS was also evaluated conditional on $\log(\text{Pop})$ and year effects.

VIIRS is strongly associated with municipality size:

- Pearson correlation with $\log(\text{Pop})$: **0.5673**;
- Spearman correlation with $\log(\text{Pop})$: **0.6830**.

After controlling for municipality size and year, the remaining association with future growth is small:

- partial Pearson correlation: **0.0634**;
- partial rank correlation: **0.1099**.

The corresponding linear-model $R^2$ changes only from:

$$
0.1049 \rightarrow 0.1084
$$

when VIIRS is added to population size and year effects, for an incremental:

$$
\Delta R^2 = 0.0036
$$

The conclusion is therefore deliberately cautious: **VIIRS provides complementary territorial information, but a substantial part of its signal overlaps with structural municipality size and its independent short-term predictive contribution is limited.**

Outputs:

```text
outputs/tables/size_only_index_benchmark.csv
outputs/tables/viirs_increment_beyond_population_size.csv
```

## 12.3 Binary decline discrimination

AUC is used as a secondary validation measure to assess whether the indices distinguish municipalities that subsequently decline from those that do not.

The decline rate in the main validation sample is high, so AUC is more informative than raw classification accuracy.

The AUC values remain modest:

- DRI: 0.5384;
- Core: 0.5510;
- Extended: 0.5747.

The indicator should therefore not be described as a highly accurate classifier. Its main value is relative vulnerability ordering.

## 12.4 Cluster bootstrap

Municipalities are resampled as clusters so that repeated observations from the same municipality remain grouped.

For Core relative to DRI:

- observed Spearman improvement: +0.0297;
- bootstrap mean improvement: +0.0296;
- 95% bootstrap interval: [-0.0092, 0.0662];
- bootstrap probability of improvement: 0.937.

The evidence is favorable but not definitive because the interval includes zero.

---

# 13. Sensitivity and robustness

The primary specification uses:

$$
50\%\ \text{demographic block} + 50\%\ \text{EO block}
$$

with year-specific z-score normalization.

Sensitivity checks considered:

- 70% demographic / 30% EO;
- 30% demographic / 70% EO;
- min-max normalization with 50/50 weights.

Relative to the primary specification:

- yearly rank correlations are approximately 0.970-0.995;
- top-20% overlap is approximately 0.865-0.947.

The main territorial ordering is therefore stable under reasonable changes in weighting and normalization.

The primary specification is not re-optimized based on these results.

---

# 14. Territorial interpretation

The 2024 index is used for territorial interpretation, while remembering that its future 2026 target is provisional.

The ten municipalities with the highest Core vulnerability scores in 2024 are:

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

Poggiodomo has the highest 2024 Core score:

$$
\text{Core} = 2.570
$$

![EO-enhanced vulnerability index in 2024](outputs/figures/map_eo_enhanced_index_2024_final.png)

Adding VIIRS does not simply reproduce the demographic ranking.

Largest upward shifts from DRI to Core in 2024 include:

- Preci: +22 positions;
- Cascia: +17;
- Nocera Umbra: +17;
- Lisciano Niccone: +17;
- Allerona: +16.

Largest downward shifts include:

- Giove: -57 positions;
- Citerna: -28;
- Trevi: -26;
- San Gemini: -20;
- Fossato di Vico: -18.

![Change in vulnerability ranking after adding EO](outputs/figures/map_eo_rank_shift_2024_final.png)

These movements show that the EO component changes the relative classification of some municipalities rather than uniformly shifting all scores.

Because indices are standardized separately within each year, changes through time must be interpreted as **changes in relative position within Umbria**, not as direct changes in an absolute vulnerability scale.

---

# 15. Main findings

The project supports five main conclusions.

1. **Municipality size is already a strong structural benchmark.**

   The population-size-only score reaches a Spearman correlation of -0.3087 with future two-year population growth, showing that structural scale alone contains substantial information about relative demographic vulnerability in Umbria.

2. **Lagged EO adds complementary information, but the independent contribution of VIIRS is modest.**

   The Core index reaches a Spearman correlation of -0.3071 and an AUC of 0.5510. Its rank association is essentially the same as the population-size-only benchmark, although decline discrimination improves relative to size alone.

3. **A substantial part of the VIIRS signal overlaps with municipality size.**

   VIIRS has a Spearman correlation of 0.6830 with $\log(\text{Pop})$. After controlling for population size and year effects, the partial rank association with future growth is only 0.1099 and the incremental $R^2$ is 0.0036.

4. **The Extended specification performs best empirically, but Core remains the primary indicator.**

   The Extended index reaches the strongest overall Pearson, Spearman and AUC values, but NDVI and VH polarities are more context-dependent and empirically informed. The Core therefore remains the more defensible primary specification.

5. **EO is more useful as structural territorial context than as a strong short-term forecasting signal.**

   EO levels show clearer relationships with future demographic outcomes than annual EO changes, while the additional predictive gain after controlling for structural size is limited.

The final interpretation is therefore deliberately cautious:

> **Municipality size already provides a strong demographic benchmark. Lagged Earth Observation — especially nighttime lights — adds modest complementary territorial information, but much of the VIIRS signal overlaps with structural population size. EO should therefore complement official statistics rather than be interpreted as a strong independent predictor of future depopulation.**

---

# 16. Limitations

The project has several important limitations.

- The analysis covers one Italian region and should not be interpreted as a nationally validated index.
- The number of municipalities is limited to 92.
- The validation horizon is relatively short.
- Consecutive two-year targets overlap in time, producing within-municipality dependence; the correlation between adjacent targets is approximately 0.54. Municipality-cluster bootstrap is therefore used for uncertainty assessment.
- Most municipality-year observations are in population decline, limiting binary discrimination.
- EO indicators are proxies and do not have direct demographic interpretations.
- The 2024 future target uses estimated 2026 population and is therefore treated as provisional.
- Equal weighting is a transparent normative choice rather than an estimated optimal weighting scheme.
- The results are associative and predictive, not causal.

These limitations are part of the interpretation of the indicator rather than problems to be hidden.

---

# 17. Repository structure

```text
Satellite-Depopulation-Umbria/
│
├── DATASET/
│   └── processed/
│       ├── umbria_population_2014_2026.csv
│       ├── umbria_municipalities_2026.geojson
│       ├── modeling_base_2017_2024.csv
│       ├── sentinel2_features_2017_2024.csv
│       ├── sentinel1_features_2017_2024.csv
│       ├── viirs_features_2017_2024.csv
│       ├── final_modeling_dataset_2017_2024.csv
│       ├── modeling_dataset_lagged_eo.csv
│       └── depopulation_composite_indices_2018_2024.csv
│
├── outputs/
│   ├── figures/
│   └── tables/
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
│   ├── modeling/
│   │   ├── check_target_distribution.py
│   │   ├── build_final_modeling_dataset.py
│   │   ├── prepare_modeling_features.py
│   │   ├── explore_modeling_dataset.py
│   │   ├── compare_baseline_satellite_models.py
│   │   ├── compare_ridge_models.py
│   │   ├── compare_random_forest_models.py
│   │   └── compare_logistic_models.py
│   │
│   └── index_construction/
│       ├── 01_analyze_eo_temporal_changes.py
│       ├── 02_build_composite_indices.py
│       ├── 03_validate_composite_indices.py
│       ├── 04_sensitivity_robustness.py
│       ├── 05_territorial_interpretation.py
│       ├── 06_finalize_territorial_outputs.py
│       └── 07_check_size_benchmark_viirs_increment.py
│
├── .gitignore
├── requirements.txt
├── requirements-lock.txt
└── README.md
```

Raw ISTAT source files and raw boundary files are intentionally excluded from version control.

---

# 18. Reproducibility

The project was developed with **Python 3.13.7**.

Create a virtual environment:

```powershell
python -m venv .venv
```

Activate it on Windows:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install the direct project dependencies:

```powershell
python -m pip install -r requirements.txt
```

To recreate the exact development environment used for the project:

```powershell
python -m pip install -r requirements-lock.txt
```

The processed analytical datasets stored under `DATASET/processed/` are sufficient to reproduce the downstream modeling, composite-index construction, validation and visualization stages.

Raw ISTAT demographic files and raw municipality boundary files are not redistributed in the repository and must be obtained separately from the original sources if the full pipeline is to be rebuilt from raw inputs.

Google Earth Engine authentication is required for satellite quality control and feature extraction.

Example:

```python
import ee

ee.Authenticate()
ee.Initialize(project="satellite-depopulation-umbria")
```

Users reproducing the project with their own Google Earth Engine account should replace the project identifier with a valid Earth Engine project they can access.

Tables and figures are stored under:

```text
outputs/tables/
outputs/figures/
```

The analytical pipeline should be run in the following logical order:

```text
demography
→ geospatial checks
→ satellite QC
→ satellite feature extraction
→ integrated modeling dataset
→ temporal predictive screening
→ logistic decline classification
→ index construction
→ validation
→ population-size benchmark and incremental VIIRS check
→ sensitivity analysis
→ territorial interpretation
```

---

# 19. Project status

Completed components:

- [x] demographic population panel;
- [x] demographic target construction;
- [x] municipality-boundary validation;
- [x] satellite feasibility and quality control;
- [x] Sentinel-1 feature engineering;
- [x] Sentinel-2 feature engineering;
- [x] VIIRS feature engineering;
- [x] integrated municipality-year dataset;
- [x] lagged EO design;
- [x] exploratory data analysis;
- [x] OLS predictive screening;
- [x] Ridge predictive screening;
- [x] Random Forest predictive screening;
- [x] Logistic decline classification;
- [x] EO level-versus-change analysis;
- [x] composite-index construction;
- [x] index validation;
- [x] population-size benchmark and incremental VIIRS check;
- [x] municipality-cluster bootstrap;
- [x] weighting and normalization sensitivity analysis;
- [x] territorial interpretation and final maps.

Primary specification:

```text
Demographic vulnerability + lagged VIIRS
```

Extended specification:

```text
Demographic vulnerability + lagged VIIRS + lagged NDVI + lagged VH
```

The primary focus remains the **interpretable EO-enhanced composite vulnerability indicator**, not predictive-model complexity.