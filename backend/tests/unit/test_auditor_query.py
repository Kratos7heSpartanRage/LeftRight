"""How the brief and the wanted kind of creator become the vector creators are compared with."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from app.adapters.auditor_local import KINDS, OTHER_KIND_PENALTY, AuditorLocalAdapter
from app.services.trend_scout.topics import CREATOR_KINDS


class Axes:
    """Gives the brief and the kind's description an axis each, so a blend shows both."""

    def encode(self, texts):
        return np.eye(2, dtype=np.float32)[[int("creators" in t) for t in texts]]


def test_the_wanted_kind_is_preferred_and_the_brief_still_leads():
    adapter = AuditorLocalAdapter(Path("unused"))
    adapter._embedder = Axes()  # type: ignore[assignment]
    plain = adapter._query("A coffee brand", ["coffee"])
    assert plain.tolist() == [1, 0] + [0] * len(KINDS)

    q = adapter._query("A coffee brand", ["coffee", CREATOR_KINDS["food_beverage"]])
    assert q[0] > q[1] > 0
    assert np.linalg.norm(q[:2]) == pytest.approx(1)
    same_content = np.array([0.6, 0.8])
    food, tech = (
        float(q @ np.append(same_content, np.eye(len(KINDS))[KINDS.index(k)]))
        for k in ("food_beverage", "tech_gadgets")
    )
    assert food - tech == pytest.approx(OTHER_KIND_PENALTY)
