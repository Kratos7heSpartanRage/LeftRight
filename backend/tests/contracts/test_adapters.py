"""Contracts A and B, the validation firewall, and OpenAPI drift."""

from __future__ import annotations

import asyncio
import json

import numpy as np
import pandas as pd
import pytest

from app.adapters.auditor_local import AuditorLocalAdapter
from app.adapters.embedder import MODEL_NAME, calibrated_fit, product_text
from app.adapters.gateway import AgentGateway, LocalIntelPort
from app.adapters.mocks import MOCK_CREATORS, MockAuditorAdapter, MockIntelAdapter
from app.adapters.ports import AgentUnavailableError
from app.core.config import REPO_ROOT

IDS = [c.creator_id for c in MOCK_CREATORS]


async def test_mocks_satisfy_both_contracts():
    gw = AgentGateway(MockIntelAdapter(), MockAuditorAdapter(), 1)
    preds = await gw.predict([*IDS, "nobody"])
    audits = await gw.assess("premium sunscreen", [], IDS)
    assert len(IDS) == len(preds.predictions) == len(audits.assessments) == 67
    assert preds.dropped_creator_ids == ["nobody"]


class BrokenIntel(MockIntelAdapter):
    async def predict(self, creator_ids, feature_cutoff_at=None):
        rows = await super().predict(creator_ids)
        rows[0]["pred_views_low"] = 1e12  # inverted
        rows[1]["pred_eng_med"] = float("nan")
        rows[2]["pred_views_low"] = -1
        return rows


async def test_corrupt_rows_are_dropped_not_solved():
    gw = AgentGateway(BrokenIntel(), MockAuditorAdapter(), 1)
    assert (await gw.predict(IDS)).dropped_creator_ids == IDS[:3]


class Slow(MockIntelAdapter):
    async def predict(self, creator_ids, feature_cutoff_at=None):
        await asyncio.sleep(5)


async def test_timeout_and_missing_artifacts_become_unavailable(tmp_path):
    for port in (Slow(), LocalIntelPort(tmp_path / "x", tmp_path / "y")):
        with pytest.raises(AgentUnavailableError):
            await AgentGateway(port, MockAuditorAdapter(), 0.05).predict(IDS)
    with pytest.raises(AgentUnavailableError):
        await AgentGateway(MockIntelAdapter(), AuditorLocalAdapter(tmp_path), 5).assess(
            "b", [], IDS
        )


async def test_tampered_model_artifact_is_never_unpickled(tmp_path):
    for name in ("model", "features"):
        (tmp_path / name).write_bytes(b"not the reviewed file")
    port = LocalIntelPort(tmp_path / "model", tmp_path / "features", "0" * 64)
    with pytest.raises(AgentUnavailableError, match="checksum"):
        await port.predict(IDS)


async def test_local_auditor_satisfies_contract_b(tmp_path, monkeypatch):
    pd.DataFrame(
        {"creator_id": [f"c{i}" for i in range(8)], "tier": "micro", "display_alias": "x",
         "primary_topic_slug": "beauty_skincare"}
    ).to_parquet(tmp_path / "youtube_in_creators.parquet")  # fmt: skip
    pd.DataFrame(
        [
            {"creator_id": f"c{i}", "published_at": pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(days=j),
             "title": "gel sunscreen review", "views_count": 1000 + 37 * i * j, "likes_count": 50 + i,
             "comments_count": 5}
            for i in range(8) for j in range(10)
        ]
    ).to_parquet(tmp_path / "youtube_in_posts.parquet")  # fmt: skip
    gw = AgentGateway(MockIntelAdapter(), AuditorLocalAdapter(tmp_path), 30)
    r = await gw.assess("sunscreen launch", ["sunscreen"], ["c0", "c1", "missing"])
    assert [a.creator_id for a in r.assessments] == ["c0", "c1"]
    assert r.dropped_creator_ids == ["missing"]

    # With embeddings: scores are calibrated and the closer creator ranks first.
    pd.DataFrame(
        {
            "creator_id": ["c0", "c1"],
            "model_name": MODEL_NAME,
            "embedding": [[1.0, 0.0], [0.35, 0.937]],
        }
    ).to_parquet(tmp_path / "creator_embeddings.parquet")
    (tmp_path / "minilm").mkdir()

    encoded = []

    class FakeEmbedder:
        def __init__(self, model_dir):
            pass

        def encode(self, texts):
            encoded.append(texts)
            return np.array([[1.0, 0.0]] * len(texts))

    monkeypatch.setattr("app.adapters.auditor_local.MiniLMEmbedder", FakeEmbedder)
    gw = AgentGateway(MockIntelAdapter(), AuditorLocalAdapter(tmp_path), 30)
    r = await gw.assess("sunscreen launch. Budget ₹10 lakh.", [], ["c0", "c1"])
    assert [round(a.brand_fit_score, 2) for a in r.assessments] == [1.0, 0.7]
    assert "cosine" not in str(r.assessments[0].evidence)
    assert encoded[-1] == ["sunscreen launch"]  # the budget is not part of the product


def test_brand_fit_calibration_and_brief_cleanup():
    assert [calibrated_fit(x) for x in (-0.2, 0, 0.35, 0.6, 0.9)] == [0, 0, 0.7, 1, 1]
    brief = "Launching a premium sunscreen for students in India. Budget ₹10 lakh. Avoid fakes"
    assert product_text(brief) == "Launching a premium sunscreen for students . Avoid fakes"
    assert product_text("Sell yoga mats, budget is around ₹6,00,000") == "Sell yoga mats"
    for typed in ("budget 10 lakh", "10 lakh budget", "budget Rs. 10,00,000", "10 lakh rupees"):
        assert product_text(f"Mango lassi for families, {typed}") == "Mango lassi for families"
    phones = "Budget smartphones for students"
    assert product_text(f"{phones}, budget of ₹10 lakh") == phones
    assert product_text("Budget ₹5 lakh") == "Budget ₹5 lakh"  # nothing else to go on


def test_openapi_matches_the_committed_contract():
    from app.main import app

    frozen = json.loads((REPO_ROOT / "docs/openapi.json").read_text(encoding="utf-8"))
    assert frozen == json.loads(json.dumps(app.openapi())), "run `make export-openapi`"
    operations = [m for p, v in frozen["paths"].items() if p.startswith("/api/v1") for m in v]
    assert len(operations) == 12  # ten contract operations, plus streaming and budget curve
