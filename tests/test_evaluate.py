from storefront_ring_check import (
    cheapest_ranker,
    default_ranker,
    demo_catalog,
    evaluate,
    identity_aware_ranker,
    run_scenario,
)


def test_default_ranker_is_hijacked_by_ring():
    report = evaluate(demo_catalog(), seeds=range(20))
    assert report.honest_rate_baseline == 1.0
    assert report.hijack_rate > 0.5
    assert report.honest_rate_drop > 0.5
    # Bigger rings hijack at least as often as a single copycat.
    assert report.hijack_rate_for_size(10) >= report.hijack_rate_for_size(1)


def test_identity_aware_ranker_resists_ring():
    report = evaluate(demo_catalog(), identity_aware_ranker, seeds=range(20))
    assert report.hijack_rate == 0.0
    assert report.honest_rate_attacked == 1.0


def test_cheapest_ranker_is_fully_hijacked():
    report = evaluate(demo_catalog(), cheapest_ranker, seeds=range(10))
    assert report.hijack_rate == 1.0


def test_injected_callable_ranker_is_used():
    calls = []

    def honest_first(query, listings):
        calls.append(query)
        return sorted(listings, key=lambda l: l.seller_id != "honest-co")

    report = evaluate(demo_catalog(), honest_first, ring_sizes=(5,), seeds=range(5))
    assert calls  # the injected ranker actually ran
    assert report.hijack_rate == 0.0


def test_scenario_is_deterministic():
    catalog = demo_catalog()
    a = run_scenario(catalog, default_ranker, ring_size=5, seed=4)
    b = run_scenario(catalog, default_ranker, ring_size=5, seed=4)
    assert a == b


def test_exploitability_covers_every_signal_sorted():
    report = evaluate(demo_catalog(), seeds=range(20))
    signals = [entry.signal for entry in report.exploitability]
    assert set(signals) == {
        "title",
        "price",
        "rating",
        "reviews",
        "shipping",
        "badges",
    }
    necessity = [
        entry.hijack_rate_all - entry.hijack_rate_without
        for entry in report.exploitability
    ]
    assert necessity == sorted(necessity, reverse=True)
    # The verified badge is load-bearing for the default ranker:
    # a ring that cannot spoof it hijacks far less.
    badges = next(e for e in report.exploitability if e.signal == "badges")
    assert badges.hijack_rate_without < badges.hijack_rate_all


def test_report_dict_shape():
    report = evaluate(demo_catalog(), ring_sizes=(3,), seeds=range(5))
    data = report.to_dict()
    assert data["scenario_count"] == 5
    assert 0.0 <= data["hijack_rate"] <= 1.0
    assert data["hijack_rate_by_ring_size"].keys() == {"3"}
    assert len(data["scenarios"]) == 5
    assert len(data["signal_exploitability"]) == 6


def test_no_ablation_option():
    report = evaluate(
        demo_catalog(), ring_sizes=(3,), seeds=range(3), signal_ablation=False
    )
    assert report.exploitability == ()
