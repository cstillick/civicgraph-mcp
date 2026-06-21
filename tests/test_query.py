"""M5: path_between (shortest sourced path across domains) and search."""

from __future__ import annotations

import pytest

from civicgraph.core import db
from civicgraph.core.slices import get_slice
from civicgraph.graph.build import build_graph
from civicgraph.graph.query import find_entity_ids, path_between, search
from civicgraph.ingest import ingest_slice
from civicgraph.resolve.merge import resolve


@pytest.fixture(scope="module")
def con(tmp_path_factory):
    path = tmp_path_factory.mktemp("query") / "g.duckdb"
    c = db.connect_path(path)
    ingest_slice(c, get_slice("oklahoma-2024"), as_of="2026-06-20")
    build_graph(c)
    resolve(c)
    yield c
    c.close()


def _id(con, substring: str) -> str:
    matches = find_entity_ids(con, substring)
    assert matches, f"no entity matching {substring!r}"
    return matches[0][0]


def test_path_between_follows_money_across_domains(con) -> None:
    # A PAC connected to a defense agency *through* a donor who is also a
    # federal contractor — the flagship cross-domain "follow the money" path.
    pac = _id(con, "oklahoma prosperity pac")
    army = _id(con, "department of the army")
    result = path_between(con, pac, army)

    assert result["found"] is True
    assert result["hops"] == 2
    assert [n["canonical_name"] for n in result["nodes"]][0] == "OKLAHOMA PROSPERITY PAC"
    assert result["nodes"][-1]["canonical_name"] == "Department of the Army"
    # The bridge entity is the donor-contractor.
    assert "HEARTLAND" in result["nodes"][1]["canonical_name"].upper()
    # The path crosses donation -> contract, each edge sourced.
    types = {e["type"] for e in result["edges"]}
    assert types == {"donated_to", "contracted_with"}
    assert {e["source"] for e in result["edges"]} == {"fec", "usaspending"}
    assert all(e["source_record_url"].startswith("https://") for e in result["edges"])


def test_path_between_lobbyist_to_agency(con) -> None:
    whit = _id(con, "whitfield")
    doe = _id(con, "department of energy")
    result = path_between(con, whit, doe)
    assert result["found"] is True
    assert result["hops"] == 2
    assert "REDBUD" in result["nodes"][1]["canonical_name"].upper()
    assert "contracted_with" in {e["type"] for e in result["edges"]}


def test_path_between_respects_hop_limit(con) -> None:
    martinez = _id(con, "martinez")
    army = _id(con, "department of the army")
    # Martinez -> PAC -> Heartland -> Army is 3 hops; cap at 1 finds nothing.
    result = path_between(con, martinez, army, max_hops=1)
    assert result["found"] is False
    assert "within 1 hops" in result["reason"]


def test_search_ranks_entities(con) -> None:
    res = search(con, "Redbud")
    assert res["count"] >= 1
    top = res["results"][0]
    assert "Redbud" in top["canonical_name"]
    assert top["kind"] == "org"
    assert sorted(top["sources"]) == ["fec", "lda", "usaspending"]

    # A partial term still finds the family of "Sooner" entities.
    sooner = search(con, "Sooner")
    names = {r["canonical_name"] for r in sooner["results"]}
    assert any("SOONER" in n.upper() for n in names)
