"""
Offline / Iterative AI Training & Evaluation Script for EMBER (Punjab & Haryana).

Trains the Gradient Boosted Trees + Quantile Uncertainty model on real exported
Google Earth Engine + NASA FIRMS CSV data (or the calibrated baseline) and prints
the full evaluation matrix:
  - 5-Fold Cross-Validation R²
  - Holdout R², MAE (hours), RMSE (hours), 80% Interval Coverage
  - CRITICAL (<48h) Precision, Recall, and F1 Score
  - 4x4 Urgency Tier Confusion Matrix (CRITICAL / HIGH / MEDIUM / LOW)

Usage:
  python scripts/train_offline.py --csv punjab_haryana_historical_burns.csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.ml_model import FEATURE_COLUMNS, MODEL_PATH, predictor  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Train & evaluate EMBER AI model.")
    parser.add_argument("--csv", type=str, default=None, help="Path to GEE-exported CSV")
    parser.add_argument("--samples", type=int, default=3600, help="Fallback synthetic samples")
    args = parser.parse_args()

    df = None
    label = "Calibrated Punjab & Haryana Baseline"
    if args.csv:
        df = pd.read_csv(args.csv)
        missing = [c for c in FEATURE_COLUMNS + ["hours_until_burn"] if c not in df.columns]
        if missing:
            raise ValueError(f"CSV is missing required columns: {missing}")
        label = f"Real GEE + NASA FIRMS ({Path(args.csv).name})"

    metrics = predictor.train(df=df, n_samples=args.samples, dataset_label=label)

    print("\n================ EMBER AI EVALUATION MATRIX ================")
    print(f"Model            : {metrics['model_name']}")
    print(f"Dataset          : {metrics['dataset']}")
    print(f"Train / Val      : {metrics['training_samples']} / {metrics['validation_samples']} parcels")
    print(f"5-Fold CV R²     : {metrics['cv5_r2_mean']}")
    print(f"Holdout R²       : {metrics['r2_score']}")
    print(f"MAE              : ±{metrics['mae_hours']} hours")
    print(f"RMSE             : ±{metrics['rmse_hours']} hours")
    print(f"80% CI Coverage  : {metrics['interval_coverage_pct']}%")
    print(
        f"CRITICAL (<48h)  : Precision={metrics['critical_precision']} | "
        f"Recall={metrics['critical_recall']} | F1={metrics['critical_f1']}"
    )
    print("\n4x4 Urgency Confusion Matrix (Rows=Actual, Cols=Predicted):")
    cm = metrics["confusion_matrix"]
    header = "            " + " ".join(f"{lbl:>9s}" for lbl in cm["labels"])
    print(header)
    for lbl, row in zip(cm["labels"], cm["matrix"]):
        print(f"{lbl:>10s}  " + " ".join(f"{val:9d}" for val in row))
    print(f"\nSaved artifact -> {MODEL_PATH}")
    print("============================================================\n")


if __name__ == "__main__":
    main()
