"""M3: build the single-source graph and query it (entity_profile, connections)."""

from __future__ import annotations

import pytest

from civicgraph.core import db
from civicgraph.core.slices import get_slice
from civicgraph.graph.build import build_graph
from civicgraph.graph.query import connections, entity_profile, find_entity_ids
from civicgraph.ingest import ingest_slice


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    path = tmp_path_factory.mktemp("graph") / "g.duckdb"
    c = db.connect_path(path)
    ingest_slice(c, get_slice("oklahoma-2024"), as_of="2026-06-20")
    build_graph(c)
    yield c
    c.close()


def test_build_counts(con) -> None:
    counts = db.counts(con)
    assert counts["edges"] == 22  # one per staging row
    assert counts["nodes"] == 24  # distinct per-source entities (no cross-source merge)
    assert counts["entities"] == 24  # identity entities pre-resolution
    assert counts["node_map"] == 24


def test_single_source_before_resolution(con) -> None:
    # Pre-resolution every canonical entity belongs to exactly one source, and
    # there are no match candidates yet.
    rows = con.execute("SELECT sources_json FROM entities").fetchall()
    assert all(len(db.loads(r[0])) == 1 for r in rows)
    assert db.counts(con)["match_candidates"] == 0
    # Redbud appears as three *separate* entities (fec/lda/usaspending) for now.
    redbud = find_entity_ids(con, "redbud")
    assert {i.split(":")[0] for i, _ in redbud} == {"fec", "lda", "usaspending"}


def test_entity_profile_has_sourced_edges(con) -> None:
    fec_whitfield = next(i for i, _ in find_entity_ids(con, "whitfield") if i.startswith("fec:"))
    prof = entity_profile(con, fec_whitfield)
    assert prof is not None
    assert prof["kind"] == "person"
    assert prof["sources"] == ["fec"]
    donations = [e for e in prof["edges"] if e["type"] == "donated_to"]
    assert len(donations) == 1
    edge = donations[0]
    assert edge["direction"] == "out"
    assert edge["other_name"] == "FRIENDS OF DALE HARTWELL"
    assert edge["amount"] == 2900.0
    assert edge["source"] == "fec"
    assert edge["source_record_url"].startswith("https://www.fec.gov/")
    assert prof["edge_summary"]["donated_to"]["total_amount"] == 2900.0


def test_connections_with_type_filter(con) -> None:
    committee = find_entity_ids(con, "friends of dale hartwell")[0][0]

    all_neighbors = connections(con, committee, hops=1)
    assert all_neighbors["found"] is True
    names = {n["canonical_name"] for n in all_neighbors["neighbors"]}
    # Two donors + the affiliated candidate.
    assert "WHITFIELD, MARGARET A" in names
    assert "CARTER, JAMES R" in names
    assert "HARTWELL, DALE" in names

    only_donations = connections(con, committee, hops=1, types=["donated_to"])
    donor_names = {n["canonical_name"] for n in only_donations["neighbors"]}
    assert donor_names == {"WHITFIELD, MARGARET A", "CARTER, JAMES R"}
    assert all(n["via"]["type"] == "donated_to" for n in only_donations["neighbors"])


def test_connections_unknown_entity(con) -> None:
    result = connections(con, "does-not-exist", hops=2)
    assert result["found"] is False
    assert result["neighbors"] == []
