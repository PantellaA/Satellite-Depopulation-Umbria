# Satellite-Based Early Warning of Depopulation in Umbria

## Project Overview

This project investigates whether satellite-derived indicators of territorial activity can improve the early prediction of population decline in small municipalities in Umbria, Italy, beyond what can be predicted from demographic history alone.

The project is developed for the **Big Data for Official Statistics** course and combines:

- official population data from ISTAT;
- optical Earth Observation data from Sentinel-2;
- Synthetic Aperture Radar data from Sentinel-1;
- nighttime lights from VIIRS;
- municipality-level spatial boundaries from ISTAT.

The main objective is not to estimate population directly from satellite imagery, but to test whether Earth Observation data contain additional information that can help anticipate future demographic decline.

---

## Research Question

> **Can satellite-derived indicators of territorial activity improve the early prediction of population decline in small municipalities in Umbria, Italy, beyond what can be predicted from demographic history alone?**

The project is structured around a comparison between two types of predictive models.

### Baseline model

$$
M_0:
\text{demographic history}
\rightarrow
\text{future population change}
$$

### Satellite-enhanced model

$$
M_1:
\text{demographic history}
+
\text{Earth Observation features}
\rightarrow
\text{future population change}
$$

The central question is whether:

$$
\mathrm{Performance}(M_1)
>
\mathrm{Performance}(M_0)
$$

If this occurs consistently under proper temporal validation, it would suggest that satellite observations contain useful predictive information beyond demographic history alone.

---

## Study Area

The study focuses on the Italian region of **Umbria**.

The analysis includes all:

$$
92 \text{ municipalities}
$$

distributed between:

- **59 municipalities in the Province of Perugia**
- **33 municipalities in the Province of Terni**

Official ISTAT municipal boundaries are used as the spatial reference.

A fixed municipal geography is used throughout the satellite analysis to ensure that temporal changes in satellite-derived indicators are not confounded by changes in spatial units.

---

## Data Sources

### 1. ISTAT Population Data

Population data have been assembled for the period:

$$
2014-2026
$$

The demographic panel contains:

$$
92 \times 13 = 1196
$$

municipality-year observations.

Sources include:

- historical ISTAT municipal population files for 2014-2019;
- POSAS annual files for 2019-2026.

The 2026 population value is explicitly treated as an **estimate**.

### 2019 Consistency Check

Because 2019 is available from both the historical series and POSAS, an explicit consistency check was performed.

Results:

- municipalities compared: **92**
- exact matches: **92**
- municipalities with differences: **0**
- maximum absolute difference: **0**

Therefore, no discontinuity was found in total municipal population in 2019.

---

### 2. Sentinel-2

Google Earth Engine collection:

```text
COPERNICUS/S2_SR_HARMONIZED
```

Sentinel-2 provides optical multispectral imagery and will be used to derive features related to:

- vegetation;
- land-surface characteristics;
- changes in land use;
- possible signals of territorial under-utilization.

Candidate features include:

- NDVI;
- annual or seasonal vegetation summaries;
- temporal changes in optical indices.

Cloud and invalid pixels are screened using the Sentinel-2 Scene Classification Layer.

### Availability Assessment

Sentinel-2 imagery is available over Umbria before 2017, including observations for 2016.

However, a municipality-level quality audit showed that 2016 has limited temporal density in several small and mountainous municipalities.

Examples include:

- Norcia;
- Cascia;
- Poggiodomo;
- Preci;
- Monteleone di Spoleto.

Although spatial coverage was complete, some municipalities had only approximately 2.5-3 valid observations per pixel on average over the entire year.

From 2017 onward, coverage becomes substantially more robust.

Therefore, the main Sentinel-2 analysis starts in:

$$
\boxed{2017}
$$

---

### 3. Sentinel-1

Google Earth Engine collection:

```text
COPERNICUS/S1_GRD
```

The analysis uses homogeneous Sentinel-1 observations with:

- IW acquisition mode;
- VV polarization;
- VH polarization.

Sentinel-1 is a radar sensor and therefore provides information complementary to optical imagery.

Potential features include:

- VV backscatter;
- VH backscatter;
- VV-VH relationships;
- temporal changes in radar response.

The municipality-level availability assessment showed excellent coverage throughout the study period.

All municipalities retained a large number of valid observations.

A reduction in observation frequency is visible from 2022 onward, but coverage remains sufficient for annual feature construction.

---

### 4. VIIRS Nighttime Lights

Google Earth Engine collection selected after quality assessment:

```text
NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG
```

This is the stray-light-corrected monthly nighttime lights product.

VIIRS provides a proxy for nighttime human activity and territorial intensity.

Potential indicators include:

- annual nighttime radiance;
- changes in nighttime light intensity;
- quality-weighted annual radiance;
- temporal trends in nighttime activity.

The `cf_cvg` band is used to assess the number of cloud-free observations contributing to each pixel.

The stray-light-corrected product provides substantially more complete temporal coverage than the initially tested non-corrected version.

From 2017 onward, coverage is considered sufficient for annual municipality-level indicators.

---

## Satellite Time Window

Following the quality-control phase, the common satellite window has been fixed to:

$$
\boxed{2017-2024}
$$

This corresponds to:

$$
92 \times 8 = 736
$$

potential municipality-year satellite observations.

The year 2016 is retained only as a possible robustness extension and is not part of the main multi-sensor analysis because Sentinel-2 temporal density is too weak in several municipalities.

---

## Prediction Target

The main prediction target is two-year future population change.

For municipality \(i\) in year \(t\):

$$
y_{i,t}^{(2)}
=
\log(Pop_{i,t+2})
-
\log(Pop_{i,t})
$$

This represents cumulative two-year log population growth.

For interpretation, the dataset also includes the corresponding percentage population change:

$$
100
\left(
\frac{Pop_{i,t+2}}{Pop_{i,t}}
-
1
\right)
$$

An annualized version of the log-growth target is also stored:

$$
y_{i,t}^{annualized}
=
\frac{y_{i,t}^{(2)}}{2}
$$

---

## Demographic Baseline Features

The current modeling base includes a small and interpretable set of demographic predictors.

### Current Population Level

$$
\log(Pop_{i,t})
$$

### One-Year Past Growth

$$
g_{i,t}^{(1)}
=
\log(Pop_{i,t})
-
\log(Pop_{i,t-1})
$$

### Two-Year Past Growth

$$
g_{i,t}^{(2)}
=
\log(Pop_{i,t})
-
\log(Pop_{i,t-2})
$$

These variables will form the initial demographic-only baseline model.

The baseline is intentionally kept relatively simple so that the incremental contribution of satellite-derived information remains interpretable.

---

## Modeling Sample

The current modeling base covers:

$$
2017-2024
$$

with:

- **736 municipality-year observations**
- **92 municipalities**
- **8 years**

The sample is divided into two parts.

### Core Sample

The main modeling sample covers:

$$
2017-2023
$$

which gives:

$$
92 \times 7 = 644
$$

observations.

For these observations, the two-year target reaches at most 2025 and therefore relies on the main observed demographic series.

### Provisional Extension

The 2024 predictor year corresponds to:

$$
2024 \rightarrow 2026
$$

Because the 2026 ISTAT population value is an estimate, these 92 observations are explicitly flagged as:

```text
provisional_2026_target
```

They will be analyzed separately or used as a sensitivity extension rather than being mixed uncritically with the core sample.

---

## Current Modeling Dataset

The current demographic modeling base is stored in:

```text
DATASET/processed/modeling_base_2017_2024.csv
```

It contains, among others:

```text
codice_comune
comune
provincia
anno
popolazione
log_pop
pop_lag1
pop_lag2
growth_log_past_1y
growth_log_past_2y
target_year
pop_t_plus_2
target_log_growth_2y
target_pct_change_2y
target_log_growth_annualized
sample_type
target_is_estimated
```

Current validation checks:

- rows: **736**
- municipalities: **92**
- years: **2017-2024**
- duplicate municipality-year observations: **0**
- missing modeling variables: **0**

The current two-year population-change target has approximately:

- mean: **-1.31%**
- median: **-1.18%**
- minimum: **-14.04%**
- maximum: **+14.22%**

Extreme target values will be inspected before modeling rather than automatically removed or winsorized.

---

## Spatial Data

Official ISTAT municipal boundaries are used.

The filtered Umbria boundary file is stored as:

```text
DATASET/processed/umbria_municipalities_2026.geojson
```

Validation results:

- municipalities: **92**
- Province of Perugia: **59**
- Province of Terni: **33**
- invalid geometries: **0**
- missing geometries: **0**

The ISTAT municipality code is used as the main spatial-demographic join key.

---

## Repository Structure

```text
BDOS/
│
├── DATASET/
│   ├── PERUGIA/                  # raw ISTAT data - ignored by Git
│   ├── TERNI/                    # raw ISTAT data - ignored by Git
│   ├── boundaries/               # raw ISTAT spatial files - ignored by Git
│   └── processed/
│       ├── umbria_population_2014_2026.csv
│       ├── umbria_municipalities_2026.geojson
│       └── modeling_base_2017_2024.csv
│
├── notebooks/
│
├── outputs/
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
│   │
│   └── modeling/
│
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Data Quality and Feasibility Checks Completed

Before feature engineering, an explicit feasibility phase was carried out.

### Demographic Data

- complete panel from 2014 to 2026;
- 92 municipalities every year;
- no duplicate municipality-year observations;
- no missing population values;
- 2019 historical and POSAS totals perfectly consistent.

### Municipal Boundaries

- all 92 municipalities successfully identified;
- official ISTAT codes preserved;
- no missing geometries;
- no invalid geometries.

### Sentinel-2

- regional availability checked;
- monthly availability checked;
- pixel-level cloud-masked coverage checked;
- municipality-level annual coverage checked;
- 2016 excluded from the main analysis because of low temporal density in several inner-area municipalities;
- 2017 onward considered sufficiently robust.

### Sentinel-1

- municipality-level annual coverage checked;
- complete spatial coverage;
- large number of valid observations in every municipality and year.

### VIIRS

- initial non-stray-light-corrected product evaluated;
- stray-light-corrected product subsequently tested;
- final product provides adequate municipality-level temporal coverage from 2017 onward.

---

## Methodological Principles

Several methodological choices have already been established.

### No Random Train-Test Split

Municipality-year observations are not independent.

There is:

- temporal dependence;
- repeated observation of the same municipalities;
- spatial dependence between nearby municipalities;
- overlap in two-year prediction targets.

Therefore, random cross-validation would risk information leakage and overly optimistic estimates of predictive performance.

Model evaluation will use temporal validation, potentially including:

- forward validation;
- walk-forward evaluation;
- temporal holdout;
- embargo periods when necessary.

Spatial robustness checks may also be considered.

---

### Satellite Features Are Not Direct Measures of Population

Satellite-derived variables are treated as indirect proxies for territorial activity.

For example:

- declining nighttime lights do not automatically imply population decline;
- increasing vegetation does not automatically imply abandonment;
- changes in radar backscatter do not automatically indicate demographic change.

Their value will be assessed empirically through incremental predictive performance.

---

### Limited and Interpretable Feature Engineering

The project will avoid generating a large number of arbitrary satellite variables.

Given the relatively small effective sample size, feature construction will prioritize:

- interpretability;
- temporal consistency;
- robustness;
- low dimensionality.

Additional complexity will be introduced only if justified by validation results.

---

## Planned Satellite Features

The exact feature set has not yet been finalized.

Current candidates include:

### Sentinel-2

- annual NDVI;
- seasonal NDVI;
- NDVI change;
- vegetation-related temporal indicators;
- potentially built-up or land-surface indices.

### Sentinel-1

- annual median VV;
- annual median VH;
- VV/VH or VV-VH relationships;
- temporal change in radar backscatter.

### VIIRS

- annual nighttime radiance;
- quality-weighted nighttime radiance;
- year-to-year changes in nighttime lights;
- possible multi-year light trends.

All satellite variables will be aggregated to the municipality-year level.

---

## Planned Modeling Strategy

The first modeling stage will compare simple demographic-only models with satellite-enhanced alternatives.

Candidate approaches include:

- naive demographic benchmarks;
- linear regression;
- Ridge regression;
- Random Forest;
- gradient-boosted trees.

More complex models will only be considered if justified by the data and validation design.

The main evaluation question is not whether a complex model achieves good predictive accuracy in isolation, but whether satellite information produces a robust improvement over the demographic baseline.

---

## Current Project Status

### Completed

- [x] Project repository setup
- [x] Python virtual environment
- [x] Google Earth Engine authentication
- [x] ISTAT population ingestion
- [x] 2014-2026 demographic panel
- [x] 2019 historical/POSAS consistency check
- [x] ISTAT municipality boundary processing
- [x] Sentinel-2 availability assessment
- [x] Sentinel-2 monthly quality assessment
- [x] Sentinel-2 pixel-level quality assessment
- [x] Sentinel-2 municipality-level quality assessment
- [x] Sentinel-1 municipality-level quality assessment
- [x] VIIRS quality assessment
- [x] Selection of the 2017-2024 common satellite window
- [x] Construction of the demographic modeling base
- [x] Source-code reorganization

### Next Steps

- [ ] Inspect extreme demographic targets
- [ ] Construct annual Sentinel-2 features
- [ ] Construct annual Sentinel-1 features
- [ ] Construct annual VIIRS features
- [ ] Merge satellite and demographic datasets
- [ ] Perform exploratory analysis
- [ ] Define temporal validation strategy
- [ ] Build demographic baseline models
- [ ] Build satellite-enhanced models
- [ ] Compare predictive performance
- [ ] Analyze feature importance and interpretation
- [ ] Perform robustness checks
- [ ] Prepare final visualizations and presentation

---

## Reproducibility

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
python -m pip install -r requirements.txt
```

Google Earth Engine authentication is also required.

Example:

```python
import ee

ee.Authenticate()
ee.Initialize(project="satellite-depopulation-umbria")
```

Raw ISTAT datasets and raw administrative boundary files are intentionally excluded from version control.

Processed datasets required for the current analysis are stored under:

```text
DATASET/processed/
```

Quality-control tables are stored under:

```text
outputs/tables/
```

---

## Current Checkpoint

At the current stage, the **data availability and feasibility phase is complete**.

The project now has:

- a validated demographic panel;
- official municipality geometries;
- a common satellite analysis window;
- validated Sentinel-1, Sentinel-2, and VIIRS coverage;
- a clean municipality-year modeling backbone.

The next phase is:

$$
\boxed{\text{Satellite Feature Engineering}}
$$

followed by:

$$
\boxed{\text{Temporal Predictive Modeling}}
$$

The central methodological objective remains:

> **Determine whether Earth Observation data provide measurable predictive value for future population decline beyond what is already contained in demographic history.**
