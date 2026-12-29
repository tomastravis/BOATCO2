# BOATCO2 validation history — frozen 2024 model vs 2025 EU MRV actuals

Date: 29 December 2026. Live app: https://boatco2.vercel.app

This document records the out-of-sample validation that was run **before**
BOATCO2's ship data was refreshed from EU MRV 2024 to EU MRV 2025, and the
decision that followed. It is kept in the repository as project history —
in particular so the method and numbers can be discussed with the
dissertation supervisor — and so future refreshes can repeat the same test.

## Why validate before refreshing?

A newer dataset is not automatically a better model. Refreshing first would
have destroyed the only clean test available: the 2024 model had never seen
2025 data, so 2025 actuals are a genuine out-of-sample (hold-out) test of
exactly the prediction the app was making to users. The order was therefore:

1. Freeze the 2024 model as shipped.
2. Compare its per-ship predictions against 2025 reported actuals.
3. Only then refresh the data to 2025, applying a calibration factor only
   if the test showed systematic bias.

## The model being tested

BOATCO2's estimate for a voyage is deliberately simple:

```
CO₂ (kg) ≈ route distance (nautical miles) × ship's annual-average CO₂ per nautical mile (kg/nm)
```

The per-ship kg/nm factor came from EU MRV 2024 (EMSA THETIS-MRV,
12,958 ships). The app shows an indicative uncertainty band of ×0.7 to ×1.4
around the point estimate. Fuel is estimated the same way from
fuel kg/nm.

The testable per-ship prediction is therefore:

> **2025 kg CO₂/nm = 2024 kg CO₂/nm** (and likewise for fuel kg/nm).

Route-distance error is a separate component, benchmarked separately in
December 2026 against free route planners/tables (+0.1% to +2.4% long,
mostly on short/coastal legs). This study validates the emission-factor
component only.

## Data, provenance and licence

- A derived Kaggle table ("EU MRV 2025 Fleet CII Profiles", Ingeniat,
  CC BY 4.0, 14,370 vessels, snapshot 28 Aug 2026) was considered first.
  Its licence was clear, but it is a filtered secondary product, so the
  official source was used instead.
- **Official source used:** EMSA THETIS-MRV public emission reports,
  reporting year 2025, **version 123, generated 29 Dec 2026**, downloaded
  29 Dec 2026 from https://mrv.emsa.europa.eu/#public/emission-report
  via its public downloadable-files endpoint
  (`/api/public-emission-report/downloadable-files`, file
  `2025-v123-29122026-EU MRV Publication of information.xlsx`).
  Workbook SHA-256:
  `73c63ad13cbdaf3c85576f11860ac22f6cc1def92574fffa92698aeb35011d32`.
- **Reuse basis:** Regulation (EU) 2015/757 Article 21 requires per-ship
  emissions information to be made publicly available; EMSA's disclaimer
  authorises reproduction provided the source is acknowledged.
  Attribution: Source: EMSA THETIS-MRV, EU MRV public emission reports
  2025. © European Union. Derived/filtered by BOATCO2; not endorsed by
  EMSA or the European Commission. See [DATA.md](../DATA.md).
- **Filters identical to the shipped 2024 build**
  (`tools/build_ship_data.py`): "2025 Full ERs" sheet (full reporting
  period only), positive fuel kg/nm, 0 < CO₂ kg/nm ≤ 5,000, deduplicated
  by IMO number. Columns verified against the header row
  (fuel/nm index 72, CO₂/nm index 85).

## Coverage

| | Ships |
|---|---:|
| 2024 model fleet (as shipped) | 12,958 |
| 2025 kept after identical filters | 15,514 |
| **Matched by IMO (the test set)** | **10,036** |
| New in 2025 (not in 2024 fleet) | 5,478 |
| In 2024 fleet, absent in 2025 | 2,922 |

The 2025 fleet is larger because MRV scope expanded (e.g. 586 new
"Other ship types (Offshore)", +1,786 general cargo, +1,350 bulk carrier
among the new ships). The Kaggle table's 14,370 is a stricter
validity-gated subset of an older snapshot, which is why the counts differ.

**Scope decision for the refresh:** include the wider 2025 scope as
published, with no ship-type exclusions (591 offshore ships in total).
Applying identical filters to both vintages keeps them comparable, and
excluding types would make the fleet definition arbitrary. Caveat recorded
in DATA.md: offshore annual-average kg/nm reflects very different activity
patterns from cargo voyages.

## Headline results (CO₂ kg/nm, n = 10,036)

| Metric | Value |
|---|---:|
| Median absolute % error | **7.1%** |
| MAPE (mean absolute % error) | 11.3% |
| P90 absolute % error | 22.7% |
| Bias — median % error (predicted − actual) | +0.4% (slight over-predict) |
| Bias — mean % error | +2.0% |
| Median actual ÷ predicted | **0.996** |
| Mean actual ÷ predicted | 1.048 |
| Within ±10% | 63.6% |
| Within ±25% | **91.6%** |
| Within ±50% | 98.2% |
| Pearson r | 0.83 |
| Log RMSE | 0.205 |
| Median predicted / actual (kg/nm) | 289.7 / 289.0 |
| App uncertainty band ×0.7–×1.4 coverage | **96.1%** of 2025 actuals |
| Fuel kg/nm median absolute % error | 7.1% (MAPE 11.2%, median ratio 0.995) |

### Outlier sensitivity

90 ships (0.9%) had actual/predicted outside 0.5×–2×. Excluding them
(n = 9,946): MAPE 10.0%, median error 7.0%, Pearson r = 0.97, R² = 0.93.
These are mostly tiny-distance or anomalous reporting years (annual-average
artefacts, e.g. a ship going from 1.63 to 267 kg/nm year to year), not
evidence of systematic model failure — but they are why the mean-based
metrics (MAPE, mean ratio) look worse than the median-based ones, and why
extreme-intensity ships should be treated as low-confidence.

## Results by ship type

Median absolute % error / median actual÷predicted, sorted by fleet size:

| Ship type | n | Median error | Median actual÷pred | MAPE |
|---|---:|---:|---:|---:|
| Bulk carrier | 2,401 | 8.5% | 0.996 | 13.3% |
| Container ship | 1,774 | 6.4% | 1.001 | 8.8% |
| Oil tanker | 1,322 | 8.5% | 1.012 | 12.6% |
| General cargo ship | 1,216 | 6.6% | 0.992 | 13.0% |
| Chemical tanker | 1,173 | 8.1% | 0.994 | 11.6% |
| Ro-pax ship | 403 | 4.3% | 0.991 | 8.9% |
| Vehicle carrier | 396 | 5.7% | 0.983 | 8.7% |
| LNG carrier | 282 | 7.0% | 0.994 | 11.3% |
| Gas carrier | 262 | 6.1% | 0.999 | 9.5% |
| Other ship types | 222 | 6.9% | 1.013 | 13.1% |
| Ro-ro ship | 221 | **3.4%** | 0.992 | 6.7% |
| Passenger ship (Cruise) | 177 | 5.0% | 0.974 | 6.5% |
| Refrigerated cargo carrier | 94 | 6.3% | 1.004 | 9.3% |
| Container/ro-ro cargo ship | 58 | 5.1% | 0.989 | 7.6% |
| Passenger ship | 25 | 5.9% | 1.025 | 12.2% |
| Combination carrier | 5 | 3.3% | 0.985 | 6.7% |
| Other ship types (Offshore) | 5 | 9.1% | 1.049 | 8.7% |

No ship type with n > 20 is badly biased (median ratio 0.97–1.03).
Scheduled-service types (ro-ro, ro-pax, cruise) are the most predictable;
tramp trades (bulk, oil, chemical) the least — consistent with year-to-year
changes in routes, speeds and utilisation.

By predicted-intensity band (the public workbook has no GT/DWT column, so
size analysis is by intensity only): <100 kg/nm is worst (11.7% median
error, ratio 1.07, n = 88); 100–250: 6.8% (n = 3,429); 250–500: 7.4%
(n = 4,701); 500–1,000: 6.7% (n = 1,599); >1,000: 6.7% (ratio 0.96,
n = 219).

## Calibration and uncertainty band

- Median calibration factor = **0.996** — i.e. none needed. Applying it
  would change estimates by 0.4%, far below the noise. **No calibration
  factor was applied in the refresh.**
- The ×0.7–×1.4 band covered 96.1% of 2025 annual-average actuals: honest
  and slightly conservative. It was **kept unchanged**, because per-voyage
  variation (speed, load, weather) is larger than the year-to-year
  annual-average variation measured here; narrowing the band on this test
  alone would overstate precision for the app's actual use.

## Honest limits of this validation

- It validates **annual-average intensity persistence**, not per-voyage
  accuracy. A single voyage varies with speed (roughly cubic), load,
  draught, weather and routing — far more than 7%.
- 2025 "actuals" are themselves annual aggregates over EEA-touching
  voyages; changes in a ship's activity/route mix between years are inside
  the measured "error".
- Matched ships are survivors reporting in both years; the 5,478 new and
  2,922 lost ships are untested by construction.
- Ships renamed, scrapped, re-engined or outside MRV scope will not match
  reality exactly; extreme-intensity ships (<20 or >2,000 kg/nm) are the
  outlier class and should be read as low-confidence.
- This is an estimator for order-of-magnitude comparison between ships and
  routes, not an auditable emissions figure and not for navigation.

## Decision taken (29 Dec 2026)

1. Refresh ship data to official EMSA THETIS-MRV 2025 v123
   (15,514 ships, wider scope included) — for coverage and currency, not
   to fix bias, since none was found.
2. No calibration factor; uncertainty band unchanged (×0.7–×1.4).
3. Cite the headline validation numbers in the app and README.

## Reproducing this study

The analysis script is in the repository:

```bash
# 1. Download the 2025 workbook from EMSA (version above) — not committed.
# 2. Keep a copy of the 2024 fleet CSV before refreshing.
python3 tools/validate_2025.py <emsa2025.xlsx> <boat_co2_data_list_2024.csv> <out.json>
# 3. Rebuild the shipped fleet from the same workbook:
python3 tools/build_ship_data.py <emsa2025.xlsx> 2025
```

`validate_2025.py` applies the identical filters, matches by IMO, and
writes all metrics above (overall, by type, by intensity band, outliers,
band coverage) to JSON. Requires `openpyxl`.
