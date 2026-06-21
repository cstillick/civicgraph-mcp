"""M6: resolution quality is measured and guarded against regression."""

from __future__ import annotations

import pytest

from civicgraph.core import db
from civicgraph.core.slices import get_slice
from civicgraph.eval import evaluate, load_labels
from civicgraph.graph.build import build_graph
from civicgraph.ingest import ingest_slice
from civicgraph.resolve.merge import resolve


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    path = tmp_path_factory.mktemp("eval") / "g.duckdb"
    c = db.connect_path(path)
    ingest_slice(c, get_slice("oklahoma-2024"), as_of="2026-06-20")
    build_graph(c)
    resolve(c)
    yield c
    c.close()


def test_every_label_resolves_to_a_record(con) -> None:
    # No label should reference a record that doesn't exist in the graph.
    metrics = evaluate(con)
    assert all("error" not in r for r in metrics["rows"])


def test_resolution_quality_meets_bar(con) -> None:
    m = evaluate(con)
    assert m["precision"] == 1.0
    assert m["recall"] == 1.0
    assert m["f1"] == 1.0
    # Every true match clears the auto-merge threshold; no false positive comes close.
    assert m["min_true_positive_score"] >= 0.85
    assert m["max_false_positive_score"] < 0.65
    assert m["margin"] is not None and m["margin"] > 0.2


def test_labels_have_positives_and_negatives() -> None:
    labels = load_labels()
    assert sum(1 for x in labels if x["same"]) >= 5
    assert sum(1 for x in labels if not x["same"]) >= 3
