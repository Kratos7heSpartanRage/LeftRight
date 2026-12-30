"""Serializable model bundle dataclasses for Influencer Intel (lgbm_cqr_v1.0)."""

from __future__ import annotations

from dataclasses import dataclass

import lightgbm as lgb
from mapie.regression import ConformalizedQuantileRegressor
from sklearn.preprocessing import OrdinalEncoder


@dataclass
class CQRTargetModel:
    """Calibrated quantile + CQR bundle for a single target (views or engagement)."""

    q10: lgb.LGBMRegressor
    q50: lgb.LGBMRegressor
    q90: lgb.LGBMRegressor
    cqr: ConformalizedQuantileRegressor


@dataclass
class CQRModelBundle:
    """Full Influencer Intel artifact bundle for Contract A inference."""

    model_version: str
    dataset_name: str
    feature_columns: list[str]
    topic_encoder: OrdinalEncoder
    views_model: CQRTargetModel
    eng_model: CQRTargetModel
    trained_at_utc: str
