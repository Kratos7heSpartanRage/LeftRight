"""Zero-leakage Isolation Forest anomaly scorer + peer-tier robust z-scores.

Also provides ``build_creator_features_from_parquets()`` to ingest Member 1's
pseudonymized ``youtube_in_creators.parquet`` and ``youtube_in_posts.parquet``
from ``data/processed/`` once delivered.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler

from .schemas import AnomalyIndicator, AnomalySeverity, CreatorAuditInput

CORE_FEATURES: tuple[str, ...] = (
    "engagement_per_view",
    "comment_to_like_ratio",
    "view_spike_cv",
)
OPTIONAL_FEATURES: tuple[str, ...] = ("views_to_followers_ratio",)

# Forbidden raw identity columns (fail-fast privacy check on Parquet intake).
FORBIDDEN_IDENTITY_COLUMNS: frozenset[str] = frozenset(
    {
        "channel_id",
        "raw_channel_id",
        "handle",
        "channel_handle",
        "custom_url",
        "channel_title",
        "username",
        "email",
    }
)


@dataclass
class TierStats:
    """Robust median/MAD reference stats per creator tier."""

    median: dict[str, float]
    scale: dict[str, float]


def _robust_scale(values: np.ndarray) -> float:
    """Compute MAD-scaled sigma with IQR/std floor so z-scores never divide by zero."""
    if values.size == 0:
        return 1.0
    med = float(np.median(values))
    mad = float(np.median(np.abs(values - med))) * 1.4826
    if mad > 1e-6:
        return mad
    q75, q25 = np.percentile(values, [75, 25])
    iqr_sigma = float(q75 - q25) / 1.349
    if iqr_sigma > 1e-6:
        return iqr_sigma
    std = float(np.std(values))
    return std if std > 1e-6 else 1.0


def _infer_tier(followers: float | None) -> str:
    if followers is None or not np.isfinite(followers) or followers <= 0:
        return "micro"
    if followers < 10_000:
        return "nano"
    if followers < 100_000:
        return "micro"
    if followers < 500_000:
        return "mid_tier"
    if followers < 1_000_000:
        return "macro"
    return "mega"


class AnomalyScorer:
    """Unsupervised Isolation Forest + peer-tier z-score deviation detector.

    Always call ``fit()`` strictly on a baseline/training split predating the
    evaluation cutoff to prevent preprocessing leakage.
    """

    def __init__(
        self,
        *,
        n_estimators: int = 200,
        max_samples: int | str = 256,
        contamination: float | str = "auto",
        random_state: int = 42,
    ) -> None:
        self.n_estimators = n_estimators
        self.max_samples = max_samples
        self.contamination = contamination
        self.random_state = random_state

        self._scaler = RobustScaler()
        self._model: IsolationForest | None = None
        self._train_score_low: float = -0.15
        self._train_score_high: float = 0.15
        self._global_stats: TierStats | None = None
        self._tier_stats: dict[str, TierStats] = {}
        self.fitted_on_count: int = 0

    def _to_matrix(self, items: Sequence[CreatorAuditInput]) -> np.ndarray:
        rows = [
            [
                float(c.engagement_per_view),
                float(c.comment_to_like_ratio),
                float(c.view_spike_cv),
            ]
            for c in items
        ]
        return np.asarray(rows, dtype=np.float64)

    def fit(self, train_creators: Sequence[CreatorAuditInput]) -> "AnomalyScorer":
        """Fit scaler, IsolationForest, and peer-tier reference medians on train split."""
        if len(train_creators) < 3:
            raise ValueError("Need at least 3 baseline creators to fit AnomalyScorer.")

        X = self._to_matrix(train_creators)
        X_scaled = self._scaler.fit_transform(X)

        effective_max_samples: int | str = (
            min(int(self.max_samples), len(train_creators))
            if isinstance(self.max_samples, int)
            else self.max_samples
        )
        self._model = IsolationForest(
            n_estimators=self.n_estimators,
            max_samples=effective_max_samples,
            contamination=self.contamination,
            random_state=self.random_state,
        )
        self._model.fit(X_scaled)

        # Normalize decision_function (higher = more normal) using training percentiles.
        train_scores = self._model.decision_function(X_scaled)
        self._train_score_low = float(np.percentile(train_scores, 5))
        self._train_score_high = float(np.percentile(train_scores, 90))
        if self._train_score_high - self._train_score_low < 1e-6:
            self._train_score_low -= 0.1
            self._train_score_high += 0.1

        # Compute global and per-tier robust reference stats.
        self._global_stats = self._compute_stats(train_creators)
        by_tier: dict[str, list[CreatorAuditInput]] = {}
        for c in train_creators:
            by_tier.setdefault(c.tier, []).append(c)
        self._tier_stats = {
            tier: self._compute_stats(group)
            for tier, group in by_tier.items()
            if len(group) >= 3
        }
        self.fitted_on_count = len(train_creators)
        return self

    def _compute_stats(self, items: Sequence[CreatorAuditInput]) -> TierStats:
        medians: dict[str, float] = {}
        scales: dict[str, float] = {}
        for feat in CORE_FEATURES:
            arr = np.asarray([float(getattr(c, feat)) for c in items], dtype=np.float64)
            medians[feat] = float(np.median(arr))
            scales[feat] = _robust_scale(arr)
        for feat in OPTIONAL_FEATURES:
            vals = [float(getattr(c, feat)) for c in items if getattr(c, feat) is not None]
            if len(vals) >= 3:
                arr = np.asarray(vals, dtype=np.float64)
                medians[feat] = float(np.median(arr))
                scales[feat] = _robust_scale(arr)
        return TierStats(median=medians, scale=scales)

    def decisions(self, creators: Sequence[CreatorAuditInput]) -> list[float]:
        """Raw IsolationForest decisions for many creators in one (much faster) call."""
        if self._model is None:
            raise RuntimeError("AnomalyScorer must be fitted before calling decisions().")
        X_scaled = self._scaler.transform(self._to_matrix(list(creators)))
        return [float(d) for d in self._model.decision_function(X_scaled)]

    def score(
        self, creator: CreatorAuditInput, raw_decision: float | None = None
    ) -> tuple[float, AnomalySeverity, list[AnomalyIndicator]]:
        """Score one creator against fitted baseline.

        Returns ``(reliability_score, anomaly_severity, anomaly_indicators)``. Pass
        ``raw_decision`` from ``decisions()`` when scoring a batch.
        """
        if self._model is None or self._global_stats is None:
            raise RuntimeError("AnomalyScorer must be fitted before calling score().")

        if raw_decision is None:
            raw_decision = self.decisions([creator])[0]

        # Map IsolationForest decision score to [0.25, 1.0] (higher = more reliable).
        span = max(self._train_score_high - self._train_score_low, 1e-6)
        norm_iforest = float(np.clip((raw_decision - self._train_score_low) / span, 0.0, 1.0))

        # Peer-tier robust z-scores.
        ref = self._tier_stats.get(creator.tier, self._global_stats)
        indicators: list[AnomalyIndicator] = []
        max_abs_z = 0.0
        for feat in (*CORE_FEATURES, *OPTIONAL_FEATURES):
            val = getattr(creator, feat)
            if val is None or feat not in ref.median:
                continue
            med = ref.median[feat]
            scale = ref.scale[feat]
            z = float(np.clip((float(val) - med) / max(scale, 1e-6), -6.0, 6.0))
            indicators.append(
                AnomalyIndicator(
                    metric=feat,
                    observed=round(float(val), 6),
                    tier_median=round(med, 6),
                    z_score=round(z, 2),
                )
            )
            max_abs_z = max(max_abs_z, abs(z))

        # Combine Isolation Forest normality with peak peer-tier deviation penalty.
        z_penalty = float(np.clip((max_abs_z - 2.0) / 4.0, 0.0, 1.0))
        reliability = 0.65 * norm_iforest + 0.35 * (1.0 - z_penalty)

        # Gentle uncertainty shrinkage for very thin post histories (<5 posts).
        if 0 < creator.sample_posts_used < 5:
            reliability = min(reliability, 0.80)

        reliability = float(np.clip(reliability, 0.05, 0.99))

        # Assign discrete severity calibrated to extreme statistical tail (~5–12% on real data).
        severe_count = sum(1 for ind in indicators if abs(ind.z_score) >= 2.5)
        if reliability < 0.45 or max_abs_z >= 4.0 or severe_count >= 2:
            severity: AnomalySeverity = "high"
        elif reliability < 0.72 or max_abs_z >= 2.5:
            severity = "medium"
        else:
            severity = "low"

        return round(reliability, 4), severity, indicators


def verify_pseudonymized_columns(df: pd.DataFrame, table_name: str) -> None:
    """Fail fast if a Parquet table still contains raw platform handles/channel IDs."""
    lowered = {col.lower(): col for col in df.columns}
    leaked = sorted(lowered[k] for k in FORBIDDEN_IDENTITY_COLUMNS if k in lowered)
    if leaked:
        raise ValueError(
            f"Privacy check failed on {table_name}: forbidden raw identity column(s) found: {leaked}"
        )


def build_creator_features_from_parquets(
    creators_path: str | Path,
    posts_path: str | Path,
    *,
    cutoff_at: pd.Timestamp | None = None,
    min_post_age_days: int = 21,
) -> list[CreatorAuditInput]:
    """Build strictly causal ``CreatorAuditInput`` records from Member 1's Parquets.

    Expects pseudonymized ``youtube_in_creators.parquet`` and ``youtube_in_posts.parquet``.
    Tolerates minor column-name variations while enforcing zero raw handle/ID leakage.
    """
    creators_df = pd.read_parquet(creators_path)
    posts_df = pd.read_parquet(posts_path)

    verify_pseudonymized_columns(creators_df, "youtube_in_creators.parquet")
    verify_pseudonymized_columns(posts_df, "youtube_in_posts.parquet")

    if "creator_id" not in creators_df.columns or "creator_id" not in posts_df.columns:
        raise ValueError("Both Parquet files must contain a pseudonymized 'creator_id' column.")

    posts = posts_df.copy()

    # Standardize post metric columns flexibly.
    views_col = "views_count" if "views_count" in posts.columns else "views"
    likes_col = "likes_count" if "likes_count" in posts.columns else "likes"
    comments_col = "comments_count" if "comments_count" in posts.columns else "comments"
    for col in (views_col, likes_col, comments_col):
        if col not in posts.columns:
            raise ValueError(f"Expected numeric column '{col}' in posts Parquet.")
        posts[col] = pd.to_numeric(posts[col], errors="coerce").fillna(0.0).clip(lower=0.0)

    # Apply strict temporal cutoff + post maturity filter (avoid right-censoring).
    if "published_at" in posts.columns:
        posts["published_at"] = pd.to_datetime(posts["published_at"], utc=True, errors="coerce")
        if cutoff_at is not None:
            cutoff_utc = (
                cutoff_at.tz_convert("UTC")
                if cutoff_at.tzinfo is not None
                else cutoff_at.tz_localize("UTC")
            )
            posts = posts[posts["published_at"] < cutoff_utc]
            maturity_edge = cutoff_utc - pd.Timedelta(days=min_post_age_days)
            posts = posts[posts["published_at"] <= maturity_edge]

    # Build lookup of creator metadata.
    meta_by_id: dict[str, dict] = {}
    for row in creators_df.to_dict(orient="records"):
        cid = str(row["creator_id"])
        meta_by_id[cid] = row

    inputs: list[CreatorAuditInput] = []
    for cid, grp in posts.groupby("creator_id"):
        cid_str = str(cid)
        meta = meta_by_id.get(cid_str, {})
        views = grp[views_col].to_numpy(dtype=np.float64)
        likes = grp[likes_col].to_numpy(dtype=np.float64)
        comments = grp[comments_col].to_numpy(dtype=np.float64)

        # Small-denominator-safe ratios (prevents likes=0/views=0 noise spikes on nano channels).
        valid_views = views >= 100
        if np.any(valid_views):
            epv_val = float(
                np.median((likes[valid_views] + comments[valid_views]) / views[valid_views])
            )
        else:
            epv_val = float((np.sum(likes) + np.sum(comments)) / max(float(np.sum(views)), 100.0))

        valid_likes = likes >= 10
        if np.any(valid_likes):
            ctl_val = float(np.median(comments[valid_likes] / likes[valid_likes]))
        else:
            ctl_val = float(np.sum(comments) / max(float(np.sum(likes)), 10.0))

        mean_views = float(np.mean(views))
        std_views = float(np.std(views))
        view_cv = std_views / max(mean_views, 1.0)

        # Only compute views_to_followers_ratio when historical followers_at_publish exists.
        vtf: float | None = None
        if "followers_at_publish" in grp.columns:
            fol_vals = pd.to_numeric(grp["followers_at_publish"], errors="coerce").dropna()
            fol_vals = fol_vals[fol_vals > 0]
            if len(fol_vals) >= 1:
                med_fol = float(np.median(fol_vals))
                vtf = float(np.median(views) / max(med_fol, 1.0))

        # Tier label (prefers explicit column; falls back to follower snapshot ONLY for bucketing).
        raw_tier = meta.get("tier")
        if raw_tier in {"nano", "micro", "mid_tier", "macro", "mega"}:
            tier = str(raw_tier)
        else:
            fol_bucket = meta.get("latest_followers") or meta.get("subscribers")
            tier = _infer_tier(float(fol_bucket) if fol_bucket is not None else None)

        # Concatenate public text fields safely (no handles/channel IDs).
        text_parts: list[str] = []
        for tcol in ("title", "description", "tags", "topic_slug"):
            if tcol in grp.columns:
                sample = grp[tcol].dropna().astype(str).head(25).tolist()
                text_parts.extend(sample)
        for mcol in ("bio", "description", "primary_topic_slug", "category"):
            if mcol in meta and pd.notna(meta[mcol]):
                text_parts.append(str(meta[mcol]))

        embedding = meta.get("embedding")
        emb_list: list[float] | None = None
        if embedding is not None and isinstance(embedding, (list, tuple, np.ndarray)):
            emb_list = [float(x) for x in embedding]

        inputs.append(
            CreatorAuditInput(
                creator_id=cid_str,
                tier=tier,  # type: ignore[arg-type]
                display_alias=str(meta["display_alias"]) if meta.get("display_alias") else None,
                primary_topic_slug=(
                    str(meta["primary_topic_slug"]) if meta.get("primary_topic_slug") else None
                ),
                sample_text=" ".join(text_parts)[:6000],
                embedding=emb_list,
                sample_posts_used=int(len(grp)),
                engagement_per_view=float(np.clip(epv_val, 0.0, 5.0)),
                comment_to_like_ratio=float(np.clip(ctl_val, 0.0, 5.0)),
                view_spike_cv=float(np.clip(view_cv, 0.0, 20.0)),
                views_to_followers_ratio=vtf,
            )
        )

    return inputs
