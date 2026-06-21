"""Ingestion: drive each source adapter and load normalized records into staging.

Offline by default (committed samples); ``live=True`` hits the real APIs. Staging
is the audited landing zone — both endpoints of every edge are kept as JSON with
source, record id, record url, and as-of date, before any graph building or
resolution.
"""

from __future__ import annotations

import duckdb

from civicgraph.adapters import SourceAdapter, default_adapters
from civicgraph.core import db
from civicgraph.core.config import Settings, get_settings
from civicgraph.core.models import StagingRecord
from civicgraph.core.slices import Slice

_INSERT = """
INSERT INTO staging
    (staging_id, source, record_id, record_url, as_of, src_json, dst_json, edge_type, amount, date)
VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def _write_staging(
    con: duckdb.DuckDBPyConnection, source: str, records: list[StagingRecord]
) -> int:
    # Idempotent per source: clear then insert (a fresh load of the slice).
    con.execute("DELETE FROM staging WHERE source = ?", [source])
    rows = [
        (
            f"{r.source}::{r.record_id}",
            r.source,
            r.record_id,
            r.record_url,
            r.as_of,
            db.dumps(r.src.model_dump()),
            db.dumps(r.dst.model_dump()),
            r.edge_type,
            r.amount,
            r.date,
        )
        for r in records
    ]
    db.executemany(con, _INSERT, rows)
    return len(rows)


def ingest_slice(
    con: duckdb.DuckDBPyConnection,
    slc: Slice,
    *,
    as_of: str,
    live: bool = False,
    settings: Settings | None = None,
    adapters: list[SourceAdapter] | None = None,
) -> dict[str, int]:
    """Load the slice into staging. Returns per-source staging-row counts."""
    settings = settings or get_settings()
    adapters = adapters or default_adapters()
    counts: dict[str, int] = {}
    for adapter in adapters:
        raw = adapter.fetch(slc, settings) if live else adapter.load_sample()
        records = adapter.normalize(raw, slc, as_of)
        counts[adapter.source] = _write_staging(con, adapter.source, records)
    return counts
