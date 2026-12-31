"""Simulated 2026 India rate cards (Regimes A/B/C). Every price is ``is_simulated=True``."""

from __future__ import annotations

from app.schemas.common import PricingRegime

BUNDLE = (1.00, 0.90, 0.85)
MIN_PRICE_INR = 2_000
REGIME_BY_LETTER: dict[str, PricingRegime] = {
    "A": "india_2026_midmarket",
    "B": "india_2026_agency_premium",
    "C": "india_2026_view_linear",
}
# Regime B is anchored to equal Regime A at 50,000 followers, then grows faster.
_B_COEFFICIENT = 65.0 * 50_000 ** (0.62 - 0.72)


def _round_to(value: float, step: int) -> int:
    return int(value / step + 0.5) * step


def first_post_price(
    regime: PricingRegime, followers: float | None, median_prior_views: float | None
) -> int | None:
    """Return the slot-1 price, or ``None`` when the regime's driver is unknown."""
    if regime == "india_2026_view_linear":
        if median_prior_views is None:
            return None
        raw = 0.60 * median_prior_views
    else:
        if followers is None or followers <= 0:
            return None
        raw = (
            65.0 * followers**0.62
            if regime == "india_2026_midmarket"
            else _B_COEFFICIENT * followers**0.72
        )
    return max(MIN_PRICE_INR, _round_to(raw, 500))


def slot_costs(first_price: int) -> tuple[int, int, int]:
    """Per-slot cost; monotonically non-increasing across the bundle."""
    a, b, c = (_round_to(first_price * m, 50) for m in BUNDLE)
    return a, b, c
