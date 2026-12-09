# EMBER AI — Multi-Year Backtesting & Accuracy Report (Punjab & Haryana)

Generated on `2026-12-09 23:21 UTC` from real multi-year satellite data (**ESA Sentinel-2 L2A**, **ESA Sentinel-1 SAR**, **NASA FIRMS VIIRS/MODIS**, and **ECMWF ERA5-Land**).

## 1. Dataset Summary
- **Source CSV:** `punjab_haryana_2019_2024.csv`
- **Harvest Seasons Covered:** `2019–2024` (6 seasons)
- **Total Verified Harvest-to-Burn Samples:** `1,864`
- **Temporal Holdout Split (No Data Leakage):**
  - **Training Years:** `2019–2023` (`1,742` samples)
  - **Unseen Future Test Year:** `2024` (`122` samples)

## 2. Model Comparison (Unseen `2024` Harvest Season)

| Model | MAE (hours) | RMSE (hours) | R² | Error Reduction vs Naive Baseline |
|---|---:|---:|---:|---:|
| Naive Mean Baseline | ±58.1 h | ±77.2 h | 0.000 | — |
| GradientBoostingRegressor | ±17.5 h | ±32.7 h | 0.813 | 69.8% |
| HistGradientBoostingRegressor | ±14.4 h | ±32.3 h | 0.817 | 75.3% |
| RandomForestRegressor **(Winner)** | ±9.2 h | ±26.8 h | 0.875 | 84.2% |
| StackedEnsemble (GBR+HistGBR+ExtraTrees) | ±14.9 h | ±32.5 h | 0.816 | 74.4% |

## 3. Winning Model Operational Metrics (`RandomForestRegressor` on Unseen `2024`)
- **Mean Absolute Error (MAE):** `±9.2 hours`
- **Root Mean Squared Error (RMSE):** `±26.8 hours`
- **R² Score:** `0.875`
- **80% Confidence Interval Coverage:** `89.3%`
- **CRITICAL (<48h) Imminent-Burn Detection:** Precision `1.0` | Recall `0.909` | **F1 `0.952`**

### 4×4 Urgency Tier Confusion Matrix (Unseen `2024`)
| Actual \ Predicted | CRITICAL | HIGH | MEDIUM | LOW |
|---|---:|---:|---:|---:|
| **CRITICAL** | 10 | 1 | 0 | 0 |
| **HIGH** | 0 | 43 | 0 | 0 |
| **MEDIUM** | 0 | 0 | 34 | 2 |
| **LOW** | 0 | 0 | 5 | 27 |

## 4. Per-State Accuracy Breakdown (Punjab vs Haryana)

| State | Test Samples | MAE (hours) | RMSE (hours) | R² | CRITICAL (<48h) F1 |
|---|---:|---:|---:|---:|---:|
| **Haryana** | 34 | ±12.6 h | ±33.2 h | 0.816 | 1.0 |
| **Punjab** | 88 | ±7.8 h | ±23.8 h | 0.895 | 0.941 |

## 5. Rolling Year-by-Year Temporal Backtest (Train Past → Predict Next Year)

| Trained On | Tested On (Unseen) | Test Samples | MAE (hours) | RMSE (hours) | R² |
|---|---|---:|---:|---:|---:|
| 2019 | **2020** | 336 | ±32.8 h | ±48.0 h | 0.525 |
| 2019–2020 | **2021** | 458 | ±22.9 h | ±51.0 h | 0.487 |
| 2019–2021 | **2022** | 348 | ±13.0 h | ±34.5 h | 0.78 |
| 2019–2022 | **2023** | 306 | ±11.7 h | ±30.5 h | 0.847 |
| 2019–2023 | **2024** | 122 | ±9.2 h | ±26.8 h | 0.875 |

## 6. Top Predictive Satellite & Weather Features

| Feature | Importance |
|---|---:|
| `days_since_harvest` | 90.5% |
| `days_to_wheat_deadline` | 2.1% |
| `wind_kmh` | 1.4% |
| `humidity_pct` | 1.0% |
| `ndmi_moisture` | 1.0% |
| `temp_c` | 0.9% |
| `rain_last_72h_mm` | 0.8% |
| `acreage` | 0.8% |

---
*Final production model retrained on all `1,864` samples (`2019–2024`) and saved to `backend/model_artifacts/burn_predictor_v1.joblib`. Runtime inference requires $0 Google Cloud billing.*
