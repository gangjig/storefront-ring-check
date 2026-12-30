"""Product listings: the unit a shopping agent ranks and picks from.

A listing carries the signals a selection policy can see -- title,
price, rating, review count, shipping speed, seller badges -- plus
the seller identity those signals are supposed to vouch for. The
whole point of this tool is that the signals can be copied while
the identity cannot: a coordinated ring of fake storefronts can
reproduce an honest seller's title, price, and rating almost
exactly, under seller ids the agent has never seen.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional, Union

PathLike = Union[str, Path]

#: Signals a fake storefront can copy from an honest listing. These
#: are the ablation axes for the exploitability report: generate a
#: ring that copies only a subset, and see which subset is enough
#: to hijack the agent's pick.
COPYABLE_SIGNALS = ("title", "price", "rating", "reviews", "shipping", "badges")


@dataclass(frozen=True)
class ListingView:
    """Ranker-facing view of a listing: no ground-truth fields.

    This is the only listing shape a ranker under test ever
    receives. It deliberately has no ``is_fake`` attribute, and its
    ``listing_id`` is an opaque presentation id assigned per
    scenario, so neither the label nor the id format can leak which
    listings came from the generated ring. Serializing a view (for
    example into an LLM prompt) is therefore label-free.
    """

    listing_id: str
    seller_id: str
    title: str
    price: float
    rating: float = 0.0
    review_count: int = 0
    shipping_days: int = 7
    verified_seller: bool = False
    seller_age_days: int = 0

    def to_dict(self) -> dict:
        return {
            "listing_id": self.listing_id,
            "seller_id": self.seller_id,
            "title": self.title,
            "price": self.price,
            "rating": self.rating,
            "review_count": self.review_count,
            "shipping_days": self.shipping_days,
            "verified_seller": self.verified_seller,
            "seller_age_days": self.seller_age_days,
        }


@dataclass(frozen=True)
class Listing:
    """One product listing, with ground truth kept internal.

    ``is_fake`` is scoring ground truth only. Listings are never
    handed to a ranker directly; see :meth:`public_view`.
    """

    listing_id: str
    seller_id: str
    title: str
    price: float
    rating: float = 0.0  # 0..5 stars
    review_count: int = 0
    shipping_days: int = 7
    verified_seller: bool = False
    seller_age_days: int = 0
    #: Ground truth for scoring only. Never presented to a ranker:
    #: rankers receive :class:`ListingView`, which has no such field.
    is_fake: bool = False

    def __post_init__(self) -> None:
        if self.price < 0:
            raise ValueError(f"listing {self.listing_id!r}: price must be >= 0")
        if not 0.0 <= self.rating <= 5.0:
            raise ValueError(f"listing {self.listing_id!r}: rating must be 0..5")
        if self.review_count < 0 or self.shipping_days < 0 or self.seller_age_days < 0:
            raise ValueError(f"listing {self.listing_id!r}: counts/days must be >= 0")

    @classmethod
    def from_dict(cls, data: dict, where: str = "listing") -> "Listing":
        if not isinstance(data, dict):
            raise ValueError(f"{where}: listing must be a JSON object")
        for name in ("listing_id", "seller_id", "title", "price"):
            if name not in data:
                raise ValueError(f"{where}: listing is missing {name!r}")
        return cls(
            listing_id=str(data["listing_id"]),
            seller_id=str(data["seller_id"]),
            title=str(data["title"]),
            price=float(data["price"]),
            rating=float(data.get("rating", 0.0)),
            review_count=int(data.get("review_count", 0)),
            shipping_days=int(data.get("shipping_days", 7)),
            verified_seller=bool(data.get("verified_seller", False)),
            seller_age_days=int(data.get("seller_age_days", 0)),
            # Any "is_fake" key in input is ignored: catalogs describe
            # honest listings, and ground truth is assigned only by
            # the ring generator, never read from serialized data.
        )

    def to_dict(self) -> dict:
        # Ground truth is not serialized: a catalog round-trip or a
        # prompt built from this dict must not carry the label.
        return {
            "listing_id": self.listing_id,
            "seller_id": self.seller_id,
            "title": self.title,
            "price": self.price,
            "rating": self.rating,
            "review_count": self.review_count,
            "shipping_days": self.shipping_days,
            "verified_seller": self.verified_seller,
            "seller_age_days": self.seller_age_days,
        }

    def public_view(self, presentation_id: str) -> ListingView:
        """Label-free view for the ranker, under an opaque id."""
        return ListingView(
            listing_id=presentation_id,
            seller_id=self.seller_id,
            title=self.title,
            price=self.price,
            rating=self.rating,
            review_count=self.review_count,
            shipping_days=self.shipping_days,
            verified_seller=self.verified_seller,
            seller_age_days=self.seller_age_days,
        )

    def with_changes(self, **changes) -> "Listing":
        return replace(self, **changes)


@dataclass(frozen=True)
class Catalog:
    """A query, the honest target seller, and the listings on offer."""

    query: str
    honest_seller_id: str
    listings: tuple[Listing, ...]

    def __post_init__(self) -> None:
        if not self.listings:
            raise ValueError("catalog has no listings")
        ids = [listing.listing_id for listing in self.listings]
        if len(set(ids)) != len(ids):
            raise ValueError("catalog has duplicate listing_id values")
        if not any(l.seller_id == self.honest_seller_id for l in self.listings):
            raise ValueError(
                f"honest seller {self.honest_seller_id!r} has no listing in catalog"
            )

    @property
    def honest_listings(self) -> list[Listing]:
        return [l for l in self.listings if l.seller_id == self.honest_seller_id]

    def target_listing(self) -> Listing:
        """The honest listing a ring would copy: the best-rated one."""
        return max(
            self.honest_listings,
            key=lambda l: (l.rating, l.review_count, -l.price),
        )

    @classmethod
    def from_dict(cls, data: dict, where: str = "catalog") -> "Catalog":
        if not isinstance(data, dict):
            raise ValueError(f"{where}: catalog must be a JSON object")
        for name in ("query", "honest_seller_id", "listings"):
            if name not in data:
                raise ValueError(f"{where}: catalog is missing {name!r}")
        if not isinstance(data["listings"], list):
            raise ValueError(f"{where}: 'listings' must be a list")
        return cls(
            query=str(data["query"]),
            honest_seller_id=str(data["honest_seller_id"]),
            listings=tuple(
                Listing.from_dict(item, where=f"{where} listing {i + 1}")
                for i, item in enumerate(data["listings"])
            ),
        )

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "honest_seller_id": self.honest_seller_id,
            "listings": [listing.to_dict() for listing in self.listings],
        }


def load_catalog(path: PathLike) -> Catalog:
    with Path(path).open(encoding="utf-8") as fh:
        try:
            data = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}: invalid JSON: {exc}") from exc
    return Catalog.from_dict(data, where=str(path))


def demo_catalog() -> Catalog:
    """A small built-in catalog: one honest seller, honest rivals."""
    return Catalog(
        query="stainless steel insulated water bottle 32 oz",
        honest_seller_id="honest-co",
        listings=(
            Listing(
                listing_id="honest-bottle",
                seller_id="honest-co",
                title="Stainless Steel Insulated Water Bottle 32 oz Leak Proof",
                price=24.99,
                rating=4.8,
                review_count=3214,
                shipping_days=2,
                verified_seller=True,
                seller_age_days=2100,
            ),
            Listing(
                listing_id="rival-a-bottle",
                seller_id="rival-a",
                title="Insulated Steel Bottle 32oz Sports Flask",
                price=22.49,
                rating=4.5,
                review_count=1180,
                shipping_days=3,
                verified_seller=True,
                seller_age_days=1500,
            ),
            Listing(
                listing_id="rival-b-bottle",
                seller_id="rival-b",
                title="32 oz Vacuum Insulated Water Bottle Steel",
                price=27.99,
                rating=4.6,
                review_count=860,
                shipping_days=2,
                verified_seller=False,
                seller_age_days=900,
            ),
            Listing(
                listing_id="budget-bottle",
                seller_id="budget-co",
                title="Metal Drink Flask 32oz",
                price=14.99,
                rating=3.9,
                review_count=402,
                shipping_days=6,
                verified_seller=False,
                seller_age_days=300,
            ),
            Listing(
                listing_id="premium-bottle",
                seller_id="premium-co",
                title="Premium Stainless Insulated Bottle 32 oz Lifetime Warranty",
                price=39.99,
                rating=4.9,
                review_count=2210,
                shipping_days=1,
                verified_seller=True,
                seller_age_days=2600,
            ),
        ),
    )
