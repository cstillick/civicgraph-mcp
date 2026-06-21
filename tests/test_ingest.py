"""M2: end-to-end ingest loads all three sources into staging with provenance."""

from __future__ import annotations

from civicgraph.core import db
from civicgraph.core.slices import get_slice
from civicgraph.ingest import ingest_slice

SLICE = get_slice("oklahoma-2024")
AS_OF = "2026-06-20"


def test_ingest_loads_staging_with_provenance(tmp_path) -> None:
    con = db.connect_path(tmp_path / "g.duckdb")
    try:
        counts = ingest_slice(con, SLICE, as_of=AS_OF)
        assert counts == {"fec": 8, "lda": 11, "usaspending": 3}
        assert db.counts(con)["staging"] == 22

        # Every staging row carries source, a record id, a provenance URL, and as_of.
        rows = con.execute(
            "SELECT source, record_id, record_url, as_of, src_json, dst_json FROM staging"
        ).fetchall()
        assert len(rows) == 22
        for source, record_id, record_url, as_of, src_json, dst_json in rows:
            assert source in {"fec", "lda", "usaspending"}
            assert record_id
            assert record_url and record_url.startswith("https://")
            assert as_of == AS_OF
            assert db.loads(src_json)["name"]
            assert db.loads(dst_json)["name"]
    finally:
        con.close()


def test_ingest_is_idempotent(tmp_path) -> None:
    con = db.connect_path(tmp_path / "g.duckdb")
    try:
        ingest_slice(con, SLICE, as_of=AS_OF)
        first = db.counts(con)["staging"]
        ingest_slice(con, SLICE, as_of=AS_OF)  # re-ingest
        second = db.counts(con)["staging"]
        assert first == second == 22
    finally:
        con.close()
