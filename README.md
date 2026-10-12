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

The project is therefore structured around a comparison between two types of predictive models:

### Baseline model

\[
M_0:
\text{demographic history}
\rightarrow
\text{future population change}
\]

### Satellite-enhanced model

\[
M_1:
\text{demographic history}
+
\text{Earth Observation features}
\rightarrow
\text{future population change}
\]

The central question is whether:

\[
Performance(M_1) > Performance(M_0)
\]

If this occurs consistently under proper temporal validation, it would suggest that satellite observations contain useful predictive information beyond demographic history alone.

---

## Study Area

The study focuses on the Italian region of **Umbria**.

The analysis includes all:

\[
92 \text{ municipalities}
\]

distributed between:

- **59 municipalities in the Province of Perugia**
- **33 municipalities in the Province of Terni**

Official ISTAT municipal boundaries are used as the spatial reference.

A fixed municipal geography is used throughout the satellite analysis to ensure that temporal changes in satellite-derived indicators are not confounded by changes in spatial units.

---

## Data Sources

### 1. ISTAT Population Data

Population data have been assembled for the period:

\[
2014-2026
\]

The demographic panel contains:

\[
92 \times 13 = 1196
\]

municipality-year observations.

Sources include:

- historical ISTAT municipal population files for 2014-2019;
- POSAS annual files for 2019-2026.

The 2026 population value is explicitly treated as an **estimate**.

### 2019 consistency check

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
