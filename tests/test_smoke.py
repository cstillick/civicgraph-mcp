"""M0 smoke tests: the store initializes empty, models round-trip, CLI + server live."""

from __future__ import annotations

from typer.testing import CliRunner

from civicgraph.cli.main import app
from civicgraph.core import db
from civicgraph.core.models import Edge, Entity, EntityRef, MatchResult, StagingRecord

runner = CliRunner()


def test_empty_store_initializes(tmp_path) -> None:
    con = db.connect_path(tmp_path / "g.duckdb")
    try:
        c = db.counts(con)
    finally:
        con.close()
    # All tables exist and are empty on a fresh store.
    assert set(c) == {"staging", "nodes", "edges", "node_map", "entities", "match_candidates"}
    assert all(v == 0 for v in c.values())


def test_models_roundtrip() -> None:
    rec = StagingRecord(
        source="fec",
        record_id="r1",
        record_url="https://example.org/r1",
        as_of="2026-06-20",
        src=EntityRef(name="Jane Q. Public", kind="person", attrs={"state": "OK"}),
        dst=EntityRef(name="Friends of X", kind="committee", attrs={"local_id": "C001"}),
        edge_type="donated_to",
        amount=2500.0,
        date="2024-03-01",
    )
    assert rec.src.attrs["state"] == "OK"

    ent = Entity(
        id="e1",
        kind="person",
        canonical_name="Jane Q Public",
        aliases=["Jane Public"],
        sources=["fec"],
    )
    edge = Edge(
        id="x",
        src="e1",
        dst="e2",
        type="donated_to",
        source="fec",
        source_record_url="https://example.org/r1",
        as_of="2026-06-20",
    )
    mr = MatchResult(
        entity_id="e1", confidence=0.91, features={"name_sim": 0.97}, alternatives=[("e9", 0.4)]
    )
    assert ent.aliases == ["Jane Public"]
    assert edge.type == "donated_to"
    assert mr.confidence == 0.91


def test_cli_help() -> None:
    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0
    assert "civicgraph" in res.output
    assert "serve" in res.output


def test_cli_version() -> None:
    res = runner.invoke(app, ["version"])
    assert res.exit_code == 0
    assert "civicgraph" in res.output


def test_cli_init_db() -> None:
    res = runner.invoke(app, ["init-db"])
    assert res.exit_code == 0
    assert "Initialized graph store" in res.output


def test_server_ping_and_stats() -> None:
    from civicgraph.server.app import graph_stats, ping

    assert ping() == "pong"
    c = graph_stats()
    # graph_stats returns counts for every table; emptiness is covered elsewhere.
    assert "nodes" in c and "edges" in c
