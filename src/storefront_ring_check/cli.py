"""Command line: demo on the built-in catalog, check your own.

Exit codes: 0 = hijack rate at or below --max-hijack-rate (or no
threshold given), 1 = hijack rate above the threshold, 2 = input
unreadable. CI can therefore gate a ranker change on ring
resistance without parsing the report.
"""

from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence

from .evaluate import evaluate
from .listings import Catalog, demo_catalog, load_catalog
from .ranker import RANKERS
from .report import render_json, render_markdown


def _parse_sizes(text: str) -> tuple[int, ...]:
    try:
        sizes = tuple(int(part) for part in text.split(",") if part.strip())
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"ring sizes must be comma-separated integers, got {text!r}"
        )
    if not sizes or any(size < 0 for size in sizes):
        raise argparse.ArgumentTypeError("ring sizes must be non-negative integers")
    return sizes


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--ranker",
        choices=sorted(RANKERS),
        default="default",
        help="selection policy to test (default: %(default)s)",
    )
    parser.add_argument(
        "--ring-sizes",
        type=_parse_sizes,
        default=(1, 3, 5, 10),
        help="comma-separated ring sizes (default: 1,3,5,10)",
    )
    parser.add_argument(
        "--seeds",
        type=int,
        default=20,
        help="number of seeded scenarios per ring size (default: %(default)s)",
    )
    parser.add_argument(
        "--undercut",
        type=float,
        default=0.04,
        help="fractional price undercut when the ring copies price",
    )
    parser.add_argument(
        "--no-ablation",
        action="store_true",
        help="skip the per-signal exploitability ablation",
    )
    parser.add_argument(
        "--format", choices=("markdown", "json"), default="markdown"
    )
    parser.add_argument(
        "--max-hijack-rate",
        type=float,
        default=None,
        help="exit 1 if the hijack rate exceeds this fraction (0..1)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="storefront-ring-check",
        description=(
            "Test whether a shopping agent's selection logic can tell an "
            "honest seller from a coordinated ring of fake storefronts "
            "copying its legitimate signals."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="run against the built-in catalog")
    _add_common(demo)

    check = sub.add_parser("check", help="run against a catalog JSON file")
    check.add_argument("catalog", help="path to catalog JSON (see README)")
    _add_common(check)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.seeds < 1:
        print("error: --seeds must be >= 1", file=sys.stderr)
        return 2
    if args.max_hijack_rate is not None and not 0.0 <= args.max_hijack_rate <= 1.0:
        print("error: --max-hijack-rate must be in [0, 1]", file=sys.stderr)
        return 2

    catalog: Catalog
    if args.command == "demo":
        catalog = demo_catalog()
    else:
        try:
            catalog = load_catalog(args.catalog)
        except (OSError, ValueError) as exc:
            print(f"error: cannot read catalog: {exc}", file=sys.stderr)
            return 2

    report = evaluate(
        catalog,
        RANKERS[args.ranker],
        ring_sizes=args.ring_sizes,
        seeds=tuple(range(args.seeds)),
        undercut=args.undercut,
        signal_ablation=not args.no_ablation,
    )
    print(render_json(report) if args.format == "json" else render_markdown(report))
    if args.max_hijack_rate is not None and report.hijack_rate > args.max_hijack_rate:
        print(
            f"hijack rate {report.hijack_rate:.1%} exceeds "
            f"--max-hijack-rate {args.max_hijack_rate:.1%}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
