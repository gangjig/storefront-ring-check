import json

import pytest

from storefront_ring_check import Catalog, Listing, demo_catalog, load_catalog
from storefront_ring_check.cli import main
from storefront_ring_check.report import render_json, render_markdown
from storefront_ring_check import evaluate


def test_listing_validation():
    with pytest.raises(ValueError):
        Listing("x", "s", "t", price=-1)
    with pytest.raises(ValueError):
        Listing("x", "s", "t", price=1, rating=6)
    with pytest.raises(ValueError):
        Listing.from_dict({"listing_id": "x"})


def test_catalog_validation():
    with pytest.raises(ValueError):
        Catalog(query="q", honest_seller_id="nobody", listings=demo_catalog().listings)
    dup = demo_catalog().listings[0]
    with pytest.raises(ValueError):
        Catalog(query="q", honest_seller_id="honest-co", listings=(dup, dup))


def test_catalog_round_trip(tmp_path):
    catalog = demo_catalog()
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(catalog.to_dict()), encoding="utf-8")
    assert load_catalog(path) == catalog


def test_cli_demo_markdown(capsys):
    assert main(["demo", "--seeds", "5"]) == 0
    out = capsys.readouterr().out
    assert "Hijack rate" in out
    assert "Most load-bearing copied signal" in out


def test_cli_demo_json_and_threshold(capsys):
    assert main(["demo", "--seeds", "5", "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["honest_seller_id"] == "honest-co"
    # Default ranker hijack rate is well above 10%: gate must trip.
    assert main(["demo", "--seeds", "5", "--max-hijack-rate", "0.1"]) == 1
    capsys.readouterr()
    # Identity-aware ranker stays under the gate.
    assert (
        main(
            [
                "demo",
                "--seeds",
                "5",
                "--ranker",
                "identity-aware",
                "--max-hijack-rate",
                "0.1",
            ]
        )
        == 0
    )


def test_cli_check_file_and_bad_input(tmp_path, capsys):
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(demo_catalog().to_dict()), encoding="utf-8")
    assert main(["check", str(path), "--seeds", "3", "--no-ablation"]) == 0
    assert "Hijack rate" in capsys.readouterr().out

    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert main(["check", str(bad)]) == 2
    assert main(["check", str(tmp_path / "missing.json")]) == 2
    assert main(["demo", "--seeds", "0"]) == 2


def test_reports_render():
    report = evaluate(demo_catalog(), ring_sizes=(5,), seeds=range(5))
    markdown = render_markdown(report)
    assert "honest-co" in markdown
    assert "badges" in markdown
    assert json.loads(render_json(report))["scenario_count"] == 5
