"""Local in-process adapter for Influencer Intel (Contract A)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from ml.influencer_intel.predictor import InfluencerIntelPredictor

DEFAULT_ARTIFACT_PATH = Path("ml/influencer_intel/artifacts/youtube_in_lgbm_cqr_v1.0.joblib")
DEFAULT_FEATURES_PATH = Path("data/processed/youtube_in_features.parquet")


class IntelLocalAdapter:
    """In-process Influencer Intel adapter matching Contract A."""

    def __init__(
        self,
        artifact_path: Path = DEFAULT_ARTIFACT_PATH,
        features_path: Path = DEFAULT_FEATURES_PATH,
    ) -> None:
        self.artifact_path = artifact_path
        self.features_path = features_path
        self._predictor: InfluencerIntelPredictor | None = None

    @property
    def predictor(self) -> InfluencerIntelPredictor:
        if self._predictor is None:
            self._predictor = InfluencerIntelPredictor.from_artifact(self.artifact_path)
        return self._predictor

    def predict_from_features(
        self,
        features_df: pd.DataFrame,
        feature_cutoff_at: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Run Contract A predictions directly on a prepared causal feature DataFrame."""
        return self.predictor.predict_batch(features_df, feature_cutoff_at=feature_cutoff_at)

    def predict(
        self,
        creator_ids: list[str],
        feature_cutoff_at: datetime | None = None,
    ) -> list[dict[str, Any]]:
        """Predict latest post-horizon performance for requested creators strictly <= cutoff."""
        if not creator_ids or not self.features_path.exists():
            return []

        cutoff = feature_cutoff_at.astimezone(UTC) if feature_cutoff_at else datetime.now(UTC)
        df = pd.read_parquet(self.features_path)
        df["published_at"] = pd.to_datetime(df["published_at"], utc=True)
        eligible = df[df["creator_id"].isin(creator_ids) & (df["published_at"] <= cutoff)]
        if eligible.empty:
            return []

        # Take each creator's most recent causal feature row <= cutoff
        latest = (
            eligible.sort_values(["creator_id", "published_at"])
            .groupby("creator_id", as_index=False)
            .tail(1)
            .reset_index(drop=True)
        )
        return self.predict_from_features(latest, feature_cutoff_at=cutoff)
