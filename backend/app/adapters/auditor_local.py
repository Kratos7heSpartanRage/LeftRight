"""In-process Campaign Auditor (Contract B) over Member 3's ``ml.campaign_auditor``."""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import structlog

from app.adapters.embedder import MODEL_NAME, MiniLMEmbedder, calibrated_fit, product_text
from app.adapters.ports import AgentUnavailableError, CategoryMatch
from app.schemas.campaign import Constraints
from app.services.goal_parser.extraction import CATEGORY_KEYWORDS
from app.services.trend_scout.topics import CREATOR_KINDS, TOPIC_BY_SLUG

log = structlog.get_logger()
GOOD_FIT = Constraints().min_brand_fit
# The kind of creator the brief calls for counts twice. Its description nudges the brief's vector,
# and other kinds need a raw cosine 0.083 higher: a fit of 0.80 instead of 0.70. On 9 briefs not
# used to choose these, the right kind rose from 64% to 86% of the creators that fit, with at
# least 41 each. A kind is only the search that found the creator, so treat this as a rough check.
KIND_WEIGHT = 0.5
OTHER_KIND_PENALTY = 0.083
KINDS = tuple(CREATOR_KINDS)


class AuditorLocalAdapter:
    """Fits the anomaly baseline once on mature posts, then scores per brief."""

    def __init__(self, data_dir: Path) -> None:
        self.creators_path = data_dir / "youtube_in_creators.parquet"
        self.posts_path = data_dir / "youtube_in_posts.parquet"
        self.embeddings_path = data_dir / "creator_embeddings.parquet"
        self.model_dir = data_dir / "minilm"
        self._lock = threading.Lock()
        self._auditor: Any = None
        self._inputs: dict[str, Any] = {}
        self._embedder: MiniLMEmbedder | None = None
        self._kinds: Any = None
        self._vectors: Any = None
        self._words: Any = None
        self._word_kinds: Any = None

    def _load(self) -> None:
        with self._lock:
            if self._auditor is not None:
                return
            if not self.creators_path.exists() or not self.posts_path.exists():
                raise AgentUnavailableError("auditor corpus is not mounted")
            import pandas as pd
            from ml.campaign_auditor import CampaignAuditor
            from ml.campaign_auditor.brand_fit import BrandFitScorer
            from ml.campaign_auditor.isolation_forest import build_creator_features_from_parquets

            now = pd.Timestamp(datetime.now(UTC))
            items = build_creator_features_from_parquets(
                self.creators_path, self.posts_path, cutoff_at=now
            )
            if self.embeddings_path.exists() and self.model_dir.exists():
                frame = pd.read_parquet(self.embeddings_path)
                if set(frame["model_name"]) != {MODEL_NAME}:
                    raise AgentUnavailableError("creator embeddings come from another model")
                vectors = dict(zip(frame["creator_id"], frame["embedding"], strict=True))
                slugs = pd.read_parquet(
                    self.creators_path, columns=["creator_id", "primary_topic_slug"]
                )
                kinds = {
                    str(c): TOPIC_BY_SLUG[t].category
                    for c, t in zip(slugs["creator_id"], slugs["primary_topic_slug"], strict=True)
                    if t in TOPIC_BY_SLUG
                }

                def vector(cid: str) -> list[float]:
                    flags = [float(kinds.get(cid) == k) for k in KINDS]
                    return [*(float(x) for x in vectors[cid]), *flags]

                items = [
                    i.model_copy(update={"embedding": vector(i.creator_id)})
                    if i.creator_id in vectors
                    else i
                    for i in items
                ]
                self._embedder = MiniLMEmbedder(self.model_dir)
            else:  # Member 3's scorer then uses TF-IDF, which rarely reaches the 0.70 minimum.
                log.warning("brand_fit_embeddings_missing")

            class CalibratedScorer(BrandFitScorer):  # type: ignore[misc]
                def score_batch(self, *args: Any, **kwargs: Any) -> list[tuple[float, str]]:
                    brief, vectors = kwargs.get("brief_embedding"), kwargs["creator_embeddings"]
                    if brief is not None and all(v is not None for v in vectors):
                        # The base class would also run TF-IDF for everyone and discard it.
                        cosines = np.asarray(vectors) @ np.asarray(brief)
                        return [(calibrated_fit(float(c)), "minilm_cosine") for c in cosines]
                    return [
                        (calibrated_fit(s) if method == "minilm_cosine" else s, method)
                        for s, method in super().score_batch(*args, **kwargs)
                    ]

            if self._embedder:
                known = [i for i in items if i.embedding is not None and i.creator_id in kinds]
                self._kinds = np.array([kinds[i.creator_id] for i in known])
                self._vectors = np.array([i.embedding for i in known], dtype=np.float32)
                words = [(k, w) for k, ws in CATEGORY_KEYWORDS.items() for w in ws]
                self._word_kinds = np.array([k for k, _ in words])
                self._words = self._embedder.encode([w for _, w in words])
            self._inputs = {i.creator_id: i for i in items}
            self._auditor = CampaignAuditor(brand_fit_scorer=CalibratedScorer()).fit(items)

    def _query(self, brief: str, keywords: Sequence[str]) -> Any:
        """The brief's vector, leaning towards the kind of creator named in the keywords.

        Creator vectors end in one flag per kind, so the penalty is part of the dot product.
        """
        assert self._embedder is not None
        flags = np.zeros(len(KINDS), dtype=np.float32)
        kind = next((k for k, phrase in CREATOR_KINDS.items() if phrase in keywords), None)
        if kind is None:
            return np.append(self._embedder.encode([product_text(brief)])[0], flags)
        product, wanted = self._embedder.encode([product_text(brief), CREATOR_KINDS[kind]])
        both = product + KIND_WEIGHT * wanted
        flags[:] = -OTHER_KIND_PENALTY
        flags[KINDS.index(kind)] = 0
        return np.append(both / np.linalg.norm(both), flags)

    def _closest(self, brief: str) -> list[CategoryMatch] | None:
        self._load()
        if self._embedder is None:
            return None
        query = self._query(brief, [])
        cosines = self._vectors @ query
        likeness = self._words @ query[: self._words.shape[1]]
        out = []
        for kind in np.unique(self._kinds):
            fits = [calibrated_fit(float(c)) for c in np.sort(cosines[self._kinds == kind])[::-1]]
            top = fits[:10]
            # On 61 products the word list misses, creators alone found the right kind for 45 and
            # adding the three most similar known product words found it for 51.
            words = np.sort(likeness[self._word_kinds == kind])[-3:]
            score = sum(top) / len(top) + (float(words.mean()) if words.size else 0.0)
            out.append(CategoryMatch(str(kind), score, sum(f >= GOOD_FIT for f in fits)))
        return sorted(out, key=lambda m: -m.score)

    async def closest_categories(self, brief: str) -> list[CategoryMatch] | None:
        """Kinds of creator, closest first: how well their best ten fit, plus similar products."""
        return await asyncio.to_thread(self._closest, brief)

    def _assess(
        self, brief: str, keywords: Sequence[str], ids: Sequence[str]
    ) -> tuple[str, list[dict[str, Any]]]:
        self._load()
        wanted = [self._inputs[i] for i in ids if i in self._inputs]
        vector = self._query(brief, keywords) if self._embedder else None
        response = self._auditor.assess_batch(
            brief_text=brief,
            creators=wanted,
            product_keywords=list(keywords),
            brief_embedding=None if vector is None else vector.tolist(),
        )
        rows = [a.model_dump() for a in response.assessments]
        for row in rows:  # The score is calibrated, so do not describe it as a raw cosine.
            row["evidence"] = [
                e.replace("cosine similarity", "calibrated topic similarity")
                for e in row["evidence"]
            ]
        return response.auditor_version, rows

    async def assess(
        self, brief_text: str, product_keywords: Sequence[str], creator_ids: Sequence[str]
    ) -> tuple[str, list[dict[str, Any]]]:
        return await asyncio.to_thread(self._assess, brief_text, product_keywords, creator_ids)
