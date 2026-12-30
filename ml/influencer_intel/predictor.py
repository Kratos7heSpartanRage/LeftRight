"""Contract A inference wrapper for Influencer Intel (LightGBM + MAPIE CQR)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from ml.influencer_intel.bundle import CQRModelBundle
from ml.influencer_intel.train_cqr import (
    encode_features,
    predict_cqr_intervals_raw,
)


def _top_drivers_for_rows(
    bundle: CQRModelBundle,
    X: np.ndarray,
    top_k: int = 3,
) -> list[list[str]]:
    """Extract top-k TreeSHAP feature contributors per row using LightGBM pred_contrib."""
    # pred_contrib=True returns shape (n_samples, n_features + 1); last column is bias
    contribs = bundle.views_model.q50.booster_.predict(X, pred_contrib=True)
    feat_names = bundle.feature_columns
    drivers_all: list[list[str]] = []
    for row_vals in contribs:
        pairs = [
            (feat_names[j], float(row_vals[j]))
            for j in range(len(feat_names))
        ]
        pairs.sort(key=lambda p: abs(p[1]), reverse=True)
        drivers_all.append(
            [f"{name} ({val:+.2f})" for name, val in pairs[:top_k]]
        )
    return drivers_all


class InfluencerIntelPredictor:
    """Loads a calibrated CQRModelBundle and serves Contract A predictions."""

    def __init__(self, bundle: CQRModelBundle) -> None:
        self.bundle = bundle

    @classmethod
    def from_artifact(cls, artifact_path: Path) -> InfluencerIntelPredictor:
        bundle: CQRModelBundle = joblib.load(artifact_path)
        return cls(bundle=bundle)

    def predict_batch(
        self,
        features_df: pd.DataFrame,
        feature_cutoff_at: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Predict [low, med, high] views & engagement with Contract A invariants."""
        if features_df.empty:
            return []

        cutoff_dt = feature_cutoff_at.astimezone(UTC) if feature_cutoff_at else datetime.now(UTC)
        cutoff_iso = cutoff_dt.isoformat()

        # Align raw feature columns (excluding topic_code which encode_features appends)
        raw_cols = [c for c in self.bundle.feature_columns if c != "topic_code"]
        X, _, _ = encode_features(
            features_df, raw_cols, encoder=self.bundle.topic_encoder, fit=False
        )

        v_low, v_med, v_high = predict_cqr_intervals_raw(self.bundle.views_model, X)
        e_low, e_med, e_high = predict_cqr_intervals_raw(self.bundle.eng_model, X)

        # Enforce cross-target consistency: engagement <= views
        e_low = np.minimum(e_low, v_low)
        e_med = np.minimum(e_med, v_med)
        e_high = np.minimum(e_high, v_high)

        drivers_list = _top_drivers_for_rows(self.bundle, X, top_k=3)
        creator_ids = features_df["creator_id"].astype(str).tolist()
        prior_counts = (
            pd.to_numeric(features_df["prior_posts_count"], errors="coerce")
            .fillna(0)
            .astype(int)
            .tolist()
            if "prior_posts_count" in features_df.columns
            else [0] * len(features_df)
        )

        predictions: list[dict[str, Any]] = []
        for i in range(len(features_df)):
            vl = round(float(v_low[i]), 2)
            vm = round(float(v_med[i]), 2)
            vh = round(float(v_high[i]), 2)
            el = round(float(e_low[i]), 2)
            em = round(float(e_med[i]), 2)
            eh = round(float(e_high[i]), 2)
            unc = min(10.0, max(0.0, (vh - vl) / max(vm, 1.0)))

            predictions.append(
                {
                    "creator_id": creator_ids[i],
                    "pred_views_low": vl,
                    "pred_views_med": vm,
                    "pred_views_high": vh,
                    "pred_eng_low": el,
                    "pred_eng_med": em,
                    "pred_eng_high": eh,
                    "uncertainty_score": round(unc, 4),
                    "model_version": self.bundle.model_version,
                    "feature_cutoff_at": cutoff_iso,
                    "top_feature_drivers": drivers_list[i],
                    "sample_posts_used": prior_counts[i],
                }
            )
        return predictions
