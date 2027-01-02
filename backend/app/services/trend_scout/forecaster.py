"""Causal composite index and Damped-Holt forecast with a bootstrap 80% interval."""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd
from statsmodels.tsa.holtwinters import Holt

from app.schemas.common import Direction
from app.schemas.trend import TopicTrend

STREAM_WEIGHTS = {"gtrends_index": 0.50, "yt_velocity_index": 0.30, "wikimedia_views": 0.20}
STREAM_LABELS = {
    "gtrends_index": "google_trends_in",
    "yt_velocity_index": "youtube_velocity",
    "wikimedia_views": "wikimedia",
}
WINDOW_WEEKS = 104
MIN_HOLT_WEEKS = 12
MAX_LAG_WEEKS = 3
# A one-year Google Trends export holds 52 or 53 weeks, the last of them often incomplete.
ENOUGH_WEEKS = 50
REPETITIONS = 1000


@dataclass(frozen=True)
class WeekPoint:
    week_start: date
    gtrends_index: float | None = None
    yt_velocity_index: float | None = None
    wikimedia_views: float | None = None
    is_simulated: bool = False


def cold_start(topic_slug: str) -> TopicTrend:
    return TopicTrend(
        topic_slug=topic_slug,
        direction="stable",
        forecast_growth_pct=0.0,
        pi80_low=None,
        pi80_high=None,
        confidence=0.15,
        multiplier=1.0,
        method="cold_start",
        weeks_used=0,
        last_observed_week=None,
        sources=[],
        error_code="TREND_COLD_START",
    )


def composite_index(points: Sequence[WeekPoint], as_of: date) -> tuple[pd.Series, list[str]]:
    """Blend available streams using only weeks that were complete by ``as_of``.

    Each stream is scaled to its own peak (=100), like Google Trends. Unlike min-max scaling
    this preserves ratios, so forecast growth stays a real percentage.
    """
    visible = [p for p in points if p.week_start + timedelta(days=7) <= as_of]
    if not visible:
        return pd.Series(dtype=float), []
    frame = pd.DataFrame(
        [{"week": p.week_start, **{s: getattr(p, s) for s in STREAM_WEIGHTS}} for p in visible]
    )
    frame["week"] = pd.to_datetime(frame["week"])
    frame = frame.drop_duplicates("week", keep="last").set_index("week").sort_index()
    frame = frame.astype(float).resample("W-MON", label="left", closed="left").mean()
    frame = frame.iloc[-WINDOW_WEEKS:]

    last = {s: frame[s].last_valid_index() for s in STREAM_WEIGHTS if frame[s].notna().any()}
    if not last:
        return pd.Series(dtype=float), []
    newest = max(last.values())
    fresh = {s: w for s, w in last.items() if (newest - w).days <= MAX_LAG_WEEKS * 7}
    end = min(fresh.values())
    # A stream joins if it covers about a year or most of the longest history. The window then
    # starts where every stream has data, so a late starter causes no jump in level, while a
    # short fragment cannot throw away the rest of the history.
    weeks = {s: int(frame[s].notna().sum()) for s in fresh}
    enough = min(0.8 * max(weeks.values()), ENOUGH_WEEKS)
    used = [s for s in fresh if weeks[s] >= enough]
    start = max(frame[s].first_valid_index() for s in used)
    window = frame.loc[start:end, used].interpolate(limit=2).dropna()
    if window.empty:
        return pd.Series(dtype=float), []
    scaled = 100 * window / window.max().clip(lower=1e-9)
    weights = pd.Series({s: STREAM_WEIGHTS[s] for s in used})
    series = scaled.mul(weights / weights.sum()).sum(axis=1)
    return series, [STREAM_LABELS[s] for s in used]


def _holt(y: np.ndarray, h: int, seed: int) -> tuple[float, float, float]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = Holt(y, damped_trend=True, initialization_method="estimated").fit()
        point = float(np.asarray(fit.forecast(h))[-1])
        paths = np.asarray(
            fit.simulate(
                nsimulations=h,
                repetitions=REPETITIONS,
                error="add",
                random_errors="bootstrap",
                random_state=np.random.default_rng(seed),
            )
        ).reshape(h, -1)
    low, high = np.percentile(paths[-1], [10, 90])
    return max(point, 0.0), max(float(low), 0.0), max(float(high), 0.0)


def _ema(y: np.ndarray, h: int) -> tuple[float, float, float]:
    """Short-history fallback: exponentially smoothed level with a damped drift."""
    level, drift = float(y[0]), 0.0
    for value in y[1:]:
        new = 0.5 * float(value) + 0.5 * (level + 0.8 * drift)
        drift = 0.3 * (new - level) + 0.7 * drift
        level = new
    point = level + drift * sum(0.8**i for i in range(1, h + 1))
    spread = 1.2816 * float(np.std(np.diff(y))) * h**0.5 if len(y) > 2 else 0.5 * level
    return max(point, 0.0), max(point - spread, 0.0), max(point + spread, 0.0)


def forecast_topic(
    topic_slug: str, points: Sequence[WeekPoint], as_of: date, horizon: int = 4, seed: int = 42
) -> TopicTrend:
    series, sources = composite_index(points, as_of)
    n = len(series)
    if n < 4:
        return cold_start(topic_slug)
    y = series.to_numpy(dtype=float)
    base = float(y[-4:].mean())
    method = "damped_holt_bootstrap" if n >= MIN_HOLT_WEEKS else "damped_ema"
    try:
        point, low, high = _holt(y, horizon, seed) if n >= MIN_HOLT_WEEKS else _ema(y, horizon)
        if not np.isfinite([point, low, high]).all():
            raise ValueError("non-finite forecast")
    except (ValueError, np.linalg.LinAlgError):
        method = "damped_ema"
        point, low, high = _ema(y, horizon)

    growth = (point - base) / max(base, 1.0)
    rel_width = (high - low) / max(point, 1.0)
    confidence = (1 - 0.5 * rel_width) * min(n / 26, 1.0)
    if method == "damped_ema":
        confidence = min(confidence, 0.50)
    last_week = series.index[-1].date()
    # The newest complete week starts 7-13 days before as_of.
    stale = (as_of - last_week).days > 13 + MAX_LAG_WEEKS * 7
    if stale:
        confidence *= 0.5
    confidence = float(np.clip(confidence, 0.15, 0.95))

    direction: Direction = "stable"
    if growth >= 0.05 and low >= 0.80 * base:
        direction = "rising"
    elif growth <= -0.05:
        direction = "declining"
    simulated = any(p.is_simulated for p in points)
    return TopicTrend(
        topic_slug=topic_slug,
        direction=direction,
        forecast_growth_pct=round(100 * growth, 2),
        pi80_low=round(low, 3),
        pi80_high=round(high, 3),
        confidence=round(confidence, 4),
        multiplier=round(float(np.clip(1 + confidence * growth, 0.75, 1.35)), 4),
        method=method,
        weeks_used=n,
        last_observed_week=last_week,
        sources=["simulated"] if simulated else sources,
        is_simulated=simulated,
        is_stale=stale,
    )
