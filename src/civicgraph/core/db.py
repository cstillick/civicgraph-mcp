"""DuckDB graph store: schema, connection helpers, JSON (de)serialization.

Design (non-destructive resolution):

- ``staging``  — normalized source edges with both endpoints as JSON (audit trail).
- ``nodes``    — raw, per-source entities (one per distinct source-local key).
- ``edges``    — typed relationships between *raw* node ids, with provenance.
- ``node_map`` — maps each raw node id to a canonical ``entity`` id. Identity
                 before resolution; resolution only repoints this map, so the
                 build is re-runnable and merges are never destructive to edges.
- ``entities`` — canonical entities (a cluster of raw nodes sharing an identity).
- ``match_candidates`` — every scored cross-source pair at/above the LOW
                 threshold, with the features behind the score and the decision.

JSON-typed columns are stored as ``VARCHAR`` and (de)serialized in Python so the
store needs no DuckDB extensions — keeping tests and CI fully offline.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import duckdb

from civicgraph.core.config import Settings, get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS staging (
    staging_id        VARCHAR PRIMARY KEY,
    source            VARCHAR NOT NULL,
    record_id         VARCHAR NOT NULL,
    record_url        VARCHAR,
    as_of             VARCHAR,
    src_json          VARCHAR NOT NULL,
    dst_json          VARCHAR NOT NULL,
    edge_type         VARCHAR NOT NULL,
    amount            DOUBLE,
    date              VARCHAR
);

CREATE TABLE IF NOT EXISTS nodes (
    raw_id            VARCHAR PRIMARY KEY,
    source            VARCHAR NOT NULL,
    kind              VARCHAR NOT NULL,
    name              VARCHAR NOT NULL,
    norm_name         VARCHAR NOT NULL,
    aliases_json      VARCHAR NOT NULL DEFAULT '[]',
    attrs_json        VARCHAR NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS edges (
    id                VARCHAR PRIMARY KEY,
    src_raw           VARCHAR NOT NULL,
    dst_raw           VARCHAR NOT NULL,
    type              VARCHAR NOT NULL,
    amount            DOUBLE,
    date              VARCHAR,
    source            VARCHAR NOT NULL,
    source_record_url VARCHAR,
    as_of             VARCHAR
);

CREATE TABLE IF NOT EXISTS node_map (
    raw_id            VARCHAR PRIMARY KEY,
    entity_id         VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS entities (
    id                VARCHAR PRIMARY KEY,
    kind              VARCHAR NOT NULL,
    canonical_name    VARCHAR NOT NULL,
    aliases_json      VARCHAR NOT NULL DEFAULT '[]',
    attrs_json        VARCHAR NOT NULL DEFAULT '{}',
    sources_json      VARCHAR NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS match_candidates (
    entity_a          VARCHAR NOT NULL,
    entity_b          VARCHAR NOT NULL,
    confidence        DOUBLE NOT NULL,
    features_json     VARCHAR NOT NULL DEFAULT '{}',
    decision          VARCHAR NOT NULL,
    PRIMARY KEY (entity_a, entity_b)
);
"""

_TABLES = ("match_candidates", "entities", "node_map", "edges", "nodes", "staging")


def connect(
    settings: Settings | None = None, *, read_only: bool = False
) -> duckdb.DuckDBPyConnection:
    """Open (and lazily create) the DuckDB graph store."""
    settings = settings or get_settings()
    settings.ensure_dirs()
    con = duckdb.connect(str(settings.db_path), read_only=read_only)
    if not read_only:
        init_schema(con)
    return con


def connect_path(db_path: str | Path, *, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    """Open a store at an explicit path (used by tests against temp dirs)."""
    p = Path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(p), read_only=read_only)
    if not read_only:
        init_schema(con)
    return con


def init_schema(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(SCHEMA)


def reset(con: duckdb.DuckDBPyConnection) -> None:
    """Drop and recreate all tables — a clean slate for a fresh ingest."""
    for t in _TABLES:
        con.execute(f"DROP TABLE IF EXISTS {t}")
    init_schema(con)


def clear_derived(con: duckdb.DuckDBPyConnection) -> None:
    """Clear graph + resolution outputs but keep staging (re-build without re-fetch)."""
    for t in ("match_candidates", "entities", "node_map", "edges", "nodes"):
        con.execute(f"DELETE FROM {t}")


# --- JSON helpers (columns are VARCHAR; (de)serialize in Python) ---


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def loads(value: str | None) -> Any:
    if value is None or value == "":
        return None
    return json.loads(value)


def counts(con: duckdb.DuckDBPyConnection) -> dict[str, int]:
    """Row counts per table — drives `civicgraph stats` and smoke tests."""
    out: dict[str, int] = {}
    for t in _TABLES:
        out[t] = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
    return out


def executemany(con: duckdb.DuckDBPyConnection, sql: str, rows: Iterable[tuple]) -> int:
    rows = list(rows)
    if rows:
        con.executemany(sql, rows)
    return len(rows)
