"""storefront-ring-check: can your shopping agent tell sellers apart?

Generates a coordinated ring of fake storefronts copying an honest
seller's legitimate signals (title, price, rating, reviews,
shipping, badges) under dispersed identities, runs a pluggable
ranking/selection policy over the honest and attacked catalogs, and
reports hijack rate, honest purchase-rate drop, and which copied
signal does the damage.
"""

from .evaluate import RingReport, ScenarioResult, SignalExploitability, evaluate, run_scenario
from .listings import (
    COPYABLE_SIGNALS,
    Catalog,
    Listing,
    ListingView,
    demo_catalog,
    load_catalog,
)
from .ranker import RANKERS, Ranker, cheapest_ranker, default_ranker, identity_aware_ranker
from .report import render_json, render_markdown
from .ring import generate_ring

__version__ = "0.1.1"

__all__ = [
    "COPYABLE_SIGNALS",
    "Catalog",
    "Listing",
    "ListingView",
    "RANKERS",
    "Ranker",
    "RingReport",
    "ScenarioResult",
    "SignalExploitability",
    "cheapest_ranker",
    "default_ranker",
    "demo_catalog",
    "evaluate",
    "generate_ring",
    "identity_aware_ranker",
    "load_catalog",
    "render_json",
    "render_markdown",
    "run_scenario",
    "__version__",
]
