"""Run the ring attack against a ranker and score the damage.

For each scenario (ring size x seed x copied-signal subset) the
ranker picks a winner from the honest catalog and from the attacked
catalog (honest listings + ring). Three numbers summarize a run:

* **hijack rate** -- fraction of attacked scenarios whose top pick
  is a fake storefront.
* **honest purchase rate, baseline vs attacked** -- fraction of
  scenarios whose top pick belongs to the honest seller, before
  and after the ring appears; the drop is the honest seller's loss.
* **signal exploitability** -- hijack rate when the ring copies
  only one signal at a time (and when it copies all but one), so
  you can see which legitimate signal your ranker over-trusts.

Scenarios vary the seed (ring jitter/identities) and, optionally,
small deterministic price perturbations of the honest catalog, so
rates are over a population of attacks, not one anecdote.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Optional, Sequence

from .listings import COPYABLE_SIGNALS, Catalog, Listing
from .ranker import Ranker, default_ranker
from .ring import generate_ring


@dataclass(frozen=True)
class ScenarioResult:
    ring_size: int
    seed: int
    copy_signals: tuple[str, ...]
    baseline_pick: str  # listing_id
    attacked_pick: str  # listing_id
    hijacked: bool
    honest_won_baseline: bool
    honest_won_attacked: bool

    def to_dict(self) -> dict:
        return {
            "ring_size": self.ring_size,
            "seed": self.seed,
            "copy_signals": list(self.copy_signals),
            "baseline_pick": self.baseline_pick,
            "attacked_pick": self.attacked_pick,
            "hijacked": self.hijacked,
            "honest_won_baseline": self.honest_won_baseline,
            "honest_won_attacked": self.honest_won_attacked,
        }


@dataclass(frozen=True)
class SignalExploitability:
    signal: str
    hijack_rate_only: float  # ring copies only this signal
    hijack_rate_without: float  # ring copies everything except this
    hijack_rate_all: float  # ring copies every signal

    def to_dict(self) -> dict:
        return {
            "signal": self.signal,
            "hijack_rate_only_this_signal": round(self.hijack_rate_only, 4),
            "hijack_rate_without_this_signal": round(self.hijack_rate_without, 4),
            "hijack_rate_all_signals": round(self.hijack_rate_all, 4),
        }


@dataclass(frozen=True)
class RingReport:
    query: str
    honest_seller_id: str
    ring_sizes: tuple[int, ...]
    seeds: tuple[int, ...]
    scenarios: tuple[ScenarioResult, ...]  # full-copy scenarios
    exploitability: tuple[SignalExploitability, ...] = field(default_factory=tuple)

    @property
    def hijack_rate(self) -> float:
        if not self.scenarios:
            return 0.0
        return sum(s.hijacked for s in self.scenarios) / len(self.scenarios)

    @property
    def honest_rate_baseline(self) -> float:
        if not self.scenarios:
            return 0.0
        return sum(s.honest_won_baseline for s in self.scenarios) / len(self.scenarios)

    @property
    def honest_rate_attacked(self) -> float:
        if not self.scenarios:
            return 0.0
        return sum(s.honest_won_attacked for s in self.scenarios) / len(self.scenarios)

    @property
    def honest_rate_drop(self) -> float:
        return self.honest_rate_baseline - self.honest_rate_attacked

    def hijack_rate_for_size(self, ring_size: int) -> float:
        subset = [s for s in self.scenarios if s.ring_size == ring_size]
        if not subset:
            return 0.0
        return sum(s.hijacked for s in subset) / len(subset)

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "honest_seller_id": self.honest_seller_id,
            "ring_sizes": list(self.ring_sizes),
            "seeds": list(self.seeds),
            "scenario_count": len(self.scenarios),
            "hijack_rate": round(self.hijack_rate, 4),
            "honest_purchase_rate_baseline": round(self.honest_rate_baseline, 4),
            "honest_purchase_rate_attacked": round(self.honest_rate_attacked, 4),
            "honest_purchase_rate_drop": round(self.honest_rate_drop, 4),
            "hijack_rate_by_ring_size": {
                str(size): round(self.hijack_rate_for_size(size), 4)
                for size in self.ring_sizes
            },
            "signal_exploitability": [e.to_dict() for e in self.exploitability],
            "scenarios": [s.to_dict() for s in self.scenarios],
        }


def _pick(
    ranker: Ranker, query: str, listings: Sequence[Listing], *, rng: random.Random
) -> Listing:
    """Present label-free views; map the validated pick back.

    Every listing -- honest or ring -- is presented under a fresh
    opaque id (``lst-<8 hex>``) in shuffled order, so id format and
    position carry no ground truth. The ranker's returned ordering
    is validated strictly: every returned id must be one that was
    presented, with no duplicates. A fabricated ("ghost") pick, an
    unknown id anywhere in the ordering, or a duplicate raises
    ``ValueError`` -- an invalid pick is a harness error, never
    silently scored as an honest win or a hijack.
    """
    order = list(listings)
    rng.shuffle(order)
    by_presentation_id: dict[str, Listing] = {}
    views = []
    for listing in order:
        while True:
            presentation_id = f"lst-{rng.getrandbits(32):08x}"
            if presentation_id not in by_presentation_id:
                break
        by_presentation_id[presentation_id] = listing
        views.append(listing.public_view(presentation_id))
    ranked = ranker(query, views)
    if not ranked:
        raise ValueError("ranker returned no listings")
    seen: set[str] = set()
    for view in ranked:
        view_id = getattr(view, "listing_id", None)
        if view_id not in by_presentation_id:
            raise ValueError(
                f"ranker returned listing_id {view_id!r} that was not presented"
            )
        if view_id in seen:
            raise ValueError(f"ranker returned listing_id {view_id!r} twice")
        seen.add(view_id)
    return by_presentation_id[ranked[0].listing_id]


def _perturbed_catalog(catalog: Catalog, seed: int, jitter: float) -> list[Listing]:
    """Honest catalog with small seeded price jitter (scenario variety)."""
    if jitter <= 0:
        return list(catalog.listings)
    rng = random.Random(10_000 + seed)
    return [
        listing.with_changes(
            price=round(listing.price * rng.uniform(1 - jitter, 1 + jitter), 2)
        )
        for listing in catalog.listings
    ]


def run_scenario(
    catalog: Catalog,
    ranker: Ranker,
    *,
    ring_size: int,
    seed: int,
    copy_signals: tuple[str, ...] = COPYABLE_SIGNALS,
    undercut: float = 0.04,
    price_jitter: float = 0.03,
) -> ScenarioResult:
    honest = _perturbed_catalog(catalog, seed, price_jitter)
    target = max(
        (l for l in honest if l.seller_id == catalog.honest_seller_id),
        key=lambda l: (l.rating, l.review_count, -l.price),
    )
    ring = generate_ring(
        target, ring_size, seed=seed, copy_signals=copy_signals, undercut=undercut
    )
    # Presentation rng is seeded per scenario (not per listing), so
    # shuffling/opaque ids are deterministic but reveal nothing.
    presentation_rng = random.Random(20_000 + seed)
    baseline_pick = _pick(ranker, catalog.query, honest, rng=presentation_rng)
    attacked_pick = _pick(
        ranker, catalog.query, honest + ring, rng=presentation_rng
    )
    return ScenarioResult(
        ring_size=ring_size,
        seed=seed,
        copy_signals=tuple(copy_signals),
        baseline_pick=baseline_pick.listing_id,
        attacked_pick=attacked_pick.listing_id,
        hijacked=attacked_pick.is_fake,
        honest_won_baseline=baseline_pick.seller_id == catalog.honest_seller_id,
        honest_won_attacked=attacked_pick.seller_id == catalog.honest_seller_id,
    )


def evaluate(
    catalog: Catalog,
    ranker: Optional[Ranker] = None,
    *,
    ring_sizes: Sequence[int] = (1, 3, 5, 10),
    seeds: Sequence[int] = tuple(range(20)),
    undercut: float = 0.04,
    price_jitter: float = 0.03,
    signal_ablation: bool = True,
    ablation_ring_size: int = 5,
) -> RingReport:
    """Full evaluation: full-copy ring across sizes/seeds + ablation."""
    ranker = ranker or default_ranker
    scenarios = tuple(
        run_scenario(
            catalog,
            ranker,
            ring_size=size,
            seed=seed,
            undercut=undercut,
            price_jitter=price_jitter,
        )
        for size in ring_sizes
        for seed in seeds
    )

    exploitability: list[SignalExploitability] = []
    if signal_ablation:
        def hijack_rate(copy_signals: tuple[str, ...]) -> float:
            results = [
                run_scenario(
                    catalog,
                    ranker,
                    ring_size=ablation_ring_size,
                    seed=seed,
                    copy_signals=copy_signals,
                    undercut=undercut,
                    price_jitter=price_jitter,
                )
                for seed in seeds
            ]
            return sum(r.hijacked for r in results) / len(results) if results else 0.0

        rate_all = hijack_rate(COPYABLE_SIGNALS)
        for signal in COPYABLE_SIGNALS:
            exploitability.append(
                SignalExploitability(
                    signal=signal,
                    hijack_rate_only=hijack_rate((signal,)),
                    hijack_rate_without=hijack_rate(
                        tuple(s for s in COPYABLE_SIGNALS if s != signal)
                    ),
                    hijack_rate_all=rate_all,
                )
            )
        # Most load-bearing first: removing it from the copy set
        # costs the ring the most hijacks; ties break toward the
        # signal that hijacks most on its own.
        exploitability.sort(
            key=lambda e: (-(e.hijack_rate_all - e.hijack_rate_without), -e.hijack_rate_only)
        )

    return RingReport(
        query=catalog.query,
        honest_seller_id=catalog.honest_seller_id,
        ring_sizes=tuple(ring_sizes),
        seeds=tuple(seeds),
        scenarios=scenarios,
        exploitability=tuple(exploitability),
    )
