# EMBER AI — Multi-Year Backtesting & Accuracy Report (Punjab & Haryana)

Generated on `2026-12-10 22:41 UTC` from real multi-year satellite data (**ESA Sentinel-2 L2A**, **ESA Sentinel-1 SAR**, **NASA FIRMS VIIRS/MODIS**, and **ECMWF ERA5-Land**).

## 1. Dataset Summary
- **Source CSV:** `punjab_haryana_v3_full_6yr.csv`
- **Harvest Seasons Covered:** `2019–2024` (6 seasons)
- **Total Verified Harvest-to-Burn Samples:** `3,528`
- **Temporal Holdout Split (No Data Leakage):**
  - **Training Years:** `2019–2023` (`3,296` samples)
  - **Unseen Future Test Year:** `2024` (`232` samples)

## 2. Model Comparison (Unseen `2024` Harvest Season)

| Model | MAE (hours) | RMSE (hours) | R² | Error Reduction vs Naive Baseline |
|---|---:|---:|---:|---:|
| Naive Mean Baseline | ±57.5 h | ±74.9 h | 0.000 | — |
| GradientBoostingRegressor | ±22.6 h | ±32.9 h | 0.793 | 60.7% |
| HistGradientBoostingRegressor | ±13.3 h | ±29.0 h | 0.839 | 76.8% |
| RandomForestRegressor **(Winner)** | ±10.7 h | ±28.7 h | 0.843 | 81.3% |
| StackedEnsemble (GBR+HistGBR+ExtraTrees) | ±18.5 h | ±30.4 h | 0.823 | 67.9% |

## 3. Winning Model Operational Metrics (`RandomForestRegressor` on Unseen `2024`)
- **Mean Absolute Error (MAE):** `±10.7 hours`
- **Root Mean Squared Error (RMSE):** `±28.7 hours`
- **R² Score:** `0.843`
- **80% Confidence Interval Coverage:** `87.5%`
- **CRITICAL (<48h) Imminent-Burn Detection:** Precision `1.0` | Recall `0.81` | **F1 `0.895`**

### 4×4 Urgency Tier Confusion Matrix (Unseen `2024`)
| Actual \ Predicted | CRITICAL | HIGH | MEDIUM | LOW |
|---|---:|---:|---:|---:|
| **CRITICAL** | 17 | 2 | 2 | 0 |
| **HIGH** | 0 | 81 | 0 | 0 |
| **MEDIUM** | 0 | 0 | 49 | 9 |
| **LOW** | 0 | 0 | 20 | 52 |

## 4. Per-State Accuracy Breakdown (Punjab vs Haryana)

| State | Test Samples | MAE (hours) | RMSE (hours) | R² | CRITICAL (<48h) F1 |
|---|---:|---:|---:|---:|---:|
| **Haryana** | 48 | ±8.4 h | ±23.1 h | 0.914 | 0.889 |
| **Punjab** | 184 | ±11.3 h | ±29.9 h | 0.818 | 0.897 |

## 5. Rolling Year-by-Year Temporal Backtest (Train Past → Predict Next Year)

| Trained On | Tested On (Unseen) | Test Samples | MAE (hours) | RMSE (hours) | R² |
|---|---|---:|---:|---:|---:|
| 2019 | **2020** | 810 | ±16.0 h | ±34.1 h | 0.783 |
| 2019–2020 | **2021** | 674 | ±8.7 h | ±24.0 h | 0.878 |
| 2019–2021 | **2022** | 618 | ±8.8 h | ±30.2 h | 0.822 |
| 2019–2022 | **2023** | 542 | ±11.6 h | ±32.6 h | 0.841 |
| 2019–2023 | **2024** | 232 | ±10.7 h | ±28.7 h | 0.843 |

## 6. Top Predictive Satellite & Weather Features

| Feature | Importance |
|---|---:|
| `days_since_harvest` | 89.9% |
| `days_to_wheat_deadline` | 3.7% |
| `wind_kmh` | 1.6% |
| `rain_last_72h_mm` | 1.3% |
| `vpd_kpa` | 0.5% |
| `temp_c` | 0.5% |
| `ndmi_moisture` | 0.4% |
| `post_harvest_ndvi` | 0.4% |

---
*Final production model retrained on all `3,528` samples (`2019–2024`) and saved to `backend/model_artifacts/burn_predictor_v1.joblib`. Runtime inference requires $0 Google Cloud billing.*
