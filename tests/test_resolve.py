"""M4: entity resolution — scored, explainable, conservative cross-source merges."""

from __future__ import annotations

import pytest

from civicgraph.core import db
from civicgraph.core.slices import get_slice
from civicgraph.graph.build import build_graph
from civicgraph.graph.query import entity_profile, find_entity_ids
from civicgraph.ingest import ingest_slice
from civicgraph.resolve.merge import resolve, resolve_entity


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    path = tmp_path_factory.mktemp("resolve") / "g.duckdb"
    c = db.connect_path(path)
    ingest_slice(c, get_slice("oklahoma-2024"), as_of="2026-06-20")
    build_graph(c)
    resolve(c)
    yield c
    c.close()


def test_resolution_summary(con) -> None:
    # Re-running resolve is idempotent and reports its decisions.
    summary = resolve(con)
    assert summary["pairs_scored"] == 9
    assert summary["merges"] == 8
    assert summary["candidates"] == 0
    assert summary["clusters_merged"] == 6
    assert summary["entities_after"] == 17  # 24 raw nodes - 7 merged away


def test_cross_source_person_merges_with_evidence(con) -> None:
    whit = find_entity_ids(con, "whitfield")
    assert len(whit) == 1  # the two source records merged into one entity
    ent = entity_profile(con, whit[0][0])
    assert ent["kind"] == "person"
    assert sorted(ent["sources"]) == ["fec", "lda"]
    assert "Margaret Whitfield" in ent["aliases"]
    assert "WHITFIELD, MARGARET A" in ent["aliases"]


def test_org_merges_across_three_sources(con) -> None:
    redbud = find_entity_ids(con, "redbud")
    assert len(redbud) == 1
    ent = entity_profile(con, redbud[0][0])
    assert sorted(ent["sources"]) == ["fec", "lda", "usaspending"]
    # The merged entity now has edges spanning all three domains.
    edge_sources = {e["source"] for e in ent["edges"]}
    assert edge_sources == {"fec", "lda", "usaspending"}


def test_hard_negative_not_merged(con) -> None:
    # Two different "James Carter"s stay separate (state conflict + employer mismatch).
    carters = find_entity_ids(con, "carter")
    assert len(carters) == 2
    ids = {i for i, _ in carters}
    assert len(ids) == 2
    sources = sorted(
        db.loads(con.execute("SELECT sources_json FROM entities WHERE id = ?", [i]).fetchone()[0])[
            0
        ]
        for i in ids
    )
    assert sources == ["fec", "lda"]
    # No merge decision ever linked them.
    merged = con.execute(
        "SELECT count(*) FROM match_candidates WHERE decision = 'merge' "
        "AND (entity_a IN (SELECT raw_id FROM nodes WHERE name LIKE '%CARTER%') "
        "OR entity_b IN (SELECT raw_id FROM nodes WHERE name LIKE '%CARTER%'))"
    ).fetchone()[0]
    assert merged == 0


def test_match_candidates_recorded_with_features(con) -> None:
    rows = con.execute(
        "SELECT confidence, features_json, decision FROM match_candidates"
    ).fetchall()
    assert len(rows) == 8  # all 8 cross-source merges; the Carter pair is below LOW
    for confidence, features_json, decision in rows:
        feats = db.loads(features_json)
        assert "name_sim" in feats
        assert "confidence" in feats
        assert decision in {"merge", "candidate"}
        assert confidence >= 0.65


def test_resolve_entity_explains_and_disambiguates(con) -> None:
    # Name + state finds the right person and explains the score.
    r = resolve_entity(con, "Margaret Whitfield", {"state": "OK"})
    assert r.entity_id is not None
    assert r.kind == "person"
    assert r.features["name_sim"] == 1.0
    whit_id = find_entity_ids(con, "whitfield")[0][0]
    assert r.entity_id == whit_id

    # Adding the employer hint pushes confidence past the high-merge threshold.
    r2 = resolve_entity(
        con, "Margaret Whitfield", {"state": "OK", "employer": "Sooner State Government Relations"}
    )
    assert r2.confidence >= 0.85
    assert r2.features.get("employer_sim", 0) >= 0.9


def test_resolve_entity_separates_same_named_people(con) -> None:
    fec_carter = next(i for i, n in find_entity_ids(con, "carter") if "CARTER," in n)
    # The Tulsa attorney James Carter, by his employer + state.
    r = resolve_entity(
        con, "James Carter", {"state": "OK", "employer": "Carter & Lowe LLP", "kind": "person"}
    )
    assert r.entity_id == fec_carter
    assert r.confidence >= 0.85
    # The DC lobbyist of the same name is a distinctly weaker alternative.
    assert all(alt_id != fec_carter for alt_id, _ in r.alternatives)
    if r.alternatives:
        assert r.alternatives[0][1] < r.confidence
