import pytest

from storefront_ring_check import COPYABLE_SIGNALS, demo_catalog, generate_ring


def target():
    return demo_catalog().target_listing()


def test_ring_is_deterministic():
    a = generate_ring(target(), 5, seed=7)
    b = generate_ring(target(), 5, seed=7)
    assert a == b
    assert generate_ring(target(), 5, seed=8) != a


def test_ring_identities_are_dispersed_and_fake():
    ring = generate_ring(target(), 10, seed=1)
    assert all(listing.is_fake for listing in ring)
    assert len({listing.seller_id for listing in ring}) >= 8
    assert all(listing.seller_id != target().seller_id for listing in ring)
    assert len({listing.listing_id for listing in ring}) == 10


def test_ring_copies_signals_with_undercut():
    honest = target()
    ring = generate_ring(honest, 20, seed=3)
    # Copied price undercuts; copied rating/reviews stay near honest.
    assert all(listing.price < honest.price for listing in ring)
    assert all(abs(listing.rating - honest.rating) <= 0.11 for listing in ring)
    assert all(listing.verified_seller == honest.verified_seller for listing in ring)
    # Seller age is the one signal a fresh storefront cannot copy.
    assert all(listing.seller_age_days < honest.seller_age_days for listing in ring)


def test_ring_partial_copy_leaves_other_signals_mediocre():
    honest = target()
    ring = generate_ring(honest, 20, seed=3, copy_signals=("title",))
    assert all(not listing.verified_seller for listing in ring)
    assert all(listing.rating <= honest.rating for listing in ring)


def test_ring_size_zero_and_validation():
    assert generate_ring(target(), 0) == []
    with pytest.raises(ValueError):
        generate_ring(target(), -1)
    with pytest.raises(ValueError):
        generate_ring(target(), 1, copy_signals=("logo",))
    with pytest.raises(ValueError):
        generate_ring(target(), 1, undercut=1.0)


def test_all_copyable_signals_accepted():
    ring = generate_ring(target(), 3, copy_signals=COPYABLE_SIGNALS)
    assert len(ring) == 3
