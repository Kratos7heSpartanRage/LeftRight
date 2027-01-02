"""Trend Scout: leakage, bounds, fallbacks, and the ETL parsers that feed it."""

from __future__ import annotations

from datetime import date, timedelta

import httpx
import numpy as np
import pandas as pd
import pytest
from pipelines.etl.gtrends_csv_load import parse_export
from pipelines.etl.load_corpus import topic_velocity
from pipelines.etl.wikimedia_trends import fetch_daily, to_complete_weeks

from app.services.trend_scout.forecaster import WeekPoint, composite_index, forecast_topic
from app.services.trend_scout.topics import match_topic

START = date(2025, 1, 6)
rng = np.random.default_rng(0)


def series(values, stream="gtrends_index", start=START):
    return [
        WeekPoint(start + timedelta(weeks=i), **{stream: float(v)}) for i, v in enumerate(values)
    ]


def after(points):
    return points[-1].week_start + timedelta(days=7)


def test_future_and_incomplete_weeks_are_invisible():
    points = series(50 + rng.normal(0, 1, 60))
    as_of = points[39].week_start + timedelta(days=7)
    spiked = points[:40] + series([9_999] * 20, start=points[40].week_start)
    assert forecast_topic("t", points[:40], as_of) == forecast_topic("t", spiked, as_of)
    day_before = as_of - timedelta(days=1)
    assert len(composite_index(points, day_before)[0]) == 39


def test_rising_flat_and_declining():
    noise = rng.normal(0, 0.3, 60)
    up = np.concatenate([np.full(44, 40.0), 40 * 1.05 ** np.arange(1, 17)]) + noise
    for values, expected in ((up, "rising"), (50 + noise, "stable"), (up[::-1], None)):
        points = series(values)
        t = forecast_topic("t", points, after(points))
        assert t.method == "damped_holt_bootstrap"
        assert 0.75 <= t.multiplier <= 1.35
        assert 0.15 <= t.confidence <= 0.95
        assert t.pi80_low <= t.pi80_high
        if expected:
            assert t.direction == expected
    down = series(np.concatenate([np.full(40, 80.0), 80 * 0.93 ** np.arange(1, 21)]) + noise)
    assert forecast_topic("t", down, after(down)).direction == "declining"


def test_forecast_is_deterministic():
    points = series(50 + rng.normal(0, 2, 40))
    assert forecast_topic("t", points, after(points)) == forecast_topic("t", points, after(points))


def test_short_history_uses_ema_and_empty_is_neutral():
    points = series([40, 42, 43, 45, 47, 48, 50, 52])
    t = forecast_topic("t", points, after(points))
    assert t.method == "damped_ema"
    assert t.confidence <= 0.5
    cold = forecast_topic("t", [], START)
    assert (cold.direction, cold.confidence, cold.multiplier) == ("stable", 0.15, 1.0)
    assert cold.error_code == "TREND_COLD_START"


@pytest.mark.parametrize("values", [np.zeros(30), np.full(30, 7.0)])
def test_degenerate_series_do_not_crash(values):
    points = series(values)
    assert forecast_topic("t", points, after(points)).direction == "stable"


def test_streams_are_reweighted_and_stale_ones_dropped():
    both = [
        WeekPoint(START + timedelta(weeks=i), gtrends_index=50, wikimedia_views=1000 + i)
        for i in range(30)
    ]
    y, sources = composite_index(both, after(both))
    assert sources == ["google_trends_in", "wikimedia"]
    assert y.max() == pytest.approx(100)
    stale = [
        WeekPoint(p.week_start, p.gtrends_index if i < 20 else None, None, p.wikimedia_views)
        for i, p in enumerate(both)
    ]
    assert composite_index(stale, after(both))[1] == ["wikimedia"]


@pytest.mark.parametrize(
    ("weeks", "sources"), [(52, ["google_trends_in", "wikimedia"]), (30, ["wikimedia"])]
)
def test_a_one_year_export_joins_a_longer_history_but_a_fragment_does_not(weeks, sources):
    points = [
        WeekPoint(
            START + timedelta(weeks=i),
            gtrends_index=50.0 if i >= 104 - weeks else None,
            wikimedia_views=1000.0 + i,
        )
        for i in range(104)
    ]
    y, used = composite_index(points, after(points))
    assert used == sources
    assert len(y) == (52 if weeks == 52 else 104)


def test_old_data_is_flagged_and_trusted_less():
    points = series(50 + rng.normal(0, 1, 40))
    fresh = forecast_topic("t", points, after(points))
    old = forecast_topic("t", points, after(points) + timedelta(days=60))
    assert old.is_stale
    assert not fresh.is_stale
    assert old.confidence < fresh.confidence


def test_wikimedia_keeps_only_complete_weeks():
    daily = {START + timedelta(days=i): 10.0 for i in range(10)}
    assert to_complete_weeks(daily) == {START: 70.0}


def test_wikimedia_fetch_and_refusal():
    def reply(request):
        if "Missing" in request.url.path:
            return httpx.Response(404)
        if "Refused" in request.url.path:
            return httpx.Response(403)
        assert b"Protein_%28nutrient%29" in request.url.raw_path
        return httpx.Response(200, json={"items": [{"timestamp": "2026120100", "views": 179}]})

    with httpx.Client(transport=httpx.MockTransport(reply)) as c:
        day = date(2026, 12, 1)
        assert fetch_daily(c, "Protein_(nutrient)", day, day) == {day: 179.0}
        assert fetch_daily(c, "Missing", day, day) == {}
        with pytest.raises(SystemExit, match="contact"):
            fetch_daily(c, "Refused", day, day)


def write(path, header, step=7):
    rows = [
        f"{date(2025, 1, 5) + timedelta(days=step * i)},{v}" for i, v in enumerate(["<1", 40, 55])
    ]
    path.write_text("\n".join(["Category: All categories", "", header, *rows]), encoding="utf-8")
    return path


def test_google_trends_csv(tmp_path):
    out = parse_export(write(tmp_path / "yoga_routine.csv", "Week,yoga: (India)"))
    assert out == {
        "yoga_routine": {date(2025, 1, 6): 0.5, date(2025, 1, 13): 40.0, date(2025, 1, 20): 55.0}
    }


@pytest.mark.parametrize(
    ("name", "header", "step", "message"),
    [
        ("yoga_routine.csv", "Week,yoga: (Worldwide)", 7, "India"),
        ("not_a_topic.csv", "Week,yoga: (India)", 7, "unknown topic"),
        ("yoga_routine.csv", "Month,yoga: (India)", 7, "interest over time"),
        ("yoga_routine.csv", "Day,yoga: (India)", 1, "weekly"),
    ],
)
def test_bad_google_trends_csv(tmp_path, name, header, step, message):
    with pytest.raises(ValueError, match=message):
        parse_export(write(tmp_path / name, header, step))


def test_velocity_ignores_upload_count_growth():
    days = pd.date_range("2026-01-05", periods=140, freq="D", tz="UTC")
    rows = [
        {"creator_id": f"c{j}", "topic": "t", "published_at": d, "views_count": 1000}
        for i, d in enumerate(days)
        for j in range(1 + i // 20)
    ]
    assert set(topic_velocity(pd.DataFrame(rows))["t"].values()) == {100.0}


def test_topic_matching_falls_back_to_vertical():
    assert (
        match_topic("beauty_skincare", "Best gel sunscreen, no white cast")
        == "invisible_gel_sunscreen"
    )
    assert match_topic("beauty_skincare", "hello") == "beauty_skincare"
