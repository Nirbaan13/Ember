"""
Offline / One-Time AI Training Script for EMBER.

Run this ONCE manually (locally, on Google Colab, or during a short Google Cloud
training session, then shut the cloud instance down). It saves a compact ~300 KB
model file to `backend/model_artifacts/burn_predictor_v1.joblib` so the live app
runs with ZERO ongoing Google Cloud cost.

Usage:
  # Train on calibrated North India historical generator:
  python scripts/train_offline.py

  # Or train on your own exported CSV of historical Sentinel-2 + NASA FIRMS parcels:
  python scripts/train_offline.py --csv path/to/punjab_historical_burns.csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.ml_model import (  # noqa: E402
    FEATURE_COLUMNS,
    MODEL_DIR,
    MODEL_PATH,
    generate_historical_north_india_dataset,
)


def train_and_export(csv_path: str | None = None, samples: int = 4000) -> None:
    if csv_path:
        print(f"Loading historical satellite + FIRMS CSV from {csv_path}...")
        df = pd.read_csv(csv_path)
        missing = [c for c in FEATURE_COLUMNS + ["hours_until_burn"] if c not in df.columns]
        if missing:
            raise ValueError(f"CSV is missing required columns: {missing}")
    else:
        print(f"Generating {samples} calibrated North India historical paddy-burn records...")
        df = generate_historical_north_india_dataset(n_samples=samples, seed=42)

    X = df[FEATURE_COLUMNS]
    y = df["hours_until_burn"]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

    point_model = GradientBoostingRegressor(
        n_estimators=200, max_depth=4, learning_rate=0.06, subsample=0.85, random_state=42
    )
    lower_model = GradientBoostingRegressor(
        loss="quantile", alpha=0.15, n_estimators=120, max_depth=3, learning_rate=0.06, random_state=42
    )
    upper_model = GradientBoostingRegressor(
        loss="quantile", alpha=0.85, n_estimators=120, max_depth=3, learning_rate=0.06, random_state=42
    )

    point_model.fit(X_train, y_train)
    lower_model.fit(X_train, y_train)
    upper_model.fit(X_train, y_train)

    preds = point_model.predict(X_test)
    mae = float(mean_absolute_error(y_test, preds))
    r2 = float(r2_score(y_test, preds))

    importances = {
        col: round(float(imp), 4)
        for col, imp in sorted(
            zip(FEATURE_COLUMNS, point_model.feature_importances_),
            key=lambda x: x[1],
            reverse=True,
        )
    }

    metrics = {
        "model_name": "EMBER-GBM-TimeToBurn-v1",
        "algorithm": "Gradient Boosted Trees + Quantile Uncertainty (15th/85th)",
        "training_samples": int(len(X_train)),
        "validation_samples": int(len(X_test)),
        "mae_hours": round(mae, 1),
        "r2_score": round(r2, 3),
        "target": "hours_until_burn",
        "trained_offline": True,
    }

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "point_model": point_model,
            "lower_model": lower_model,
            "upper_model": upper_model,
            "metrics": metrics,
            "feature_importances": importances,
        },
        MODEL_PATH,
    )
    print(f"Saved model artifact -> {MODEL_PATH}")
    print(f"Validation R² = {r2:.3f} | MAE = ±{mae:.1f} hours")
    print("You can now safely shut down any cloud training instance; the app runs locally for $0.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Offline one-time trainer for EMBER AI model.")
    parser.add_argument("--csv", type=str, default=None, help="Path to historical training CSV")
    parser.add_argument("--samples", type=int, default=4000, help="Synthetic sample count if no CSV")
    args = parser.parse_args()
    train_and_export(csv_path=args.csv, samples=args.samples)
