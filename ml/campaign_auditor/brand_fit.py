"""Brand-fit scoring: offline MiniLM embeddings + lean zero-PyTorch runtime scorer.

Pre-compute creator embeddings OFFLINE with ``compute_offline_embeddings()``
(requires optional ``sentence-transformers`` package) and persist them so the
production Cloud Run image stays PyTorch-free. When embeddings are not yet present,
``BrandFitScorer`` falls back gracefully to deterministic TF-IDF / lexical overlap.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

DEFAULT_MINILM_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "are",
        "was",
        "you",
        "your",
        "have",
        "has",
        "our",
        "want",
        "will",
        "over",
        "into",
        "about",
        "more",
        "best",
        "very",
        "india",
        "indian",
        "next",
        "month",
        "week",
        "weeks",
        "lakh",
        "crore",
        "budget",
    }
)


def compute_offline_embeddings(
    texts: Sequence[str],
    model_name: str = DEFAULT_MINILM_MODEL,
) -> list[list[float]]:
    """Compute L2-normalized MiniLM embeddings offline (optional dependency)."""
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise ImportError(
            "Offline embedding generation requires 'sentence-transformers'. "
            "Install it in your offline notebook/ML env (do NOT ship PyTorch to Cloud Run)."
        ) from exc

    model = SentenceTransformer(model_name)
    vectors = model.encode(list(texts), normalize_embeddings=True, show_progress_bar=False)
    return [[float(x) for x in row] for row in vectors]


def cosine_from_vectors(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Bounded cosine similarity mapped into ``[0.0, 1.0]`` without PyTorch."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float64)
    b = np.asarray(vec_b, dtype=np.float64)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom <= 1e-12 or not math.isfinite(denom):
        return 0.0
    cos = float(np.dot(a, b) / denom)
    # Map [-1, 1] cosine conservatively onto [0, 1] keeping positive similarities intuitive.
    return round(float(np.clip(cos, 0.0, 1.0)), 4)


def _clean_tokens(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS}


class BrandFitScorer:
    """Scores creator-to-brief topical fit using pre-computed MiniLM or TF-IDF fallback."""

    def score_batch(
        self,
        brief_text: str,
        creator_texts: Sequence[str],
        *,
        brief_embedding: Sequence[float] | None = None,
        creator_embeddings: Sequence[Sequence[float] | None] | None = None,
        product_keywords: Sequence[str] | None = None,
    ) -> list[tuple[float, str]]:
        """Return ``(brand_fit_score, method)`` for each creator in order."""
        n = len(creator_texts)
        if n == 0:
            return []

        # Enrich brief query with structured keywords from Goal Parser when supplied.
        query = brief_text.strip()
        if product_keywords:
            query = f"{query} {' '.join(product_keywords)}".strip()

        # Prepare lexical/TF-IDF fallback scores for any creators lacking embeddings.
        fallback_scores = self._score_tfidf_lexical(query, creator_texts, product_keywords)

        results: list[tuple[float, str]] = []
        for idx in range(n):
            c_emb = (
                creator_embeddings[idx]
                if creator_embeddings is not None and idx < len(creator_embeddings)
                else None
            )
            if (
                brief_embedding is not None
                and c_emb is not None
                and len(brief_embedding) == len(c_emb)
            ):
                score = cosine_from_vectors(brief_embedding, c_emb)
                results.append((score, "minilm_cosine"))
            else:
                results.append((fallback_scores[idx], "tfidf_lexical_fallback"))
        return results

    def _score_tfidf_lexical(
        self,
        query: str,
        creator_texts: Sequence[str],
        product_keywords: Sequence[str] | None = None,
    ) -> list[float]:
        if not query.strip():
            return [0.5] * len(creator_texts)

        docs = [query, *[t or "" for t in creator_texts]]
        try:
            vec = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", min_df=1)
            mat = vec.fit_transform(docs)
            sims = cosine_similarity(mat[0:1], mat[1:]).ravel()
        except ValueError:
            sims = np.zeros(len(creator_texts), dtype=np.float64)

        kw_tokens = _clean_tokens(" ".join(product_keywords or ())) | _clean_tokens(query)
        scores: list[float] = []
        for idx, text in enumerate(creator_texts):
            doc_tokens = _clean_tokens(text or "")
            overlap = (len(kw_tokens & doc_tokens) / max(len(kw_tokens), 1)) if kw_tokens else 0.0
            # Blend TF-IDF cosine with keyword hit ratio, smoothly calibrated into [0, 1].
            blended = 0.65 * float(sims[idx]) + 0.35 * overlap
            # Mild calibration lift so strong topical matches sit around 0.70–0.96.
            calibrated = float(np.clip(blended * 1.35 + (0.08 if overlap > 0 else 0.0), 0.05, 0.98))
            scores.append(round(calibrated, 4))
        return scores
