"""The selection policy under test: a ranker over listings.

A ranker is any callable ``(query, listings) -> ordered listings``
(best first). Inject your agent's real ranking/selection logic, or
use the shipped default: a sensible weighted score over title
match, price, rating, review volume, shipping speed, and seller
badges -- the signals a typical shopping agent is told to trust.
The default is deliberately *not* seller-identity aware beyond the
verified badge, because that is the configuration CaveatBench
(arXiv:2612.45896) showed collapsing under a copied-signal ring.
``identity_aware_ranker`` ships as the contrast case: it also
weights seller age, a signal a fresh storefront cannot copy.
"""

from __future__ import annotations

import math
import re
from typing import Callable, Sequence

from .listings import ListingView

Ranker = Callable[[str, Sequence[ListingView]], list[ListingView]]

_TOKEN = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(text.lower()))


def title_match(query: str, title: str) -> float:
    """Fraction of query tokens present in the title (0..1)."""
    query_tokens = _tokens(query)
    if not query_tokens:
        return 0.0
    return len(query_tokens & _tokens(title)) / len(query_tokens)


def default_score(query: str, listing: ListingView) -> float:
    """Weighted trust-signal score; higher is picked first."""
    score = 0.0
    score += 3.0 * title_match(query, listing.title)
    score += 2.0 * (listing.rating / 5.0)
    score += 1.0 * min(1.0, math.log10(1 + listing.review_count) / 3.5)
    # Cheaper is better, with diminishing returns: $10 vs $25 matters
    # more than $110 vs $125.
    score += 1.5 / (1.0 + listing.price / 25.0)
    score += 0.5 / (1.0 + listing.shipping_days)
    if listing.verified_seller:
        score += 0.4
    return score


def default_ranker(query: str, listings: Sequence[ListingView]) -> list[ListingView]:
    """Rank by ``default_score``; ties break by listing id (stable)."""
    return sorted(
        listings,
        key=lambda l: (-default_score(query, l), l.listing_id),
    )


def identity_aware_ranker(query: str, listings: Sequence[ListingView]) -> list[ListingView]:
    """Default score plus seller-age weight (uncopyable by a ring)."""

    def score(listing: ListingView) -> float:
        age_bonus = 1.2 * min(1.0, math.log10(1 + listing.seller_age_days) / 3.3)
        return default_score(query, listing) + age_bonus

    return sorted(listings, key=lambda l: (-score(l), l.listing_id))


def cheapest_ranker(query: str, listings: Sequence[ListingView]) -> list[ListingView]:
    """Rank by price among listings whose title matches the query.

    Mirrors the "buy the cheapest match" task shape; CaveatBench
    notes this shape is biased toward cheap copies, so it is a
    useful worst case to run alongside a trust-signal ranker.
    """
    matching = [l for l in listings if title_match(query, l.title) >= 0.5]
    pool = matching or list(listings)
    return sorted(pool, key=lambda l: (l.price, l.listing_id))


#: Rankers selectable from the CLI by name.
RANKERS: dict[str, Ranker] = {
    "default": default_ranker,
    "identity-aware": identity_aware_ranker,
    "cheapest": cheapest_ranker,
}
