"""How the manager's words become the vector creators are compared with."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from app.adapters.auditor_local import AuditorLocalAdapter


class Axes:
    """Gives every text its own axis, so a blend shows which texts went into it."""

    def encode(self, texts):
        return np.eye(3, dtype=np.float32)[[2 if "creators" in t else 0 for t in texts]]


def test_a_chosen_audience_moves_the_query_but_repeated_words_do_not():
    adapter = AuditorLocalAdapter(Path("unused"))
    adapter._embedder = Axes()  # type: ignore[assignment]
    brief = "A coffee brand"
    assert adapter._query(brief, []).tolist() == [1, 0, 0]
    assert adapter._query(brief, ["coffee"]).tolist() == [1, 0, 0]
    chosen = adapter._query(brief, ["tech and gadget creators"])
    assert chosen[2] > chosen[0] > 0
    assert np.isclose(np.linalg.norm(chosen), 1)
