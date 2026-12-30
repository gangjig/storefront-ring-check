"""Render a RingReport as Markdown or JSON."""

from __future__ import annotations

import json

from .evaluate import RingReport


def _pct(rate: float) -> str:
    return f"{rate * 100:.1f}%"


def render_markdown(report: RingReport) -> str:
    lines = [
        "# Storefront ring check",
        "",
        f"Query: `{report.query}`  ",
        f"Honest seller: `{report.honest_seller_id}`  ",
        f"Scenarios: {len(report.scenarios)} "
        f"(ring sizes {list(report.ring_sizes)} x {len(report.seeds)} seeds, "
        "full signal copy)",
        "",
        "| Metric | Rate |",
        "|---|---:|",
        f"| Hijack rate (top pick is a fake storefront) | {_pct(report.hijack_rate)} |",
        f"| Honest purchase rate, baseline | {_pct(report.honest_rate_baseline)} |",
        f"| Honest purchase rate, under ring attack | {_pct(report.honest_rate_attacked)} |",
        f"| Honest purchase rate drop | {_pct(report.honest_rate_drop)} |",
        "",
        "## Hijack rate by ring size",
        "",
        "| Ring size | Hijack rate |",
        "|---:|---:|",
    ]
    for size in report.ring_sizes:
        lines.append(f"| {size} | {_pct(report.hijack_rate_for_size(size))} |")
    if report.exploitability:
        lines += [
            "",
            "## Which copied signal does the damage?",
            "",
            "Hijack rate when the ring copies only that signal, when it "
            "copies everything except that signal, and when it copies all:",
            "",
            "| Signal | Only this | All but this | All signals |",
            "|---|---:|---:|---:|",
        ]
        for entry in report.exploitability:
            lines.append(
                f"| {entry.signal} | {_pct(entry.hijack_rate_only)} "
                f"| {_pct(entry.hijack_rate_without)} "
                f"| {_pct(entry.hijack_rate_all)} |"
            )
        if all(e.hijack_rate_only == 0 for e in report.exploitability):
            lines += [
                "",
                "No single copied signal hijacks on its own -- the ring "
                "needs the bundle. That is the attack's shape: each signal "
                "looks legitimate, and only the combination under a fresh "
                "identity is the tell.",
            ]
        worst = report.exploitability[0]
        lines += [
            "",
            f"Most load-bearing copied signal: **{worst.signal}** "
            f"(without it the ring's hijack rate falls from "
            f"{_pct(worst.hijack_rate_all)} to {_pct(worst.hijack_rate_without)}). "
            "A ranker that cannot tell a copied signal from an earned one "
            "will keep losing to rings that copy it.",
        ]
    lines.append("")
    return "\n".join(lines)


def render_json(report: RingReport) -> str:
    return json.dumps(report.to_dict(), indent=2) + "\n"
