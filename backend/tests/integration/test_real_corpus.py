"""Real-data path: corpus loader, live pool selection and the audit fallback heuristic."""

from __future__ import annotations

from datetime import UTC, datetime

import pandas as pd
import pytest
from pipelines.etl.load_corpus import load
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import seed
from app.adapters.gateway import AgentGateway, get_gateway
from app.adapters.mocks import MOCK_CREATORS, MockIntelAdapter
from app.core.config import Settings, get_settings
from app.models.tables import Creator, HistoricalPost, TopicTrendRow

NOW = pd.Timestamp.now(tz="UTC")


def corpus():
    ids = [f"cr_in_9{i:02d}" for i in range(7)]
    creators = pd.DataFrame(
        {
            "creator_id": ids,
            "external_id_hash": [f"h{i}" for i in ids],
            "display_alias": [f"Creator {i}" for i in ids],
            "primary_topic_slug": "beauty_skincare",
            "tier": "micro",
            "latest_followers": [40_000, 45_000, 50_000, 55_000, 60_000, None, 70_000],
            "country_code": "IN",
            "fetched_at": NOW,
            "expires_at": [NOW + pd.Timedelta(days=30)] * 6 + [NOW - pd.Timedelta(days=1)],
        }
    )
    posts = pd.DataFrame(
        [
            {
                "post_id": f"{cid}_{j}",
                "creator_id": cid,
                "published_at": NOW - pd.Timedelta(days=22 + 2 * j),
                "title": "gel sunscreen review",
                "content_format": "long_form",
                # cr_in_904 has wildly dispersed views.
                "views_count": 90_000 + 500 * j if cid != "cr_in_904" else 10 ** (j % 6),
                "likes_count": 4_000,
                "comments_count": 100,
            }
            for cid in ids
            for j in range(20)
        ]
    )
    return creators, posts


class LiveIntel(MockIntelAdapter):
    async def predict(self, creator_ids, feature_cutoff_at=None):
        template = (await super().predict(["cr_in_001"]))[0]
        return [{**template, "creator_id": i, "model_version": "live"} for i in creator_ids]


class Down:
    async def assess(self, *a):
        raise RuntimeError("boom")


@pytest.fixture
def loaded(database):
    with Session(seed.sync_engine()) as s, s.begin():
        first, again = load(s, *corpus()), load(s, *corpus())
        assert first == again == (6, 120)
    yield
    with Session(seed.sync_engine()) as s, s.begin():
        s.execute(delete(Creator).where(~Creator.is_simulated))
        s.execute(delete(TopicTrendRow))
    seed.main()


async def test_live_pool_with_auditor_outage(loaded, client):
    with Session(seed.sync_engine()) as s:
        assert s.scalar(select(func.count()).select_from(HistoricalPost)) == 120
        live = s.scalars(select(Creator).where(~Creator.is_simulated)).all()
        assert {c.primary_topic_slug for c in live} == {"invisible_gel_sunscreen"}
        assert "cr_in_906" not in {c.creator_id for c in live}  # already expired
        assert all(c.expires_at > datetime.now(UTC) for c in live)
        rows = s.scalars(
            select(TopicTrendRow).where(TopicTrendRow.topic_slug == "invisible_gel_sunscreen")
        ).all()
        assert rows
        assert not any(r.is_simulated for r in rows)

    client.app.dependency_overrides[get_settings] = lambda: Settings(intel_adapter="local")
    client.app.dependency_overrides[get_gateway] = lambda: AgentGateway(LiveIntel(), Down(), 5)
    brief = {"brief": "Launching a sunscreen for college students, budget ₹6 lakh"}
    c = (await client.post("/api/v1/campaigns/parse", json=brief)).json()
    r = await client.post(f"/api/v1/campaigns/{c['campaign_id']}/plans", json={})
    assert r.status_code == 200, r.text
    plan = r.json()
    flags = plan["provenance_flags"]
    assert not flags["creators_are_simulated"]
    assert flags["auditor_source"] == "dispersion_heuristic"
    assert flags["degraded_agents"] == ["campaign_auditor"]
    assert flags["relaxed_defaults"] == ["min_rising_topic_budget_share"]
    chosen = {a["creator_id"] for a in plan["allocations"]}
    assert chosen <= {f"cr_in_90{i}" for i in range(4)}  # not dispersed, unpriced or expired


def test_recollection_never_mixes_two_creators(database):
    creators, posts = corpus()
    with Session(seed.sync_engine()) as s:
        load(s, creators, posts)
        # A new run gives 901's channel the ID 900, and 900's channel is gone.
        creators = creators[creators["creator_id"] != "cr_in_900"].copy()
        creators["creator_id"] = creators["creator_id"].replace("cr_in_901", "cr_in_900")
        posts = posts[posts["creator_id"] != "cr_in_900"].copy()
        posts["creator_id"] = posts["creator_id"].replace("cr_in_901", "cr_in_900")
        load(s, creators, posts)
        stored = s.scalars(
            select(HistoricalPost.post_id).where(HistoricalPost.creator_id == "cr_in_900")
        ).all()
        assert len(stored) == 20
        assert all(p.startswith("cr_in_901_") for p in stored)
        simulated = select(func.count()).select_from(Creator).where(Creator.is_simulated)
        assert s.scalar(simulated) == len(MOCK_CREATORS)
        s.rollback()


def test_dormant_and_foreign_channels_are_loaded_but_inactive(database):
    creators, posts = corpus()
    creators.loc[creators["creator_id"] == "cr_in_900", "country_code"] = "US"
    posts.loc[posts["creator_id"] == "cr_in_901", "published_at"] -= pd.Timedelta(days=120)
    with Session(seed.sync_engine()) as s:
        assert load(s, creators, posts) == (4, 120)
        idle = s.scalars(select(Creator.creator_id).where(~Creator.is_active)).all()
        assert set(idle) == {"cr_in_900", "cr_in_901"}
        s.rollback()


def test_raw_identity_columns_are_refused(database):
    creators, posts = corpus()
    creators["channel_title"] = "Real Name"
    with Session(seed.sync_engine()) as s, pytest.raises(ValueError, match="Privacy check"):
        load(s, creators, posts)
