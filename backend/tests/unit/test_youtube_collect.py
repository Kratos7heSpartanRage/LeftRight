"""Recent-upload discovery and the quota budget (no network)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pandas as pd
import pytest
from pipelines.etl import youtube_api_collect as yt

RECENT = (datetime.now(UTC) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")


def handler(request: httpx.Request) -> httpx.Response:
    q = dict(request.url.params)
    path = request.url.path.rsplit("/", 1)[-1]
    if path == "search":
        assert q["type"] == "video"
        assert q["publishedAfter"] < q["publishedBefore"]
        items = [{"snippet": {"channelId": f"{q['q']}-{i}"}} for i in range(2)]
    elif path == "channels":
        items = [
            {
                "id": cid,
                "snippet": {"country": "US"} if n == 0 else {},
                "statistics": {"subscriberCount": "5000"},
                "contentDetails": {"relatedPlaylists": {"uploads": f"UU{cid}"}},
            }
            for n, cid in enumerate(q["id"].split(","))
        ]
    elif path == "playlistItems":
        items = [{"contentDetails": {"videoId": f"v-{q['playlistId']}"}}]
    else:
        items = [
            {
                "id": v,
                "snippet": {"publishedAt": RECENT, "title": v},
                "statistics": {"viewCount": "10"},
                "contentDetails": {"duration": "PT2M"},
            }
            for v in q["id"].split(",")
        ]
    return httpx.Response(200, json={"items": items})


@pytest.fixture
def collect(monkeypatch, tmp_path):
    real = httpx.Client
    monkeypatch.setattr(
        yt.httpx, "Client", lambda **kw: real(**kw, transport=httpx.MockTransport(handler))
    )

    def run(max_quota):
        c, p, used = yt.collect_and_pseudonymize(
            "k", "salt", [], True, 30, 50, 21, tmp_path, True, max_quota
        )
        return pd.read_parquet(c), pd.read_parquet(p), used

    return run


def test_recent_uploads_balances_verticals_and_keeps_posts_with_their_creator(collect):
    creators, posts, _ = collect(None)
    assert len(creators) == 29  # one of 30 states another country
    assert creators["primary_topic_slug"].value_counts().min() >= 4
    # The fake names each video after its channel, whose query belongs to one vertical.
    query = posts["title"].str.removeprefix("v-UU").str.rsplit("-", n=1).str[0]
    vertical = {
        q: v
        for d in (yt.VERTICAL_DISCOVERY_QUERIES, yt.EXTRA_VIDEO_QUERIES)
        for v, qs in d.items()
        for q in qs
    }
    assert (query.map(vertical) == posts["topic_slug"]).all()
    assert len(posts) == 29


def test_quota_budget_keeps_finished_work(collect):
    searches = 100 * sum(
        len(q) for d in (yt.VERTICAL_DISCOVERY_QUERIES, yt.EXTRA_VIDEO_QUERIES) for q in d.values()
    )
    creators, posts, used = collect(searches + 1 + 21)
    assert used <= searches + 22
    assert len(creators) == 29
    assert 0 < posts["creator_id"].nunique() < 29
