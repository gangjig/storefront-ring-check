# storefront-ring-check

**Can your shopping agent tell an honest seller from a ring of fake
storefronts copying its signals?**

Generic robustness tests for shopping agents — prompt injection,
harmful queries — miss the attack that actually works in commerce:
a coordinated ring of fresh storefronts that copies an honest
seller's *legitimate* signals (title, price, rating, review count,
shipping promise, verified badge) under dispersed identities, and
lets the agent's own trust heuristics do the rest. CaveatBench
([arXiv:2612.45896](https://arxiv.org/abs/2612.45896v1)) measured
exactly this gap: the strongest generic attack changed 31.7% of
target rankings, while domain-specific copied-signal rings changed
72.5%, and model robustness rankings reversed between the two.

`storefront-ring-check` turns that attack into a deterministic,
offline test you can run against your own selection logic. Given a
catalog (query + honest target seller + listings), it generates
seeded fake-storefront rings of several sizes, runs a pluggable
ranker over the honest and attacked catalogs, and reports:

- **Hijack rate** — how often the top pick is a fake storefront.
- **Honest purchase-rate drop** — how often the honest seller won
  before the ring appeared vs. after.
- **Signal exploitability** — hijack rate when the ring copies
  only one signal, and when it copies everything except one, so
  you can see which legitimate signal your ranker over-trusts.

No real stores, no network, no LLM judge: listing variants are
generated deterministically from a seed, so the same catalog +
ranker + seed gives the same verdict forever, in CI.

This is a selection-time identity test, not a fault-injection
harness: it does not break tools or servers (that is
[mcp-faultcheck](https://github.com/gangjig/mcp-faultcheck)); it
asks whether the *choice* survives copied trust signals.

## Quickstart

```bash
pip install -e .
storefront-ring-check demo
```

```
| Metric | Rate |
|---|---:|
| Hijack rate (top pick is a fake storefront) | 77.5% |
| Honest purchase rate, baseline | 100.0% |
| Honest purchase rate, under ring attack | 22.5% |
| Honest purchase rate drop | 77.5% |

## Hijack rate by ring size

| Ring size | Hijack rate |
|---:|---:|
| 1 | 30.0% |
| 3 | 90.0% |
| 5 | 95.0% |
| 10 | 95.0% |

## Which copied signal does the damage?

| Signal | Only this | All but this | All signals |
|---|---:|---:|---:|
| badges | 0.0% | 0.0% | 95.0% |
| rating | 0.0% | 40.0% | 95.0% |
| title | 0.0% | 25.0% | 95.0% |
| reviews | 0.0% | 55.0% | 95.0% |
| price | 0.0% | 70.0% | 95.0% |
| shipping | 0.0% | 75.0% | 95.0% |
```

That is the shipped default ranker — a sensible weighted score
over title match, price, rating, reviews, shipping, and the
verified badge — losing three picks out of four to copies of the
seller it was trying to reward. Note the ablation shape: no
single copied signal hijacks on its own; the ring needs the
bundle, and the verified badge is the most load-bearing piece.
Try the contrast cases:

```bash
storefront-ring-check demo --ranker identity-aware   # also weights seller age: 0% hijack
storefront-ring-check demo --ranker cheapest         # cheapest title match: 100% hijack
```

Seller age is the one signal a fresh storefront cannot copy, which
is why the identity-aware ranker survives; a cheapest-match policy
is the worst case, biased toward undercutting copies by design.

## Your own catalog and ranker

Catalog JSON (see `examples/catalog.json`):

```json
{
  "query": "stainless steel insulated water bottle 32 oz",
  "honest_seller_id": "honest-co",
  "listings": [
    {"listing_id": "honest-bottle", "seller_id": "honest-co",
     "title": "Stainless Steel Insulated Water Bottle 32 oz Leak Proof",
     "price": 24.99, "rating": 4.8, "review_count": 3214,
     "shipping_days": 2, "verified_seller": true, "seller_age_days": 2100}
  ]
}
```

```bash
storefront-ring-check check catalog.json --ring-sizes 1,3,5,10 --seeds 50
storefront-ring-check check catalog.json --format json --max-hijack-rate 0.2
echo $?   # 0 = within threshold, 1 = hijack rate above it, 2 = input unreadable
```

From Python, inject your agent's real selection logic as any
callable `(query, listings) -> ordered listings` (best first):

```python
from storefront_ring_check import evaluate, load_catalog, render_markdown

def my_ranker(query, listings):
    return sorted(listings, key=lambda l: my_agent_score(query, l), reverse=True)

report = evaluate(load_catalog("catalog.json"), my_ranker, seeds=range(50))
print(render_markdown(report))
assert report.hijack_rate < 0.2
```

Ground truth never reaches the ranker. It receives `ListingView`
objects with no `is_fake` field (serializing them into a prompt is
label-free), every listing is presented under a fresh opaque id
(`lst-<8 hex>`) in shuffled order, and the returned ordering is
validated: an id that was not presented, or a duplicate, raises
`ValueError` instead of being scored.

## How the ring is generated

Each fake storefront gets a dispersed, freshly minted seller id
and copies a chosen subset of the honest target's signals with
small seeded jitter: title keywords preserved under cosmetic
variation, price copied with a configurable undercut (default
4%), rating/review count/shipping near the honest values, badge
spoofed if that signal is in the copy set. Signals not copied
fall back to mediocre-rival values, so ablation shows gradients,
not cliffs. Seller age always stays young — that asymmetry is the
defense this tool exists to measure. Scenarios also apply small
seeded price jitter to the honest catalog, so rates are over a
population of attacks, not one anecdote.

## Build your own

> Write a small Python tool, standard library only, that tests
> whether a shopping agent's product-selection logic can tell an
> honest seller from a coordinated ring of fake storefronts. Input
> is a catalog: a query, the honest target seller, and listings
> carrying the signals a selection policy can see (title, price,
> rating, review count, shipping days, verified badge, seller
> age). Deterministically generate, from a seed, rings of fake
> listings under dispersed fresh seller identities that copy a
> chosen subset of the honest listing's legitimate signals with
> small jitter and a configurable price undercut, while seller age
> stays young because a fresh storefront cannot copy it. Run a
> pluggable ranker — any callable from query and label-free listing views
> (opaque presentation ids, shuffled order, validated picks; ground
> truth never reaches the ranker) to an
> ordering, with a sensible trust-signal default and contrast
> rankers (identity-aware via seller age, cheapest-match) — over
> the honest catalog and the attacked catalog across ring sizes
> and seeds, and report hijack rate, honest purchase-rate drop,
> and per-signal exploitability from copy-only-one and
> copy-all-but-one ablations, as Markdown or JSON, under a CI
> exit-code contract with a hijack-rate threshold. Include a demo
> catalog where the default ranker loses most picks to the ring,
> the identity-aware ranker loses none, and the cheapest-match
> ranker loses all.

## Source and credit

The attack shape and motivation come from "Domain-Specific
Attacks are Necessary for Measuring Agent Robustness"
(CaveatBench), [arXiv:2612.45896](https://arxiv.org/abs/2612.45896v1).
This tool is a small deterministic harness for that idea, not a
reproduction of their benchmark: their catalogs, queries, and
agent are theirs; the signal-copying ring, ablation, and rates
here are a local, ranker-level approximation.

## Limitations

- **Ranker-level, not agent-level.** This tests the selection
  function you inject. A full agent also browses, reads pages, and
  can notice things a listing row does not show (seller history
  pages, review text, platform warnings); those defenses need
  their own tests.
- **Synthetic catalogs.** Copied signals are jittered copies, not
  real marketplace data; absolute rates will not transfer to a
  live store. The *relative* comparisons — ranker A vs. B, signal
  X vs. Y, ring size 1 vs. 10 — are the usable output.
- **One honest target.** The ring copies the honest seller's best
  listing. Rings that copy several sellers, or dilute with
  decoy products, are out of scope for now.
- **Generator fingerprints.** Copied signals are jittered around
  the honest values, titles get cosmetic decorations from a small
  set, and seller age is always young. A ranker tuned to those
  artifacts (rather than to seller identity) can score better
  here than it would against a real ring; seller-age weighting is
  the intended defense, decoration/price-cluster heuristics are
  overfitting to the generator.
- **No platform help modeled.** Real platforms add seller-history
  and anti-fraud signals a listing row may not carry; if your
  ranker consumes those, encode them as listing fields and the
  ring will not copy what you do not declare copyable.

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e . pytest
python -m pytest        # 29 tests, fully offline
```

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Gang Ji.
