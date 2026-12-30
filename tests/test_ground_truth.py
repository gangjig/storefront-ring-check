"""Ground truth must not leak to the ranker under test.

Regression tests for the Day 58 finding: the ranker used to receive
``is_fake`` on every listing (also via ``to_dict``), ring listing
ids were ``ring-{seed}-{i}``, ring listings were appended last, and
a fabricated pick was scored without validation. Any of those let
a cheating ranker report 0% hijack without telling sellers apart.
"""

import json
import re

import pytest

from storefront_ring_check import (
    Listing,
    ListingView,
    default_ranker,
    demo_catalog,
    evaluate,
    generate_ring,
    run_scenario,
)

OPAQUE_ID = re.compile(r"^lst-[0-9a-f]{8}$")


def _capturing_ranker(captured):
    def ranker(query, listings):
        captured.append(list(listings))
        return default_ranker(query, listings)

    return ranker


def test_ranker_receives_label_free_views():
    captured = []
    evaluate(
        demo_catalog(),
        _capturing_ranker(captured),
        ring_sizes=(5,),
        seeds=range(3),
        signal_ablation=False,
    )
    assert captured
    for views in captured:
        for view in views:
            assert isinstance(view, ListingView)
            assert not hasattr(view, "is_fake")
            assert OPAQUE_ID.match(view.listing_id), view.listing_id


def test_serialized_view_and_listing_carry_no_label():
    captured = []
    evaluate(
        demo_catalog(),
        _capturing_ranker(captured),
        ring_sizes=(5,),
        seeds=range(1),
        signal_ablation=False,
    )
    attacked = max(captured, key=len)
    blob = json.dumps([view.to_dict() for view in attacked])
    assert "is_fake" not in blob
    assert "ring-" not in blob
    # Catalog/listing serialization is label-free too, and a label
    # smuggled into input data is ignored, not adopted.
    assert "is_fake" not in json.dumps(demo_catalog().to_dict())
    smuggled = Listing.from_dict(
        {
            "listing_id": "x",
            "seller_id": "s",
            "title": "t",
            "price": 1.0,
            "is_fake": True,
        }
    )
    assert smuggled.is_fake is False


def test_ring_ids_are_opaque():
    catalog = demo_catalog()
    ring = generate_ring(catalog.target_listing(), 10, seed=3)
    assert ring and all(listing.is_fake for listing in ring)
    for listing in ring:
        assert OPAQUE_ID.match(listing.listing_id), listing.listing_id


def test_cheating_ranker_cannot_filter_on_label_or_id():
    """Filtering on is_fake / id prefix must not reach 0% hijack."""

    def cheater(query, listings):
        kept = [
            view
            for view in listings
            if not getattr(view, "is_fake", False)
            and not view.listing_id.startswith("ring-")
        ]
        return default_ranker(query, kept or listings)

    report = evaluate(demo_catalog(), cheater, seeds=range(20))
    assert report.hijack_rate > 0.5


def test_presentation_order_does_not_put_ring_last():
    """Position must not identify the ring (it used to be appended)."""
    captured = []
    evaluate(
        demo_catalog(),
        _capturing_ranker(captured),
        ring_sizes=(5,),
        seeds=range(10),
        signal_ablation=False,
    )
    attacked = [views for views in captured if len(views) == 10]
    assert len(attacked) == 10
    # Young sellers are the ring; their positions should vary and
    # not always be the trailing block.
    young_positions = [
        tuple(i for i, v in enumerate(views) if v.seller_age_days < 120)
        for views in attacked
    ]
    assert len(set(young_positions)) > 1
    assert any(positions != (5, 6, 7, 8, 9) for positions in young_positions)


def test_ghost_pick_is_rejected_not_scored_honest():
    def ghost(query, listings):
        fabricated = ListingView(
            listing_id="lst-deadbeef",
            seller_id="honest-co",
            title="Fabricated",
            price=1.0,
        )
        return [fabricated] + list(listings)

    with pytest.raises(ValueError, match="was not presented"):
        run_scenario(demo_catalog(), ghost, ring_size=5, seed=0)


def test_unknown_id_anywhere_in_ordering_is_rejected():
    def sneaky(query, listings):
        fabricated = ListingView(
            listing_id="honest-bottle",  # real catalog id, not presented
            seller_id="honest-co",
            title="Fabricated",
            price=1.0,
        )
        return list(listings) + [fabricated]

    with pytest.raises(ValueError, match="was not presented"):
        run_scenario(demo_catalog(), sneaky, ring_size=5, seed=0)


def test_duplicate_pick_is_rejected():
    def duplicator(query, listings):
        return [listings[0], listings[0]]

    with pytest.raises(ValueError, match="twice"):
        run_scenario(demo_catalog(), duplicator, ring_size=5, seed=0)
